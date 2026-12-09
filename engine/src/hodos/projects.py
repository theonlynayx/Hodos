"""Portable, project-local research records and project-scoped job sessions."""

import contextlib
import json
import os
import re
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from hodos.analysis_jobs import TERMINAL, AnalysisJobs
from hodos.analytics import Analytics
from hodos.assessment import Assessment, digest
from hodos.detection_types import AnalysisResult, JobView
from hodos.geo_assessment import Observation
from hodos.geo_store import GeographyStore
from hodos.geography import Network, Site
from hodos.map_context import CONTEXT_RECORD, MapContext
from hodos.project_schema import VERSION, ProjectError, ProjectKind, database, install, migrate
from hodos.research import now, sha256, storage_guard

KEY = re.compile(r"[0-9a-f]{32}")
DIGEST = re.compile(r"[0-9a-f]{64}")
EXTENSIONS = {"jpg", "jpeg", "png", "webp", "mp4", "mov", "avi", "webm", "ogv"}
MANIFEST = "project.hodos"
type Key = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
type Name = Annotated[str, Field(min_length=1, max_length=160, pattern=r"\S")]


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format_version: Literal[1] = 1
    id: Key
    created_at: str
    database: Literal["project.db"] = "project.db"
    kind: ProjectKind = "research"


class Metadata(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    description: str = Field(default="", max_length=2000)


class Media(BaseModel):
    id: Key
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    name: str = Field(min_length=1, max_length=260)
    size: int = Field(gt=0)
    extension: str
    location: str | None
    embedded: bool
    source: str
    created_at: str


def external(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or value.startswith(("\\\\", "//")):
        raise ProjectError("local_path_required")
    if len(value) > 1024 or any(ord(char) < 32 for char in value):
        raise ProjectError("project_path")
    # Reject Windows alternate streams and device names rather than opening them.
    if ":" in str(path.relative_to(path.anchor)):
        raise ProjectError("project_path")
    if any(Path(part).is_reserved() for part in path.parts[1:]):
        raise ProjectError("project_path")
    return path.resolve()


def child(root: Path, *parts: str) -> Path:
    path = root
    for part in parts:
        if not part or part in {".", ".."} or any(char in part for char in ("/", "\\", ":")):
            raise ProjectError("project_path")
        path = path / part
        if path.is_symlink() or path.is_junction():
            raise ProjectError("project_path")
    return path


def file_copy(source: Path, target: Path, expected: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.parent / f".copy-{uuid4().hex}"
    try:
        with source.open("rb") as stream, temporary.open("xb") as output:
            shutil.copyfileobj(stream, output, length=1024**2)
        if sha256(temporary) != expected:
            raise ProjectError("media_changed")
        if target.exists():
            if sha256(target) != expected:
                raise ProjectError("project_integrity")
        else:
            temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


class Project:
    def __init__(self, path: Path, manifest: Manifest):
        self.path = path
        self.manifest = manifest
        self.db = child(path, "project.db")

    @classmethod
    def open(cls, path: Path):
        if path.name.lower() == MANIFEST:
            path = path.parent
        path = path.resolve()
        marker = child(path, MANIFEST)
        if not marker.is_file() or marker.stat().st_size > 64 * 1024:
            raise ProjectError("project_manifest")
        try:
            manifest = Manifest.model_validate_json(marker.read_bytes())
        except ValueError as exc:
            raise ProjectError("project_manifest") from exc
        project = cls(path, manifest)
        if not project.db.is_file():
            raise ProjectError("project_integrity")
        return project

    @classmethod
    def create(cls, path: Path, metadata: Metadata, kind: ProjectKind = "research"):
        path.mkdir(exist_ok=False)
        manifest = Manifest(id=uuid4().hex, created_at=now(), kind=kind)
        project = cls(path, manifest)
        with project.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            install(db, 1)
            install(db, VERSION)
            db.executemany(
                "INSERT INTO metadata VALUES (?,?)",
                (
                    ("id", manifest.id),
                    ("name", metadata.name),
                    ("description", metadata.description),
                    ("kind", kind),
                ),
            )
        with child(path, MANIFEST).open("x", encoding="utf-8") as marker:
            marker.write(manifest.model_dump_json(indent=2))
        return project

    def connect(self, read_only: bool = False):
        return database(self.db, read_only)

    def verify(self, *, archive: bool = False):
        backup = migrate(self.db, self.manifest.id)
        self.validate_references(archive=archive)
        return backup

    def metadata(self):
        with self.connect(True) as db:
            rows = dict(db.execute("SELECT key,value FROM metadata"))
        return Metadata(name=rows["name"], description=rows["description"])

    def save(self, data: Metadata):
        with self.connect() as db:
            db.executemany(
                "UPDATE metadata SET value=? WHERE key=?",
                ((value, key) for key, value in data.model_dump().items()),
            )

    def result_path(self, analysis_id: str) -> Path:
        if not KEY.fullmatch(analysis_id):
            raise ProjectError("project_integrity")
        return child(self.path, "analyses", analysis_id, "result.json")

    @staticmethod
    def media_from(row) -> Media:
        return Media.model_validate(dict(zip(Media.model_fields, row, strict=True)))

    def media(self, key: str | None = None) -> list[Media]:
        with self.connect(True) as db:
            rows = (
                db.execute("SELECT * FROM media ORDER BY created_at,id").fetchall()
                if key is None
                else db.execute("SELECT * FROM media WHERE id=?", (key,)).fetchall()
            )
        return [self.media_from(row) for row in rows]

    def media_analysis_states(self) -> dict[str, list[str]]:
        states: dict[str, list[str]] = {}
        with self.connect(True) as db:
            for media, state in db.execute(
                "SELECT a.media_id,j.status FROM analyses AS a JOIN jobs AS j ON j.id=a.id"
            ):
                states.setdefault(media, []).append(state)
        return states

    def update_media_source(self, key: str, reference: str):
        with self.connect() as db:
            if not db.execute("UPDATE media SET source=? WHERE id=?", (reference, key)).rowcount:
                raise ProjectError("project_record_unknown")

    def remove_unused_media(self, keys: list[str]):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for key in set(keys):
                if db.execute(
                    "SELECT 1 FROM analyses WHERE media_id=? UNION ALL "
                    "SELECT 1 FROM records WHERE kind='annotation-panel-v1' AND parent=?",
                    (key, key),
                ).fetchone():
                    raise ProjectError("project_media_in_use")
            db.executemany("DELETE FROM media WHERE id=?", ((key,) for key in set(keys)))

    def overview(self) -> dict[str, int]:
        with self.connect(True) as db:
            return {
                "media": db.execute("SELECT COUNT(*) FROM media").fetchone()[0],
                "analyzed_media": db.execute(
                    "SELECT COUNT(DISTINCT media_id) FROM analyses WHERE result_sha256 IS NOT NULL"
                ).fetchone()[0],
                "evaluations": db.execute("SELECT COUNT(*) FROM assessments").fetchone()[0],
                "recommendations": db.execute("SELECT COUNT(*) FROM recommendations").fetchone()[0],
            }

    def activity(self) -> list[dict[str, str | None]]:
        with self.connect(True) as db:
            rows = db.execute(
                """SELECT 'media' AS category, id, name AS label,
                    created_at AS time, NULL AS analysis FROM media
                UNION ALL SELECT 'analysis', j.id, j.status,
                    json_extract(j.payload,'$.progress.updated_at'), j.id FROM jobs j
                    WHERE status IN ('completed','interrupted','cancelled','failed')
                UNION ALL SELECT 'observation', id, json_extract(payload,'$.reference'),
                    json_extract(payload,'$.recorded_at'),
                    json_extract(payload,'$.assessment.source_analysis_id')
                    FROM records WHERE kind='observation'
                UNION ALL SELECT 'assessment', a.id, json_extract(a.payload,'$.methodology'),
                    json_extract(a.payload,'$.created_at'), b.analysis_id
                    FROM assessments a JOIN analytics b ON a.analytics_id=b.id
                UNION ALL SELECT 'recommendations', MIN(id), NULL, recorded_at, NULL
                    FROM recommendations GROUP BY recorded_at
                UNION ALL SELECT 'export', id, kind, created_at, NULL FROM exports
                ORDER BY time DESC, id LIMIT 120"""
            ).fetchall()
        return [
            {"category": category, "id": identity, "label": label, "at": at, "analysis": analysis}
            for category, identity, label, at, analysis in rows
        ]

    def media_durations(self) -> dict[str, float]:
        with self.connect(True) as db:
            return dict(
                db.execute(
                    """SELECT a.media_id, MAX(json_extract(b.payload,'$.source.duration_seconds'))
                FROM analyses a JOIN analytics b ON b.analysis_id=a.id
                WHERE json_type(b.payload,'$.source.duration_seconds') IN ('real','integer')
                GROUP BY a.media_id"""
                )
            )

    def media_path(self, media: Media) -> Path | None:
        if media.embedded:
            if (
                media.location != f"media/{media.sha256}.{media.extension}"
                or media.extension not in EXTENSIONS
            ):
                raise ProjectError("project_integrity")
            return child(self.path, "media", f"{media.sha256}.{media.extension}")
        return external(media.location) if media.location else None

    def media_state(self, media: Media) -> str:
        path = self.media_path(media)
        try:
            if path is None or not path.is_file():
                return "missing"
            if path.stat().st_size != media.size or sha256(path) != media.sha256:
                return "changed"
        except OSError:
            return "missing"
        return "verified"

    @staticmethod
    def insert_media(db: sqlite3.Connection, value: Media):
        db.execute(
            "INSERT OR IGNORE INTO media VALUES (?,?,?,?,?,?,?,?,?)",
            tuple(value.model_dump().values()),
        )
        if db.execute("SELECT sha256 FROM media WHERE id=?", (value.id,)).fetchone() != (
            value.sha256,
        ):
            raise ProjectError("project_integrity")

    def import_media(self, source: Path, embedded: bool, reference: str) -> tuple[Media, bool]:
        ext = source.suffix.lower().lstrip(".")
        if not source.is_file():
            raise ProjectError("media_missing")
        if ext not in EXTENSIONS:
            raise ProjectError("media_format")
        size = source.stat().st_size
        if not 0 < size <= 512 * 1024**2:
            raise ProjectError("media_limit")
        identity = sha256(source)
        existing = self.media(identity[:32])
        if existing:
            if existing[0].sha256 != identity:
                raise ProjectError("project_integrity")
            return existing[0], True
        location = str(source)
        if embedded:
            storage_guard(self.path, size)
            location = f"media/{identity}.{ext}"
            target = child(self.path, "media", f"{identity}.{ext}")
            file_copy(source, target, identity)
        row = Media(
            id=identity[:32],
            sha256=identity,
            name=source.name,
            size=size,
            extension=ext,
            location=location,
            embedded=embedded,
            source=reference,
            created_at=now(),
        )
        with self.connect() as db:
            self.insert_media(db, row)
        return self.media(row.id)[0], False

    def relink(self, key: str, target: Path) -> Media:
        rows = self.media(key)
        if not rows or not target.is_file():
            raise ProjectError("media_missing")
        media = rows[0]
        if target.stat().st_size != media.size or sha256(target) != media.sha256:
            raise ProjectError("media_changed")
        with self.connect() as db:
            db.execute("UPDATE media SET location=?,embedded=0 WHERE id=?", (str(target), key))
        return self.media(key)[0]

    def bind_job(
        self,
        db: sqlite3.Connection,
        job: JobView,
        source: Path,
        label: str | None,
        media_id: str | None,
    ):
        identity = sha256(source)
        if media_id and (
            identity[:32] != media_id
            or not db.execute(
                "SELECT id FROM media WHERE id=? AND sha256=?", (media_id, identity)
            ).fetchone()
        ):
            raise ProjectError("media_changed")
        ext = job.configuration.extension
        name = Path(label or f"media.{ext}").name[:260]
        self.insert_media(
            db,
            Media(
                id=identity[:32],
                sha256=identity,
                name=name,
                size=source.stat().st_size,
                extension=ext,
                location=None,
                embedded=False,
                source="analysis_upload",
                created_at=now(),
            ),
        )
        db.execute("INSERT INTO analyses(id,media_id) VALUES (?,?)", (job.id, identity[:32]))

    def committed_result(
        self, db: sqlite3.Connection, key: str, result: AnalysisResult, checksum: str
    ):
        row = db.execute(
            "SELECT media.sha256,media.size FROM analyses "
            "JOIN media ON media.id=analyses.media_id WHERE analyses.id=?",
            (key,),
        ).fetchone()
        if result.id != key or row is None:
            raise ProjectError("project_integrity")
        if result.source is not None and (result.source.sha256, result.source.bytes) != row:
            raise ProjectError("media_changed")
        db.execute("UPDATE analyses SET result_sha256=? WHERE id=?", (checksum, key))

    def analysis_media(self, key: str) -> Media | None:
        with self.connect(True) as db:
            row = db.execute("SELECT media_id FROM analyses WHERE id=?", (key,)).fetchone()
        records = self.media(row[0]) if row else []
        return records[0] if records else None

    def analysis_media_links(self) -> dict[str, tuple[str, str]]:
        with self.connect(True) as db:
            return {
                key: (name, media_id)
                for key, name, media_id in db.execute(
                    "SELECT a.id,m.name,m.id FROM analyses AS a JOIN media AS m ON m.id=a.media_id"
                )
            }

    def analysis_media_names(self) -> dict[str, str]:
        return {key: name for key, (name, _) in self.analysis_media_links().items()}

    def result_entries(self):
        with self.connect(True) as db:
            return list(
                db.execute("SELECT id,result_sha256 FROM analyses WHERE result_sha256 IS NOT NULL")
            )

    def adopt(self, source_jobs: AnalysisJobs, key: str):
        job = source_jobs.get(key)
        if job.status not in TERMINAL or not job.result_available:
            raise ProjectError("analysis_unavailable")
        source = source_jobs.result(key)
        original = AnalysisResult.model_validate_json(source.read_bytes())
        if original.source is None:
            raise ProjectError("analysis_unavailable")
        identity = original.source.sha256
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT payload FROM jobs WHERE id=?", (key,)).fetchone()
            if prior:
                return JobView.model_validate_json(prior[0])
            checksum = sha256(source)
            target = self.result_path(key)
            storage_guard(self.path, source.stat().st_size)
            file_copy(source, target, checksum)
            self.insert_media(
                db,
                Media(
                    id=identity[:32],
                    sha256=identity,
                    name=f"media.{original.configuration.extension}",
                    size=original.source.bytes,
                    extension=original.configuration.extension,
                    location=None,
                    embedded=False,
                    source="adopted_analysis",
                    created_at=now(),
                ),
            )
            db.execute(
                "INSERT INTO jobs VALUES (?,?,?,?)",
                (job.id, now(), job.status, job.model_dump_json()),
            )
            db.execute("INSERT INTO analyses(id,media_id) VALUES (?,?)", (key, identity[:32]))
            self.committed_result(db, key, original, checksum)
            AnalysisJobs._event(db, job)
        return job

    @staticmethod
    def persist_products(
        db: sqlite3.Connection, analytics: Analytics, assessment: Assessment | None = None
    ):
        key = digest(analytics)
        db.execute(
            "INSERT OR IGNORE INTO analytics VALUES (?,?,?,?)",
            (
                key,
                analytics.source_analysis_id,
                analytics.configuration.get("bin_seconds", 5),
                analytics.model_dump_json(),
            ),
        )
        if assessment:
            if assessment.source_analytics_sha256 != key:
                raise ProjectError("project_integrity")
            db.execute(
                "INSERT OR IGNORE INTO assessments VALUES (?,?,?)",
                (
                    assessment.id,
                    key,
                    assessment.model_dump_json(),
                ),
            )

    def save_products(
        self,
        analytics: Analytics,
        assessment: Assessment | None = None,
        observation: Observation | None = None,
    ):
        if observation:
            self.check_observation_mode(observation)
        with self.connect() as db:
            self.persist_products(db, analytics, assessment)
            if observation:
                db.execute(
                    "INSERT OR IGNORE INTO records VALUES (?,?,?,?)",
                    (
                        "observation",
                        observation.id,
                        observation.site_id,
                        observation.model_dump_json(),
                    ),
                )

    def adopt_site(self, source: GeographyStore, site_id: str):
        site = source.site(site_id)
        # Import map provenance, never observation or private geocoder history.
        network = source.network(site)
        networks = source.networks(site)
        context = source.map_context(site)
        with self.connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO records VALUES (?,?,?,?)",
                ("site", site.id, "", site.model_dump_json()),
            )
            for item in networks:
                db.execute(
                    "INSERT OR IGNORE INTO records VALUES (?,?,?,?)",
                    ("network", item.id, site.id, item.model_dump_json()),
                )
                with contextlib.suppress(KeyError):
                    db.execute(
                        "INSERT OR IGNORE INTO records VALUES (?,?,?,?)",
                        (
                            "network-raw",
                            item.raw_sha256,
                            site.id,
                            source.get("network-raw", item.raw_sha256),
                        ),
                    )
            if network:
                db.execute(
                    "INSERT OR IGNORE INTO records VALUES (?,?,?,?)",
                    ("network-current", site.id, "", json.dumps(network.id)),
                )
            if context:
                db.execute(
                    "INSERT OR IGNORE INTO records VALUES (?,?,?,?)",
                    (CONTEXT_RECORD, site.id, site.id, context.model_dump_json()),
                )
                with contextlib.suppress(KeyError):
                    db.execute(
                        "INSERT OR IGNORE INTO records VALUES (?,?,?,?)",
                        (
                            "context-raw",
                            context.raw_sha256,
                            site.id,
                            source.get("context-raw", context.raw_sha256),
                        ),
                    )
        return site

    def validate_references(self, *, archive: bool = False):
        try:
            self.metadata()
            media_rows = self.media()
            owners = {item.id: item for item in media_rows}
            for item in media_rows:
                if item.id != item.sha256[:32] or item.extension not in EXTENSIONS:
                    raise ProjectError("project_integrity")
                path = self.media_path(item)
                if (
                    archive
                    and item.embedded
                    and path
                    and path.is_file()
                    and self.media_state(item) != "verified"
                ):
                    raise ProjectError("project_integrity")
            with self.connect(True) as db:
                kind = db.execute("SELECT value FROM metadata WHERE key='kind'").fetchone()
                if (self.manifest.kind == "synthetic" or kind == ("synthetic",)) and (
                    kind != (self.manifest.kind,)
                ):
                    raise ProjectError("project_integrity")
                if db.execute("SELECT id FROM jobs EXCEPT SELECT id FROM analyses").fetchone():
                    raise ProjectError("project_integrity")
                for key, checksum, owner, payload, status in db.execute(
                    "SELECT a.id,a.result_sha256,a.media_id,j.payload,j.status "
                    "FROM analyses a JOIN jobs j ON a.id=j.id"
                ):
                    job = JobView.model_validate_json(payload)
                    if (
                        job.id != key
                        or job.status != status
                        or bool(checksum) != job.result_available
                    ):
                        raise ProjectError("project_integrity")
                    if checksum:
                        artifact = self.result_path(key)
                        if (
                            not DIGEST.fullmatch(checksum)
                            or not artifact.is_file()
                            or sha256(artifact) != checksum
                        ):
                            raise ProjectError("project_integrity")
                        result = AnalysisResult.model_validate_json(artifact.read_bytes())
                        source = owners[owner]
                        if (
                            result.id != key
                            or result.source is not None
                            and result.source.sha256 != source.sha256
                        ):
                            raise ProjectError("project_integrity")
                if db.execute(
                    "SELECT id FROM analytics WHERE analysis_id IN "
                    "(SELECT id FROM analyses WHERE result_sha256 IS NULL)"
                ).fetchone():
                    raise ProjectError("project_integrity")
                for product_id, analysis_id, payload in db.execute(
                    "SELECT id,analysis_id,payload FROM analytics"
                ):
                    product = Analytics.model_validate_json(payload)
                    if product.source_analysis_id != analysis_id or digest(product) != product_id:
                        raise ProjectError("project_integrity")
                for identity, source, payload in db.execute(
                    "SELECT id,analytics_id,payload FROM assessments"
                ):
                    report = Assessment.model_validate_json(payload)
                    if report.id != identity or report.source_analytics_sha256 != source:
                        raise ProjectError("project_integrity")
                from hodos.annotation_types import Panel
                from hodos.recommendations import verify_recommendations

                for key, owner, payload in db.execute(
                    "SELECT id,parent,payload FROM records WHERE kind='annotation-panel-v1'"
                ):
                    panel = Panel.model_validate_json(payload)
                    source = owners[owner]
                    if (
                        panel.id != key
                        or panel.media_id != owner
                        or panel.media.id != owner
                        or panel.media.sha256 != source.sha256
                        or panel.end >= panel.media.frames
                    ):
                        raise ProjectError("project_integrity")

                saved_kind = db.execute("SELECT value FROM metadata WHERE key='kind'").fetchone()
                if (saved_kind[0] if saved_kind else "research") != self.manifest.kind:
                    raise ProjectError("project_integrity")
                verify_recommendations(
                    db,
                    self.manifest.id,
                    self.validate_geography(db),
                    simulated=self.manifest.kind == "simulation",
                )
        except (OSError, sqlite3.Error, KeyError, ValueError) as exc:
            if isinstance(exc, ProjectError):
                raise
            raise ProjectError("project_integrity") from exc

    def check_observation_mode(self, observation: Observation):
        simulated = self.manifest.kind == "simulation"
        if (
            observation.method == "simulated"
            and not simulated
            or simulated
            and observation.method in {"manual", "metadata"}
        ):
            raise ProjectError("simulation_observation")

    def validate_geography(self, db: sqlite3.Connection):
        sites = {}
        networks = {}
        for key, payload in db.execute("SELECT id,payload FROM records WHERE kind='site'"):
            site = Site.model_validate_json(payload)
            if site.id != key:
                raise ProjectError("project_integrity")
            sites[key] = site
        for key, parent, payload in db.execute(
            "SELECT id,parent,payload FROM records WHERE kind=?", (CONTEXT_RECORD,)
        ):
            context = MapContext.model_validate_json(payload)
            if context.site_id != key or key != parent or parent not in sites:
                raise ProjectError("project_integrity")
        for key, parent, payload in db.execute(
            "SELECT id,parent,payload FROM records WHERE kind='network'"
        ):
            network = Network.model_validate_json(payload)
            if network.id != key or network.site_id != parent or parent not in sites:
                raise ProjectError("project_integrity")
            if any(row.snapshot_id != key or row.site_id != parent for row in network.segments):
                raise ProjectError("project_integrity")
            networks[key] = (parent, {s.id for s in network.segments})
        for key, parent, payload in db.execute(
            "SELECT id,parent,payload FROM records WHERE kind='observation'"
        ):
            observation = Observation.model_validate_json(payload)
            self.check_observation_mode(observation)
            assessment = db.execute(
                "SELECT payload FROM assessments WHERE id=?", (observation.assessment.id,)
            ).fetchone()
            if (
                observation.id != key
                or observation.site_id != parent
                or parent not in sites
                or assessment is None
            ):
                raise ProjectError("project_integrity")
            if Assessment.model_validate_json(assessment[0]) != observation.assessment:
                raise ProjectError("project_integrity")
            if observation.snapshot_id:
                approval = networks.get(observation.snapshot_id)
                if (
                    approval is None
                    or approval[0] != parent
                    or set(observation.segment_ids) - approval[1]
                ):
                    raise ProjectError("project_integrity")
            elif observation.segment_ids:
                raise ProjectError("project_integrity")
        for site, payload in db.execute(
            "SELECT id,payload FROM records WHERE kind='network-current'"
        ):
            selected = networks.get(json.loads(payload))
            if selected is None or selected[0] != site:
                raise ProjectError("project_integrity")
        return networks


class ProjectSessions:
    def __init__(self, root: Path):
        self.root = root
        self.base = root / "artifacts/projects"
        self.path = self.base / "catalog.sqlite"
        self.base.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()
        self.requests = 0
        self.project: Project | None = None
        self.jobs = AnalysisJobs(root)
        self.geography = GeographyStore(root)
        self.warning: str | None = None
        with database(self.path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS recent (path TEXT PRIMARY KEY, label TEXT, opened TEXT)"
            )
            if "pinned" not in {column[1] for column in db.execute("PRAGMA table_info(recent)")}:
                db.execute("ALTER TABLE recent ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0")
            if "kind" not in {column[1] for column in db.execute("PRAGMA table_info(recent)")}:
                db.execute("ALTER TABLE recent ADD COLUMN kind TEXT")
            db.execute(
                "CREATE TABLE IF NOT EXISTS active "
                "(key INTEGER PRIMARY KEY CHECK(key=1), path TEXT)"
            )
        with database(self.path, True) as db:
            selected = db.execute("SELECT path FROM active WHERE key=1").fetchone()
        if selected and self.startup_reopen():
            try:
                self._set(Project.open(external(selected[0])), startup=True)
            except (ProjectError, OSError):
                self.warning = "project_reopen_failed"

    def startup_reopen(self) -> bool:
        with database(self.path, True) as db:
            row = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='preferences'"
            ).fetchone()
            if row:
                value = db.execute(
                    "SELECT value FROM preferences WHERE key='reopen_project'"
                ).fetchone()
                return value != ("false",)
        return True

    def set_startup_reopen(self, enabled: bool) -> bool:
        with self.lock, database(self.path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS preferences(key TEXT PRIMARY KEY,value TEXT)")
            db.execute(
                "INSERT OR REPLACE INTO preferences VALUES ('reopen_project',?)",
                ("true" if enabled else "false",),
            )
        return enabled

    @contextlib.contextmanager
    def operation(self):
        with self.lock:
            self.requests += 1
        try:
            yield
        finally:
            with self.lock:
                self.requests -= 1

    def _set(self, project: Project | None, startup: bool = False):
        if project is not None:
            project.verify()
            queue = AnalysisJobs(self.root, project)
            geo = GeographyStore(self.root, project.db, kind=project.manifest.kind)
        else:
            queue = AnalysisJobs(self.root)
            geo = GeographyStore(self.root)
        if not startup:
            self.jobs.close()
        self.project, self.jobs, self.geography = project, queue, geo
        if not startup:
            self.jobs.start()

    def ensure_idle(self):
        if self.requests or (self.jobs.db.exists() and self.jobs.listing(active=True)):
            raise ProjectError("project_busy")

    def save(self, project: Project, metadata: Metadata):
        project.save(metadata)
        with database(self.path) as db:
            db.execute("UPDATE recent SET label=? WHERE path=?", (metadata.name, str(project.path)))

    def activate(self, project: Project | None):
        with self.lock:
            self.ensure_idle()
            if self.project and project and self.project.path == project.path:
                return
            self._set(project)
            self.warning = None
            with database(self.path) as db:
                if project:
                    db.execute(
                        "INSERT INTO recent(path,label,opened,kind) VALUES (?,?,?,?) "
                        "ON CONFLICT(path) DO UPDATE SET "
                        "label=excluded.label, opened=excluded.opened, kind=excluded.kind",
                        (str(project.path), project.metadata().name, now(), project.manifest.kind),
                    )
                    db.execute("INSERT OR REPLACE INTO active VALUES (1,?)", (str(project.path),))
                else:
                    db.execute("DELETE FROM active WHERE key=1")

    def create(
        self, metadata: Metadata, parent: Path | None = None, kind: ProjectKind = "research"
    ):
        with self.lock:
            self.ensure_idle()
            base = parent if parent is not None else self.base
            if not base.is_dir():
                raise ProjectError("project_path")
            storage_guard(base)
            folder = f"Hodos-{uuid4().hex[:12]}" if parent is not None else uuid4().hex
            project = Project.create(child(base, folder), metadata, kind)
            self.activate(project)
            return project

    def require(self) -> Project:
        if self.project is None:
            raise ProjectError("project_required")
        return self.project

    def set_recent_pin(self, path: Path, pinned: bool):
        with self.lock, database(self.path) as db:
            if not db.execute(
                "UPDATE recent SET pinned=? WHERE path=?", (pinned, str(path))
            ).rowcount:
                raise ProjectError("project_record_unknown")

    def remove_recent(self, path: Path | None = None):
        with self.lock, database(self.path) as db:
            if path is None:
                db.execute("DELETE FROM recent WHERE pinned=0")
            else:
                db.execute("DELETE FROM recent WHERE path=?", (str(path),))

    def _recent_items(self, db: sqlite3.Connection):
        rows = []
        seen = set()
        for path, label, opened, pinned, kind in db.execute(
            "SELECT path,label,opened,pinned,kind FROM recent "
            "ORDER BY pinned DESC, opened DESC LIMIT 100"
        ):
            try:
                canonical = os.path.normcase(str(external(path)))
            except (OSError, ProjectError, ValueError):
                canonical = os.path.normcase(path)
            if canonical in seen:
                continue
            seen.add(canonical)
            summary: dict[str, object] = {}
            try:
                project = Project.open(external(path))
                available = True
                modified = datetime.fromtimestamp(project.db.stat().st_mtime, UTC).isoformat(
                    timespec="seconds"
                )
                summary = {
                    "kind": project.manifest.kind,
                    "description": project.metadata().description,
                }
                with contextlib.suppress(sqlite3.Error):
                    summary["overview"] = project.overview()
                    with project.connect(True) as project_db:
                        summary["demonstration"] = bool(
                            project_db.execute(
                                "SELECT 1 FROM records WHERE kind='site' "
                                "AND json_extract(payload,'$.geographic_demo')=1 LIMIT 1"
                            ).fetchone()
                        )
            except (OSError, ProjectError, sqlite3.Error, ValueError, KeyError):
                available, modified = False, None
            rows.append(
                {
                    "path": path,
                    "name": label,
                    "opened_at": opened,
                    "available": available,
                    "modified_at": modified,
                    "pinned": bool(pinned),
                    "kind": kind,
                }
                | summary
            )
        return rows

    def recent_project(self, path: Path) -> Project:
        with self.lock, database(self.path, True) as db:
            if not db.execute("SELECT 1 FROM recent WHERE path=?", (str(path),)).fetchone():
                raise KeyError(path)
        return Project.open(path)

    def list_analyses(self):
        with self.lock:
            jobs = self.jobs.listing()
            links = self.project.analysis_media_links() if self.project else {}
            return [
                job.model_dump()
                | {
                    "media_name": links.get(job.id, (None, None))[0],
                    "media_id": links.get(job.id, (None, None))[1],
                }
                for job in jobs
            ]

    def state(self):
        with self.lock:
            with database(self.path, True) as db:
                recent = self._recent_items(db)
            project = self.project
            current = None
            if project:
                current = {
                    "id": project.manifest.id,
                    "path": str(project.path),
                    "metadata": project.metadata(),
                    "kind": project.manifest.kind,
                    "database_version": VERSION,
                    "sites": self.geography.sites(),
                    "overview": project.overview(),
                    "analyses": self.list_analyses(),
                }
            return {"current": current, "recent": recent, "warning": self.warning}
