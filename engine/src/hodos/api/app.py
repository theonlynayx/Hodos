"""Create the authenticated local HTTP service."""

import logging
from contextlib import asynccontextmanager
from secrets import compare_digest
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from hodos import __version__
from hodos.api.analysis import analysis_router
from hodos.api.geography import geographic_router
from hodos.api.model_lab import ModelLab, lab_figure, local_storage, model_lab
from hodos.api.projects import project_router
from hodos.core.capabilities import SystemCapabilities, collect_capabilities
from hodos.core.config import LOOPBACK, EngineSettings
from hodos.projects import ProjectSessions
from hodos.research import workspace

LOGGER = logging.getLogger(__name__)


class Health(BaseModel):
    status: Literal["ok"] = "ok"


class Version(BaseModel):
    engine: str = __version__
    api: Literal[1] = 1


def create_app(settings: EngineSettings) -> ASGIApp:
    sessions = ProjectSessions(workspace())

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        sessions.jobs.start()
        try:
            yield
        finally:
            sessions.jobs.close()

    app = FastAPI(
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
        telemetry={"tracing": False, "metrics": False, "logs": False, "auto_configure": False},
    )
    expected = b"Bearer " + settings.token.get_secret_value().encode("ascii")

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _error: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "invalid_request"}, status_code=422)

    @app.middleware("http")
    async def authorize(request: Request, call_next: RequestResponseEndpoint) -> Response:
        origin = request.headers.getlist("origin")
        auth = request.headers.getlist("authorization")
        if origin and origin != [settings.origin]:
            result = JSONResponse({"detail": "origin_forbidden"}, status_code=403)
        elif len(auth) != 1 or not compare_digest(auth[0].encode("latin-1"), expected):
            result = JSONResponse({"detail": "unauthorized"}, status_code=401)
            result.headers["WWW-Authenticate"] = "Bearer"
        else:
            try:
                path = request.scope["path"]
                scoped = path.startswith(("/v1/analysis", "/v1/geography", "/v1/projects/current"))
                if scoped and path != "/v1/projects/current/available":
                    with sessions.operation():
                        result = await call_next(request)
                else:
                    result = await call_next(request)
            except Exception as exc:
                LOGGER.error("request_failed", extra={"error_type": type(exc).__name__})
                result = JSONResponse({"detail": "engine_error"}, status_code=500)
        result.headers["Cache-Control"] = "no-store"
        return result

    @app.get("/v1/health")
    def health() -> Health:
        return Health()

    @app.get("/v1/version")
    def version() -> Version:
        return Version()

    @app.get("/v1/capabilities")
    def capabilities() -> SystemCapabilities:
        return collect_capabilities()

    app.get("/v1/model-lab", response_model=ModelLab)(model_lab)
    app.get("/v1/model-lab/{experiment}/figure/{figure}")(lab_figure)
    app.get("/v1/local-storage")(local_storage)
    app.include_router(analysis_router(sessions))
    app.include_router(geographic_router(sessions))
    app.include_router(project_router(sessions))

    cors = CORSMiddleware(
        app,
        allow_origins=[settings.origin],
        allow_methods=["GET", "POST"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Hodos-Analysis",
            "X-Hodos-Media-Name",
            "X-Hodos-Media-Id",
            "X-Hodos-Downstream",
        ],
        max_age=0,
    )
    return TrustedHostMiddleware(cors, allowed_hosts=[LOOPBACK])
