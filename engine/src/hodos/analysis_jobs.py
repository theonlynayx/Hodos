"""Persistent sequential analysis queue with durable, replayable progress."""

from __future__ import annotations

import contextlib
import json
import logging
import sqlite3
from pathlib import Path
from threading import Event, Thread
from typing import TYPE_CHECKING
from uuid import uuid4

from hodos.analytics import calculate
from hodos.assessment import AssessmentConfig, assess
from hodos.detection import MediaError, analyze, model_snapshot, resolve_model, scene_sources
from hodos.detection_types import AnalysisResult, DetectionConfig, JobStatus, JobView, Progress
from hodos.gpu_lock import GpuBusy, gpu_lease, runtime_lease
from hodos.research import now, sha256, storage_guard, within, write_json

if TYPE_CHECKING:
    from hodos.projects import Project

LOGGER = logging.getLogger(__name__)
TERMINAL = frozenset({"cancelled", "completed", "failed", "interrupted"})
BATCH = "analysis-batch-v1"


class AnalysisJobs:
    def __init__(self, root: Path, project: Project | None = None):
        self.root = root
        self.project = project
        self.base = (
            within(project.path, Path("analyses"))
            if project
            else within(root, Path("artifacts/analysis"))
        )
        self.db = project.db if project else self.base / "jobs.sqlite"
        self.stopped = Event()
        self.wake = Event()
        self.thread: Thread | None = None

    @contextlib.contextmanager
    def connect(self):
        if self.project:
            with self.project.connect() as connection:
                yield connection
            return
        with contextlib.closing(sqlite3.connect(self.db, timeout=5)) as connection, connection:
            yield connection

    def start(self):
        self.base.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, created_at TEXT NOT NULL, status TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    job_id TEXT NOT NULL, sequence INTEGER NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY (job_id, sequence)
                );
                """)
        self.thread = Thread(target=self._worker, name="hodos-analysis", daemon=True)
        self.thread.start()

    def close(self):
        self.stopped.set()
        self.wake.set()
        if self.thread:
            self.thread.join(timeout=0.8)

    def job_directory(self, key: str) -> Path:
        if len(key) != 32 or any(char not in "0123456789abcdef" for char in key):
            raise KeyError(key)
        return within(self.base, Path(key))

    def new(self, config: DetectionConfig) -> tuple[JobView, Path]:
        model, _, _ = resolve_model(self.root, config)
        job = JobView(
            id=uuid4().hex,
            status="pending",
            configuration=config,
            model=model_snapshot(model),
            scene_models={
                role: model_snapshot(spec[1])
                for role, spec in scene_sources(self.root, config).items()
            },
            progress=Progress(updated_at=now()),
        )
        directory = self.job_directory(job.id)
        directory.mkdir(exist_ok=False)
        return job, directory / f"input.{config.extension}"

    def submit(
        self, job: JobView, media_name: str | None = None, media_id: str | None = None
    ) -> None:
        with self.connect() as db:
            self._submit(db, job, media_name, media_id)
        self.wake.set()

    def _submit(self, db: sqlite3.Connection, job: JobView, name: str | None, media_id: str | None):
        db.execute(
            "INSERT INTO jobs VALUES (?, ?, ?, ?)",
            (job.id, now(), job.status, job.model_dump_json()),
        )
        if self.project:
            self.project.bind_job(db, job, self.input_path(job), name, media_id)
        self._event(db, job)

    def submit_batch(
        self, batch_id: str, media_ids: list[str], config: DetectionConfig, downstream: bool
    ) -> list[JobView]:
        from hodos.projects import ProjectError, file_copy

        project = self.project
        if project is None:
            raise ProjectError("project_required")
        parameters = [media_ids, config.model_dump(mode="json"), downstream]

        def replay(db):
            existing = db.execute(
                "SELECT payload FROM records WHERE kind=? AND id=?", (BATCH, batch_id)
            ).fetchone()
            if existing is None:
                return None
            record = json.loads(existing[0])
            if record["parameters"] != parameters:
                raise ProjectError("analysis_configuration")
            return [self.get(key) for key in record["jobs"]]

        with project.connect(True) as db:
            prior = replay(db)
        if prior is not None:
            return prior
        media = {row.id: row for row in project.media()}
        items = [media[key] for key in media_ids]
        volume = sum(row.size for row in items)
        limit = (64 if config.kind == "image" else 512) * 1024**2
        if volume > 2 * 1024**3 or any(row.size > limit for row in items):
            raise MediaError("media_limit")
        storage_guard(project.path, volume + 128 * 1024**2)
        staged: list[JobView] = []
        committed = False
        try:
            for row in items:
                source = project.media_path(row)
                if source is None or not source.is_file():
                    raise ProjectError("media_missing")
                item_config = DetectionConfig.model_validate(
                    config.model_dump() | {"extension": row.extension}
                )
                job, spool = self.new(item_config)
                staged.append(job)
                job.batch_id = batch_id
                job.downstream = "pending" if downstream else None
                file_copy(source, spool, row.sha256)
            with self.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                prior = replay(db)
                if prior is not None:
                    return prior
                for job, row in zip(staged, items, strict=True):
                    self._submit(db, job, row.name, row.id)
                payload = json.dumps({"parameters": parameters, "jobs": [job.id for job in staged]})
                db.execute("INSERT INTO records VALUES (?,?,?,?)", (BATCH, batch_id, "", payload))
            committed = True
            self.wake.set()
            return staged
        finally:
            if not committed:
                for job in staged:
                    self.remove_input(job)
                    self.job_directory(job.id).rmdir()

    def listing(self, active: bool = False) -> list[JobView]:
        clause = "WHERE status IN ('pending', 'running', 'cancelling')" if active else ""
        with self.connect() as db:
            rows = db.execute(
                f"SELECT payload FROM jobs {clause} ORDER BY created_at, rowid"
            ).fetchall()
        return [JobView.model_validate_json(row[0]) for row in rows]

    def get(self, key: str) -> JobView:
        self.job_directory(key)
        with self.connect() as db:
            row = db.execute("SELECT payload FROM jobs WHERE id=?", (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        return JobView.model_validate_json(row[0])

    def events(self, key: str, after: int) -> list[JobView]:
        self.get(key)
        with self.connect() as db:
            rows = db.execute(
                "SELECT payload FROM events WHERE job_id=? AND sequence>? ORDER BY sequence",
                (key, after),
            ).fetchall()
        return [JobView.model_validate_json(row[0]) for row in rows]

    @staticmethod
    def _event(db, view: JobView):
        sequence = view.progress.sequence
        db.execute(
            "INSERT INTO events VALUES (?, ?, ?)", (view.id, sequence, view.model_dump_json())
        )
        db.execute("DELETE FROM events WHERE job_id=? AND sequence<?", (view.id, sequence - 127))

    def change(
        self,
        key: str,
        allowed: set[str],
        status: JobStatus | None = None,
        progress: tuple[int, int, int | None, int] | None = None,
        evidence: tuple[AnalysisResult, str] | None = None,
        **fields,
    ) -> JobView | None:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload FROM jobs WHERE id=?", (key,)).fetchone()
            if row is None:
                raise KeyError(key)
            view = JobView.model_validate_json(row[0])
            if view.status not in allowed:
                return None
            if status:
                view.status = status
            if evidence and self.project:
                self.project.committed_result(db, key, *evidence)
            if self.project and view.downstream == "pending" and view.status in TERMINAL:
                view.downstream = "skipped"
                if view.status == "completed" and evidence is not None:
                    try:
                        analytics = calculate(evidence[0])
                        assessment = assess(analytics, AssessmentConfig())
                        self.project.persist_products(db, analytics, assessment)
                        view.downstream = "ready"
                    except ValueError:
                        view.downstream = "error"
                        LOGGER.warning("Automatic assessment failed for analysis %s", key)
            if progress:
                decoded, analyzed, total, detections = progress
                view.progress.decoded_frames = decoded
                view.progress.analyzed_frames = analyzed
                view.progress.total_frames = total
                view.progress.detections = detections
            for name, value in fields.items():
                setattr(view, name, value)
            view.progress.sequence += 1
            view.progress.updated_at = now()
            db.execute(
                "UPDATE jobs SET status=?, payload=? WHERE id=?",
                (view.status, view.model_dump_json(), key),
            )
            self._event(db, view)
        return view

    def cancel(self, key: str) -> JobView:
        view = self.change(key, {"pending"}, status="cancelled", waiting_for_gpu=False)
        if view:
            self.remove_input(view)
            return view
        view = self.change(key, {"running"}, status="cancelling")
        return view or self.get(key)

    def result(self, key: str) -> Path:
        view = self.get(key)
        path = self.job_directory(key) / "result.json"
        if not view.result_available or not path.is_file():
            raise FileNotFoundError(key)
        if self.project:
            with self.project.connect(True) as db:
                result = db.execute(
                    "SELECT result_sha256 FROM analyses WHERE id=?", (key,)
                ).fetchone()
            if not result or sha256(path) != result[0]:
                raise FileNotFoundError(key)
        return path

    def input_path(self, job: JobView) -> Path:
        return self.job_directory(job.id) / f"input.{job.configuration.extension}"

    def remove_input(self, job: JobView):
        self.input_path(job).unlink(missing_ok=True)

    def _worker(self):
        while not self.stopped.is_set():
            try:
                with runtime_lease(self.root, "analysis-worker"):
                    for job in self.listing(active=True):
                        if job.status == "pending" and not self.input_path(job).is_file():
                            self.change(
                                job.id,
                                {"pending"},
                                status="interrupted",
                                error="engine_interrupted",
                                waiting_for_gpu=False,
                            )
                        if job.status in {"running", "cancelling"}:
                            evidence = None
                            artifact = self.job_directory(job.id) / "result.json"
                            if self.project and artifact.is_file():
                                with contextlib.suppress(ValueError, OSError):
                                    evidence = (
                                        AnalysisResult.model_validate_json(artifact.read_bytes()),
                                        sha256(artifact),
                                    )
                            if evidence and self.project:
                                try:
                                    self.change(
                                        job.id,
                                        {"running", "cancelling"},
                                        status="interrupted",
                                        error="engine_interrupted",
                                        result_available=True,
                                        evidence=evidence,
                                    )
                                    self.remove_input(job)
                                    continue
                                except (ValueError, sqlite3.Error):
                                    LOGGER.warning(
                                        "Interrupted project evidence could not be committed"
                                    )
                            self.change(
                                job.id,
                                {"running", "cancelling"},
                                status="interrupted",
                                error="engine_interrupted",
                            )
                            self.remove_input(job)
                    self._loop()
                return
            except GpuBusy:
                self.stopped.wait(0.5)

    def _loop(self):
        while not self.stopped.is_set():
            processed = False
            try:
                for job in self.listing(active=True):
                    if job.status != "pending" or self.stopped.is_set():
                        continue
                    try:
                        lease = (
                            gpu_lease(self.root, 0)
                            if job.configuration.device == "cuda"
                            else contextlib.nullcontext()
                        )
                        with lease:
                            self._process(job)
                        processed = True
                        break
                    except GpuBusy:
                        if not job.waiting_for_gpu:
                            self.change(job.id, {"pending"}, waiting_for_gpu=True)
            except (OSError, sqlite3.Error):
                LOGGER.exception("Analysis work queue failed")
            if not processed:
                self.wake.wait(0.5)
                self.wake.clear()

    def _process(self, job: JobView) -> None:
        claimed = self.change(job.id, {"pending"}, status="running", waiting_for_gpu=False)
        if not claimed:
            return

        def publish(decoded, analyzed, total, detections) -> bool:
            if self.stopped.is_set():
                return False
            return (
                self.change(job.id, {"running"}, progress=(decoded, analyzed, total, detections))
                is not None
            )

        try:
            result = analyze(
                self.root,
                job.id,
                self.input_path(job),
                job.configuration,
                publish,
                expected_model=job.model,
                expected_scene_models=job.scene_models if job.configuration.scene else None,
            )
            try:
                storage_guard(self.project.path if self.project else self.root, 128 * 1024**2)
            except OSError as exc:
                raise MediaError("storage_floor") from exc
            artifact = self.job_directory(job.id) / "result.json"
            write_json(artifact, result)
            stopped = self.stopped.is_set()
            self.change(
                job.id,
                {"running", "cancelling"},
                status="interrupted" if stopped else result.status,
                result_available=True,
                evidence=(result, sha256(artifact)) if self.project else None,
                error="engine_interrupted"
                if stopped
                else (result.errors[0] if result.errors else None),
            )
        except Exception as exc:
            error = str(exc) if isinstance(exc, MediaError) else "inference_failed"
            LOGGER.warning("Analysis %s failed: %s", job.id, type(exc).__name__)
            self.change(job.id, {"running", "cancelling"}, status="failed", error=error)
        finally:
            self.remove_input(job)
