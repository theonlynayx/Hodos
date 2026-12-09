"""Authenticated project, media, archive and research export routes."""

import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, Response

from hodos.analysis_jobs import AnalysisJobs
from hodos.geo_store import GeographyStore, photo_location
from hodos.media_previews import IMAGE_EXTENSIONS, inspect_media, thumbnail
from hodos.project_archive import LIMIT, restore_archive, write_archive
from hodos.project_reports import save_report
from hodos.project_schema import ProjectKind
from hodos.projects import (
    EXTENSIONS,
    Key,
    Media,
    Metadata,
    Project,
    ProjectError,
    ProjectSessions,
    external,
)
from hodos.recommendations import assess_site, generate
from hodos.research import storage_guard


class PathInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=1024)


class CreateProject(Metadata):
    parent: str | None = Field(default=None, max_length=1024)
    kind: ProjectKind = "research"


class RecentPin(PathInput):
    pinned: bool


class ProjectStartup(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    reopen: bool


class MediaInput(PathInput):
    embedded: bool = False
    reference: str = Field(default="", max_length=2000)


class MediaRemoval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[Key] = Field(min_length=1, max_length=250)


class MediaSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference: str = Field(max_length=2000)


class ReportDestination(PathInput):
    format: Literal["json", "csv", "md"] = "json"


class ArchiveOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    include_embedded: bool = False
    backup: bool = False


class SiteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    site: Key
    snapshot: Key


class SegmentInput(SiteInput):
    segment: Key


def mapped(operation, *args):
    try:
        return operation(*args)
    except ProjectError as exc:
        status = 409 if str(exc) in {"project_busy", "media_changed"} else 422
        raise HTTPException(status, str(exc)) from exc
    except KeyError:
        raise HTTPException(404, "project_record_unknown") from None
    except FileNotFoundError:
        raise HTTPException(404, "project_file_unknown") from None
    except OSError:
        raise HTTPException(507, "project_storage") from None
    except (sqlite3.Error, ValueError):
        raise HTTPException(422, "project_integrity") from None


def project_router(sessions: ProjectSessions) -> APIRouter:
    from hodos.api.annotations import annotation_router

    router = APIRouter(prefix="/v1/projects")
    router.include_router(annotation_router(sessions))

    def snapshot():
        return sessions.state()

    def from_archive(path: Path, duplicate=False):
        with sessions.lock:
            sessions.ensure_idle()
            project = restore_archive(path, sessions.base, duplicate)
            sessions.activate(project)
            return snapshot()

    @router.get("")
    def state():
        return mapped(snapshot)

    @router.post("/recent/pin")
    def recent_pin(data: RecentPin):
        mapped(sessions.set_recent_pin, mapped(external, data.path), data.pinned)
        return mapped(snapshot)

    @router.post("/recent/remove")
    def recent_remove(data: PathInput):
        mapped(sessions.remove_recent, mapped(external, data.path))
        return mapped(snapshot)

    @router.post("/recent/clear")
    def recent_clear():
        mapped(sessions.remove_recent)
        return mapped(snapshot)

    @router.get("/startup")
    def startup():
        return {"reopen": mapped(sessions.startup_reopen)}

    @router.post("/startup")
    def save_startup(data: ProjectStartup):
        return {"reopen": mapped(sessions.set_startup_reopen, data.reopen)}

    @router.post("/recent/thumbnail")
    def recent_thumbnail(data: PathInput):
        project = mapped(sessions.recent_project, mapped(external, data.path))
        for item in mapped(project.media)[:8]:
            try:
                content = thumbnail(project, item, sessions.root / "cache/media-thumbnails-v1")
                return Response(content, media_type="image/jpeg")
            except (OSError, ProjectError):
                continue
        raise HTTPException(404, "project_file_unknown")

    @router.get("/current/activity")
    def project_activity():
        return mapped(mapped(sessions.require).activity)

    @router.post("/lifecycle/create", status_code=201)
    def create(data: CreateProject):
        parent = mapped(external, data.parent) if data.parent is not None else None
        metadata = Metadata.model_validate(data.model_dump(exclude={"parent", "kind"}))
        mapped(sessions.create, metadata, parent, data.kind)
        return mapped(snapshot)

    @router.post("/lifecycle/open")
    def open_project(data: PathInput):
        selected = mapped(Project.open, mapped(external, data.path))
        mapped(sessions.activate, selected)
        return mapped(snapshot)

    @router.post("/lifecycle/close")
    def close_project():
        mapped(sessions.activate, None)
        return mapped(snapshot)

    @router.post("/lifecycle/import", status_code=201)
    def import_archive(data: PathInput):
        return mapped(from_archive, mapped(external, data.path))

    @router.post("/lifecycle/upload", status_code=201)
    async def upload_archive(request: Request):
        try:
            length = int(request.headers.get("content-length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= LIMIT:
            raise HTTPException(413, "archive_limit")
        mapped(storage_guard, sessions.base, length)
        with TemporaryDirectory(prefix=".upload-", dir=sessions.base) as directory:
            path = Path(directory) / "project.zip"
            size = 0
            with path.open("xb") as stream:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > length:
                        raise HTTPException(413, "archive_limit")
                    stream.write(chunk)
            if size != length:
                raise HTTPException(422, "archive_integrity")
            return await run_in_threadpool(mapped, from_archive, path)

    @router.post("/lifecycle/duplicate", status_code=201)
    def duplicate(data: ArchiveOptions):
        with sessions.lock:
            mapped(sessions.ensure_idle)
            path = mapped(write_archive, mapped(sessions.require), data.include_embedded, True)
            return mapped(from_archive, path, True)

    @router.post("/current/save")
    def save(data: Metadata):
        project = mapped(sessions.require)
        mapped(sessions.save, project, data)
        return mapped(snapshot)

    @router.get("/current/media")
    def media():
        project = mapped(sessions.require)
        links = {}
        for site in sessions.geography.sites():
            for observation in sessions.geography.observations(site):
                links.setdefault(observation.source_sha256, []).append(
                    {
                        "id": observation.id,
                        "site": site.id,
                        "site_label": site.label,
                        "snapshot": observation.snapshot_id,
                        "segments": observation.segment_ids,
                        "method": observation.method,
                        "confirmed": observation.confirmed,
                    }
                )
        states = project.media_analysis_states()
        durations = project.media_durations()
        return [
            item.model_dump()
            | {
                "state": project.media_state(item),
                "associations": links.get(item.sha256, []),
                "analysis_states": states.get(item.id, []),
                "duration_seconds": durations.get(item.id),
            }
            for item in project.media()
        ]

    @router.post("/current/media/remove")
    def media_remove(data: MediaRemoval):
        project = mapped(sessions.require)
        mapped(project.remove_unused_media, data.ids)
        return {"removed": True}

    @router.post("/current/media/{key}/source")
    def media_source(key: Key, data: MediaSource):
        project = mapped(sessions.require)
        mapped(project.update_media_source, key, data.reference)
        return {"saved": True}

    @router.post("/current/media", status_code=201)
    def import_media(data: MediaInput):
        project = mapped(sessions.require)
        item, duplicate = mapped(
            project.import_media, mapped(external, data.path), data.embedded, data.reference
        )
        return {"media": item, "duplicate": duplicate}

    @router.post("/current/media/list-folder")
    def list_media_folder(data: PathInput):
        mapped(sessions.require)
        folder = mapped(external, data.path)
        if not folder.is_dir():
            raise HTTPException(422, "project_path")
        paths: list[str] = []
        unsupported = 0
        try:
            for item in folder.iterdir():
                if item.is_symlink() or not item.is_file():
                    continue
                if item.suffix.lower().lstrip(".") not in EXTENSIONS:
                    unsupported += 1
                    continue
                if len(paths) == 250:
                    return {"paths": paths, "bounded": True, "unsupported": unsupported}
                paths.append(str(item))
        except OSError as exc:
            raise HTTPException(422, "project_path") from exc
        return {"paths": paths, "bounded": False, "unsupported": unsupported}

    @router.get("/current/media/{key}/details")
    def media_details(key: Key):
        project = mapped(sessions.require)
        items = project.media(key)
        if not items:
            raise HTTPException(404, "project_record_unknown")
        item = items[0]
        details = mapped(inspect_media, project, item)
        source = mapped(project.media_path, item)
        return details | {
            "gps": photo_location(source) if source and item.extension in IMAGE_EXTENSIONS else None
        }

    @router.get("/current/media/{key}/thumbnail")
    def media_thumbnail(key: Key):
        project = mapped(sessions.require)
        items = project.media(key)
        if not items:
            raise HTTPException(404, "project_record_unknown")
        content = mapped(thumbnail, project, items[0], sessions.root / "cache/media-thumbnails-v1")
        return Response(content, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @router.post("/current/media/{key}/relink")
    def relink(key: Key, data: PathInput):
        return mapped(mapped(sessions.require).relink, key, mapped(external, data.path))

    def verified_content(project: Project, item: Media):
        state = project.media_state(item)
        path = project.media_path(item)
        if state != "verified" or path is None:
            raise HTTPException(409, f"media_{state}")
        return FileResponse(path, filename=item.name, content_disposition_type="inline")

    @router.get("/current/media/{key}/content")
    def content(key: Key):
        project = mapped(sessions.require)
        row = project.media(key)
        if not row:
            raise HTTPException(404, "project_record_unknown")
        return verified_content(project, row[0])

    @router.get("/current/analyses/{key}/media")
    def analysis_media(key: Key):
        project = mapped(sessions.require)
        item = mapped(project.analysis_media, key)
        if item is None:
            raise HTTPException(404, "project_record_unknown")
        return item

    @router.get("/current/available")
    def available():
        mapped(sessions.require)
        queue = AnalysisJobs(sessions.root)
        geography = GeographyStore(sessions.root)
        return {
            "analyses": [job for job in queue.listing() if job.result_available]
            if queue.db.exists()
            else [],
            "sites": geography.sites(),
        }

    @router.post("/current/adopt-analysis/{key}")
    def adopt_analysis(key: Key):
        project = mapped(sessions.require)
        return mapped(project.adopt, AnalysisJobs(sessions.root), key)

    @router.post("/current/adopt-site/{key}")
    def adopt_site(key: Key):
        return mapped(mapped(sessions.require).adopt_site, GeographyStore(sessions.root), key)

    @router.post("/current/archive")
    def archive(data: ArchiveOptions):
        path = mapped(write_archive, mapped(sessions.require), data.include_embedded, data.backup)
        return FileResponse(path, filename=path.name, media_type="application/zip")

    @router.post("/current/recommendations")
    def recommendations(data: SegmentInput):
        return mapped(
            generate,
            mapped(sessions.require),
            sessions.geography,
            data.site,
            data.snapshot,
            data.segment,
        )

    @router.post("/current/recommendations/site")
    def site_recommendations(data: SiteInput):
        return mapped(
            assess_site, mapped(sessions.require), sessions.geography, data.site, data.snapshot
        )

    @router.get("/current/recommendations")
    def recommendation_history():
        project = mapped(sessions.require)
        with project.connect(True) as db:
            return [
                json.loads(row[0])
                for row in db.execute("SELECT payload FROM recommendations ORDER BY recorded_at,id")
            ]

    @router.post("/current/report-to")
    def report_to(request: ReportDestination):
        directory = mapped(external, request.path)
        if not directory.is_dir():
            raise HTTPException(422, "project_path")
        project = mapped(sessions.require)
        data, config = mapped(save_report, project, sessions.geography, request.format)
        mapped(storage_guard, directory, len(data))
        target = directory / f"hodos-research-{config[:12]}.{request.format}"
        try:
            with target.open("xb") as output:
                output.write(data)
        except FileExistsError as exc:
            raise HTTPException(409, "project_export_exists") from exc
        except OSError as exc:
            raise HTTPException(422, "project_path") from exc
        return {"name": target.name}

    @router.get("/current/report")
    def report(format: Literal["json", "csv", "md"] = "json"):
        project = mapped(sessions.require)
        data, config = mapped(save_report, project, sessions.geography, format)
        return Response(
            data,
            media_type={"json": "application/json", "csv": "text/csv", "md": "text/markdown"}[
                format
            ],
            headers={"Content-Disposition": f'attachment; filename="hodos-{config[:12]}.{format}"'},
        )

    return router
