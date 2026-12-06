from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.agent.worker import recover_running_turns
from app.api import health
from app.api.v1.router import router as v1_router
from app.config import Settings, get_settings
from app.db.session import dispose_engine
from app.lib.logging import configure_logging
from app.lib.problem import problem_response
from app.lib.sentry import init_sentry
from app.middleware.request_id import RequestIDMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.types.errors import AppError
from app.workflows.seed_workflows import seed_initial_data

logger = structlog.get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        configure_logging(app_settings)
        init_sentry(app_settings)
        if app_settings.seed_on_startup:
            try:
                seeded = await seed_initial_data()
                logger.info("seed_completed", seeded=seeded)
            except Exception:
                logger.exception("seed_failed")
        logger.info("app_started", environment=app_settings.app_env)
        recovered = await recover_running_turns()
        if recovered:
            logger.info("agent_runs_recovered", count=len(recovered))
        yield
        await dispose_engine()
        logger.info("app_stopped")

    app = FastAPI(
        title="AI Talent Agent",
        version=app_settings.app_version,
        lifespan=lifespan,
    )
    app.state.settings = app_settings
    app.add_middleware(SecurityHeadersMiddleware, settings=app_settings)
    app.add_middleware(RequestIDMiddleware)
    app.include_router(health.router)
    app.include_router(v1_router, prefix="/api/v1")

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return problem_response(
            request,
            status_code=exc.status_code,
            code=exc.code,
            title=exc.title,
            detail=exc.detail,
            headers=exc.headers,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        code = {
            401: "UNAUTHENTICATED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            429: "RATE_LIMITED",
        }.get(exc.status_code, "HTTP_ERROR")
        return problem_response(
            request,
            status_code=exc.status_code,
            code=code,
            title=f"HTTP {exc.status_code}",
            detail=str(exc.detail),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        logger.info("request_validation_failed", error_count=len(exc.errors()))
        return problem_response(
            request,
            status_code=400,
            code="VALIDATION_ERROR",
            title="Invalid request",
            detail="The request body or parameters are invalid.",
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_exception", error_class=type(exc).__name__)
        return problem_response(
            request,
            status_code=500,
            code="INTERNAL_ERROR",
            title="Internal server error",
            detail="An unexpected error occurred.",
        )

    _mount_frontend(app, app_settings)
    return app


def _mount_frontend(app: FastAPI, settings: Settings) -> None:
    dist = settings.resolved_frontend_dist_dir
    if not dist.is_dir():

        @app.get("/", include_in_schema=False)
        async def root() -> dict[str, str]:
            return {
                "name": "AI Talent Agent",
                "status": "ok",
                "docs": "/docs",
            }

        return

    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    resolved_dist = dist.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> FileResponse:
        candidate = (dist / path).resolve()
        if candidate.is_relative_to(resolved_dist) and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(Path(resolved_dist) / "index.html")


app = create_app()
