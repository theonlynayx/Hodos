"""Safe archive, live SQLite backup and non-overwriting restore."""

import hashlib
import re
import stat
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import uuid4
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

from pydantic import BaseModel, ConfigDict, Field

from hodos.analysis_jobs import AnalysisJobs
from hodos.detection_types import JobView
from hodos.project_schema import ProjectError, ProjectKind, database, integrity
from hodos.projects import MANIFEST, Manifest, Project, child
from hodos.research import now, sha256, storage_guard

LIMIT = 2 * 1024**3
MANIFEST_LIMIT = 4 * 1024**2
PATH = re.compile(
    r"(project\.hodos|project\.db|analyses/[a-f0-9]{32}/result\.json|media/[a-f0-9]{64}\.(jpg|jpeg|png|webp|mp4|mov|avi|webm|ogv))"
)
MAX_ENTRIES = 2000


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str
    bytes: int = Field(gt=0, le=512 * 1024**2)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class ArchiveManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    project_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    created_at: str
    entries: list[Entry] = Field(min_length=2, max_length=MAX_ENTRIES)
    embedded_media: bool
    purpose: Literal["portable", "backup"]
    project_kind: ProjectKind = "research"


def archive_entries(project: Project, db_path: Path, include_embedded: bool):
    result = {"project.hodos": child(project.path, MANIFEST), "project.db": db_path}
    with database(db_path, True) as db:
        for key, expected in db.execute(
            "SELECT id,result_sha256 FROM analyses WHERE result_sha256 IS NOT NULL"
        ):
            target = project.result_path(key)
            if not target.is_file() or sha256(target) != expected:
                raise ProjectError("project_integrity")
            result[f"analyses/{key}/result.json"] = target
        if include_embedded:
            for location, checksum, extension in db.execute(
                "SELECT location,sha256,extension FROM media WHERE embedded=1"
            ):
                relative = f"media/{checksum}.{extension}"
                if relative != location or not PATH.fullmatch(relative):
                    raise ProjectError("project_integrity")
                path = child(project.path, "media", f"{checksum}.{extension}")
                if not path.is_file() or sha256(path) != checksum:
                    raise ProjectError("media_missing")
                result[relative] = path
    return result


def freeze_database(project: Project, destination: Path, preserve_links: bool):
    with project.connect(True) as current, database(destination) as backup:
        current.backup(backup)
        integrity(backup)
        for key, payload in backup.execute(
            "SELECT id,payload FROM jobs WHERE status IN ('pending','running','cancelling')"
        ).fetchall():
            job = JobView.model_validate_json(payload)
            job.status = "interrupted"
            job.error = "archived_incomplete"
            job.waiting_for_gpu = False
            job.progress.sequence += 1
            job.progress.updated_at = now()
            AnalysisJobs._event(backup, job)
            backup.execute(
                "UPDATE jobs SET status=?,payload=? WHERE id=?",
                (job.status, job.model_dump_json(), key),
            )
        if not preserve_links:
            backup.execute("UPDATE media SET location=NULL WHERE embedded=0")


def record_export(project: Project, kind: str, checksum: str, identity: str | None = None):
    key = identity or uuid4().hex
    with project.connect() as db:
        db.execute("INSERT INTO exports VALUES (?,?,?,?)", (key, kind, now(), checksum))
    return key


def write_archive(project: Project, include_embedded: bool = False, backup: bool = False) -> Path:
    kind = "backup" if backup else "portable"
    directory = child(project.path, "backups" if backup else "exports")
    directory.mkdir(exist_ok=True)
    identity = uuid4().hex
    output = child(directory, f"{kind}-{identity}.hodos.zip")
    storage_guard(project.path, project.db.stat().st_size)
    with TemporaryDirectory(prefix=".archive-", dir=directory) as work:
        staging = Path(work)
        snapshot = staging / "project.db"
        freeze_database(project, snapshot, preserve_links=backup)
        files = archive_entries(project, snapshot, include_embedded)
        total = sum(path.stat().st_size for path in files.values())
        if len(files) > MAX_ENTRIES or total > LIMIT:
            raise ProjectError("archive_limit")
        storage_guard(project.path, total + 4 * 1024**2)
        entries = [
            Entry(path=name, bytes=path.stat().st_size, sha256=sha256(path))
            for name, path in sorted(files.items())
        ]
        manifest = ArchiveManifest(
            project_id=project.manifest.id,
            created_at=now(),
            entries=entries,
            embedded_media=include_embedded,
            purpose="backup" if backup else "portable",
            project_kind=project.manifest.kind,
        )
        packed = staging / "archive.zip"
        with ZipFile(packed, "x", compression=ZIP_DEFLATED, compresslevel=3) as bundle:
            bundle.writestr("archive.json", manifest.model_dump_json(indent=2))
            for name, path in files.items():
                bundle.write(path, name)
        with ZipFile(packed) as bundle:
            if read_archive_index(bundle) != manifest:
                raise ProjectError("archive_integrity")
        checksum = sha256(packed)
        packed.replace(output)
    record_export(project, kind, checksum, identity)
    return output


def safe_info(info: ZipInfo) -> bool:
    mode = stat.S_IFMT(info.external_attr >> 16)
    return (
        not info.is_dir()
        and mode in {0, stat.S_IFREG}
        and not info.flag_bits & 1
        and (info.filename == "archive.json" or bool(PATH.fullmatch(info.filename)))
    )


def read_archive_index(bundle: ZipFile) -> ArchiveManifest:
    infos = bundle.infolist()
    if len(infos) > MAX_ENTRIES + 1 or any(not safe_info(info) for info in infos):
        raise ProjectError("archive_unsafe")
    by_name = {info.filename: info for info in infos}
    metadata = by_name.get("archive.json")
    if len(by_name) != len(infos) or metadata is None or metadata.file_size > MANIFEST_LIMIT:
        raise ProjectError("archive_unsafe")
    if sum(info.file_size for info in infos) > LIMIT:
        raise ProjectError("archive_limit")
    manifest = ArchiveManifest.model_validate_json(bundle.read(metadata))
    entries = {item.path: item for item in manifest.entries}
    if (
        set(entries) | {"archive.json"} != set(by_name)
        or len(entries) != len(manifest.entries)
        or "archive.json" in entries
    ):
        raise ProjectError("archive_integrity")
    if not {MANIFEST, "project.db"} <= set(entries):
        raise ProjectError("archive_integrity")
    for item in manifest.entries:
        if item.bytes != by_name[item.path].file_size or (
            item.path.startswith("media/") and not manifest.embedded_media
        ):
            raise ProjectError("archive_integrity")
    return manifest


def restore_archive(source: Path, projects_root: Path, duplicate: bool = False) -> Project:
    if not source.is_file() or source.stat().st_size > LIMIT:
        raise ProjectError("archive_limit")
    projects_root.mkdir(parents=True, exist_ok=True)
    try:
        with (
            ZipFile(source) as bundle,
            TemporaryDirectory(prefix=".restore-", dir=projects_root) as work,
        ):
            index = read_archive_index(bundle)
            size = sum(item.bytes for item in index.entries)
            storage_guard(projects_root, size)
            staging = Path(work) / "project"
            staging.mkdir()
            for item in index.entries:
                target = child(staging, *item.path.split("/"))
                target.parent.mkdir(parents=True, exist_ok=True)
                checksum = hashlib.sha256()
                count = 0
                with bundle.open(item.path) as available, target.open("xb") as output:
                    while chunk := available.read(1024**2):
                        count += len(chunk)
                        if count > item.bytes:
                            raise ProjectError("archive_limit")
                        checksum.update(chunk)
                        output.write(chunk)
                if count != item.bytes or checksum.hexdigest() != item.sha256:
                    raise ProjectError("archive_integrity")
            project = Project.open(staging)
            if (
                project.manifest.id != index.project_id
                or project.manifest.kind != index.project_kind
            ):
                raise ProjectError("archive_integrity")
            project.verify(archive=True)
            material = {item.path for item in index.entries}
            expected = {f"analyses/{key}/result.json" for key, _ in project.result_entries()}
            if {name for name in material if name.startswith("analyses/")} != expected:
                raise ProjectError("archive_integrity")
            media_paths = {media.location for media in project.media() if media.embedded}
            if {name for name in material if name.startswith("media/")} - media_paths:
                raise ProjectError("archive_integrity")
            if duplicate:
                new_id = uuid4().hex
                marker = Manifest(id=new_id, created_at=now(), kind=project.manifest.kind)
                from hodos.recommendations import Recommendation, identity

                with project.connect() as db:
                    for key, payload in db.execute(
                        "SELECT id,payload FROM recommendations"
                    ).fetchall():
                        recommendation = Recommendation.model_validate_json(payload)
                        recommendation.project_id = new_id
                        recommendation.id = identity(new_id, recommendation)
                        db.execute(
                            "UPDATE recommendations SET id=?,payload=? WHERE id=?",
                            (recommendation.id, recommendation.model_dump_json(), key),
                        )
                    db.execute("UPDATE metadata SET value=? WHERE key='id'", (new_id,))
                child(staging, MANIFEST).write_text(
                    marker.model_dump_json(indent=2), encoding="utf-8"
                )
            destination = child(projects_root, uuid4().hex)
            if destination.exists():
                raise ProjectError("project_exists")
            staging.rename(destination)
            return Project.open(destination)
    except ProjectError:
        raise
    except (OSError, ValueError, BadZipFile, RuntimeError) as exc:
        raise ProjectError("archive_integrity") from exc
