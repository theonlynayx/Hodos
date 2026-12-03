"""HTTP entry points for authenticated analysis, local spooling and export."""

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, Response

from hodos.analysis_jobs import AnalysisJobs
from hodos.analytics import as_csv, calculate
from hodos.detection import MediaError, available_models
from hodos.detection_types import AnalysisResult, DetectionConfig, JobView
from hodos.research import storage_guard

IMAGE_LIMIT = 64 * 1024**2
VIDEO_LIMIT = 512 * 1024**2


def analysis_router(jobs: AnalysisJobs) -> APIRouter:
    router = APIRouter(prefix="/v1")

    @router.get("/detection-models")
    def models() -> list[dict]:
        return available_models(jobs.root)

    @router.get("/analysis")
    def listing() -> list[JobView]:
        return jobs.listing()

    @router.post("/analysis", status_code=202)
    async def submit(request: Request) -> JobView:
        try:
            header = request.headers.get("x-hodos-analysis", "")
            if len(header) > 12000:
                raise ValueError
            config = DetectionConfig.model_validate_json(header)
            limit = IMAGE_LIMIT if config.kind == "image" else VIDEO_LIMIT
            length = int(request.headers.get("content-length", "0"))
        except (ValueError, ValidationError):
            raise HTTPException(422, "analysis_configuration") from None
        if not 0 < length <= limit:
            raise HTTPException(413, "media_limit")
        try:
            storage_guard(jobs.root, length + 64 * 1024**2)
        except OSError:
            raise HTTPException(507, "storage_floor") from None
        try:
            job, path = await run_in_threadpool(jobs.new, config)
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
            await run_in_threadpool(jobs.submit, job)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return job

    @router.get("/analysis/{key}")
    def inspect(key: str) -> JobView:
        try:
            return jobs.get(key)
        except KeyError:
            raise HTTPException(404, "job_unknown") from None

    @router.get("/analysis/{key}/events")
    def events(key: str, after: int = -1) -> list[JobView]:
        try:
            return jobs.events(key, after)
        except KeyError:
            raise HTTPException(404, "job_unknown") from None

    @router.post("/analysis/{key}/cancel")
    def cancel(key: str) -> JobView:
        try:
            return jobs.cancel(key)
        except KeyError:
            raise HTTPException(404, "job_unknown") from None

    @router.get("/analysis/{key}/result")
    def result(key: str, download: bool = False):
        try:
            path = jobs.result(key)
        except (KeyError, FileNotFoundError):
            raise HTTPException(404, "result_unavailable") from None
        return FileResponse(
            path, media_type="application/json", filename=f"hodos-{key}.json" if download else None
        )

    @router.get("/analysis/{key}/analytics")
    def analytics(key: str, bin_seconds: int = Query(5, ge=1, le=3600), csv: bool = False):
        try:
            path = jobs.result(key)
        except (KeyError, FileNotFoundError):
            raise HTTPException(404, "result_unavailable") from None
        try:
            report = calculate(AnalysisResult.model_validate_json(path.read_bytes()), bin_seconds)
        except ValueError:
            raise HTTPException(422, "analytics_scene_required") from None
        if csv:
            return Response(as_csv(report), media_type="text/csv")
        return report

    return router
