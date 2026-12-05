"""HTTP entry points for authenticated analysis, local spooling and export."""

from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, Response

from hodos.analytics import as_csv, calculate
from hodos.assessment import REGISTRY, AssessmentConfig, assess
from hodos.assessment import as_csv as assessment_csv
from hodos.detection import MediaError, available_models
from hodos.detection_types import AnalysisResult, DetectionConfig, JobView
from hodos.projects import KEY, Key, ProjectError, ProjectSessions
from hodos.research import storage_guard

IMAGE_LIMIT = 64 * 1024**2
VIDEO_LIMIT = 512 * 1024**2


class AssessmentRequest(BaseModel):
    configuration: AssessmentConfig = Field(default_factory=AssessmentConfig)
    comparison_ids: list[str] = Field(default_factory=list, max_length=4)


class BatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Key
    media: list[Key] = Field(min_length=1, max_length=12)
    configuration: DetectionConfig
    downstream: bool = False

    @model_validator(mode="after")
    def validate_scope(self):
        if (
            len(set(self.media)) != len(self.media)
            or self.configuration.tracking.lines
            or self.configuration.tracking.regions
            or self.downstream
            and self.configuration.task != "scene"
        ):
            raise ValueError(
                "Batch requires unique media and no capture-specific counting geometry"
            )
        return self


def analysis_router(sessions: ProjectSessions) -> APIRouter:
    router = APIRouter(prefix="/v1")

    @router.get("/detection-models")
    def models() -> list[dict]:
        return available_models(sessions.jobs.root)

    @router.get("/analysis")
    def listing():
        return sessions.list_analyses()

    @router.post("/analysis/batch", status_code=202)
    def batch(payload: BatchRequest) -> list[JobView]:
        try:
            return sessions.jobs.submit_batch(
                payload.id, payload.media, payload.configuration, payload.downstream
            )
        except KeyError:
            raise HTTPException(404, "project_record_unknown") from None
        except ProjectError as exc:
            raise HTTPException(409, str(exc)) from exc
        except (MediaError, ValueError) as exc:
            code = str(exc) if isinstance(exc, MediaError) else "analysis_configuration"
            raise HTTPException(422, code) from exc
        except OSError:
            raise HTTPException(507, "storage_floor") from None

    @router.post("/analysis", status_code=202)
    async def submit(request: Request) -> JobView:
        try:
            header = request.headers.get("x-hodos-analysis", "")
            if len(header) > 12000:
                raise ValueError
            config = DetectionConfig.model_validate_json(header)
            downstream = request.headers.get("x-hodos-downstream") == "assessment"
            if downstream and (sessions.project is None or config.task != "scene"):
                raise ValueError
            limit = IMAGE_LIMIT if config.kind == "image" else VIDEO_LIMIT
            length = int(request.headers.get("content-length", "0"))
        except (ValueError, ValidationError):
            raise HTTPException(422, "analysis_configuration") from None
        if not 0 < length <= limit:
            raise HTTPException(413, "media_limit")
        try:
            storage_guard(
                sessions.project.path if sessions.project else sessions.jobs.root,
                length + 64 * 1024**2,
            )
        except OSError:
            raise HTTPException(507, "storage_floor") from None
        try:
            job, path = await run_in_threadpool(sessions.jobs.new, config)
            job.downstream = "pending" if downstream else None
        except MediaError as exc:
            raise HTTPException(422, str(exc)) from exc
        try:
            size = 0
            with path.open("xb") as output:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > length:
                        raise HTTPException(413, "media_limit")
                    output.write(chunk)
            if size != length:
                raise HTTPException(422, "media_upload_incomplete")
            if sessions.project:
                name = request.headers.get("x-hodos-media-name", "")[:2048]
                media_id = request.headers.get("x-hodos-media-id")
                if media_id is not None and not KEY.fullmatch(media_id):
                    raise HTTPException(422, "analysis_configuration")
                await run_in_threadpool(sessions.jobs.submit, job, unquote(name), media_id)
            else:
                await run_in_threadpool(sessions.jobs.submit, job)
        except BaseException as exc:
            path.unlink(missing_ok=True)
            if isinstance(exc, ProjectError):
                raise HTTPException(409, str(exc)) from exc
            raise
        return job

    @router.get("/analysis/{key}")
    def inspect(key: str) -> JobView:
        try:
            return sessions.jobs.get(key)
        except KeyError:
            raise HTTPException(404, "job_unknown") from None

    @router.get("/analysis/{key}/events")
    def events(key: str, after: int = -1) -> list[JobView]:
        try:
            return sessions.jobs.events(key, after)
        except KeyError:
            raise HTTPException(404, "job_unknown") from None

    @router.post("/analysis/{key}/cancel")
    def cancel(key: str) -> JobView:
        try:
            return sessions.jobs.cancel(key)
        except KeyError:
            raise HTTPException(404, "job_unknown") from None

    @router.get("/analysis/{key}/result")
    def result(key: str, download: bool = False):
        try:
            path = sessions.jobs.result(key)
        except (KeyError, FileNotFoundError):
            raise HTTPException(404, "result_unavailable") from None
        return FileResponse(
            path, media_type="application/json", filename=f"hodos-{key}.json" if download else None
        )

    @router.get("/analysis/{key}/analytics")
    def analytics(key: str, bin_seconds: int = Query(5, ge=1, le=3600), csv: bool = False):
        try:
            path = sessions.jobs.result(key)
        except (KeyError, FileNotFoundError):
            raise HTTPException(404, "result_unavailable") from None
        try:
            report = calculate(AnalysisResult.model_validate_json(path.read_bytes()), bin_seconds)
        except ValueError:
            raise HTTPException(422, "analytics_scene_required") from None
        if sessions.project:
            sessions.project.save_products(report)
        if csv:
            return Response(as_csv(report), media_type="text/csv")
        return report

    @router.get("/assessment-method")
    def assessment_method():
        return {"configuration": AssessmentConfig(), "registry": REGISTRY}

    @router.post("/analysis/{key}/assessment")
    def assessment(key: str, payload: AssessmentRequest, csv: bool = False):
        def load(analysis_id: str):
            path = sessions.jobs.result(analysis_id)
            return calculate(AnalysisResult.model_validate_json(path.read_bytes()))

        try:
            analytics = load(key)
            report = assess(
                analytics,
                payload.configuration,
                tuple(load(i) for i in payload.comparison_ids if i != key),
            )
        except (KeyError, FileNotFoundError):
            raise HTTPException(404, "result_unavailable") from None
        except ValueError:
            raise HTTPException(422, "assessment_inputs") from None
        if sessions.project:
            sessions.project.save_products(analytics, report)
        if csv:
            return Response(assessment_csv(report), media_type="text/csv")
        return report

    return router
