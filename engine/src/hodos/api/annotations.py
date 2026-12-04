"""Authenticated project routes for the annotation workspace."""

from typing import Literal

from fastapi import APIRouter
from fastapi.encoders import jsonable_encoder
from starlette.responses import Response

from hodos import annotations
from hodos.annotation_panels import load_catalog
from hodos.annotation_types import Alias, Contract, Key, MarkInput, PanelInput, ResolutionInput
from hodos.annotations import summary_csv
from hodos.api.projects import mapped
from hodos.projects import ProjectError, ProjectSessions
from hodos.research import within


class NewPanel(PanelInput):
    project_id: Key


class Actor(Contract):
    actor: Alias


class Submit(Actor):
    inspected: Literal[True]


class ImportPanel(Contract):
    project_id: Key
    preset_id: Alias
    annotators: tuple[Alias, Alias]
    reviewer: Alias


def annotation_router(sessions: ProjectSessions) -> APIRouter:
    router = APIRouter(prefix="/current/annotations")

    def active(expected: str):
        project = sessions.require()
        if project.manifest.id != expected:
            raise ProjectError("project_busy")
        return project

    @router.get("")
    def panels():
        return mapped(annotations.list_panels, mapped(sessions.require))

    @router.get("/catalog")
    def catalog():
        return [
            {"id": key, "title": row["title"], "split": row["split"], "task": row["task"]}
            for key, row in mapped(load_catalog, sessions.root).items()
        ]

    @router.post("/catalog", status_code=201)
    def create_preset(data: ImportPanel):
        def install():
            with sessions.lock:
                project = active(data.project_id)
                spec = load_catalog(sessions.root)[data.preset_id].copy()
                path = within(sessions.root, spec.pop("path"))
                from hodos.research import verify_hash

                verify_hash(path, spec.pop("sha256"))
                media, _ = project.import_media(path, False, "Hodos prepared annotation media")
                request = PanelInput.model_validate(
                    spec
                    | {
                        "media_id": media.id,
                        "annotators": data.annotators,
                        "reviewer": data.reviewer,
                    }
                )
                return annotations.metadata(annotations.create(project, request))

        return mapped(install)

    @router.post("", status_code=201)
    def create(data: NewPanel):
        def install():
            with sessions.lock:
                project = active(data.project_id)
                return annotations.metadata(
                    annotations.create(
                        project,
                        PanelInput.model_validate(data.model_dump(exclude={"project_id"})),
                    )
                )

        return mapped(install)

    @router.get("/{key}/frame/{index}")
    def frame(key: Key, index: int):
        project = mapped(sessions.require)
        panel = mapped(annotations.get, project, key)
        return Response(
            mapped(annotations.frame_image, project, panel, index),
            media_type="image/jpeg",
            headers={"Cache-Control": "no-store"},
        )

    @router.get("/{key}/work")
    def work(key: Key, actor: Alias):
        return mapped(
            annotations.view, mapped(annotations.get, mapped(sessions.require), key), actor
        )

    @router.post("/{key}/mark")
    def mark(key: Key, data: MarkInput):
        return mapped(annotations.save_mark, mapped(sessions.require), key, data)

    @router.post("/{key}/submit", status_code=204)
    def submit(key: Key, data: Submit):
        mapped(annotations.submit, mapped(sessions.require), key, data.actor)

    @router.post("/{key}/resolve", status_code=204)
    def resolve(key: Key, data: ResolutionInput):
        mapped(annotations.resolve, mapped(sessions.require), key, data)

    @router.post("/{key}/seal", status_code=204)
    def finalize(key: Key, data: Actor):
        mapped(annotations.seal, mapped(sessions.require), key, data.actor)

    @router.get("/{key}/export")
    def export(key: Key, actor: Alias, format: Literal["json", "csv"] = "json"):
        result = jsonable_encoder(
            mapped(
                annotations.export, mapped(annotations.get, mapped(sessions.require), key), actor
            )
        )
        if format == "csv":
            return Response(
                summary_csv(result),
                media_type="text/csv",
                headers={"Content-Disposition": f'attachment; filename="annotation-{key}.csv"'},
            )
        return result

    return router
