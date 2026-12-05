import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.api.router import api_router
from app.core.config import settings
from app.core.errors import error_payload
from app.core.headers import apply_security_headers
from app.core.health import readiness_report
from app.core.logging import REQUEST_ID, configure_logging
from app.core.observability import init_sentry
from app.core.ratelimit import check_rate_limit
from app.db.init_db import init_db
from app.db.session import engine, get_db

logger = logging.getLogger("app.request")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    if settings.auto_create_tables and not settings.is_production:
        await init_db()
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    configure_logging(level=settings.log_level, json_output=settings.log_json)
    init_sentry()

    app = FastAPI(
        title=f"{settings.club_name} API",
        description="Gym & martial arts club management API (MVP).",
        version=__version__,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix=settings.api_v1_prefix)

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(exc.status_code, exc.detail),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = jsonable_encoder(exc.errors())
        return JSONResponse(
            status_code=422,
            content=error_payload(422, "Request validation failed", details),
        )

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(_request: Request, exc: IntegrityError) -> JSONResponse:
        # A concurrent request won the unique/check race after our pre-check.
        logger.warning("integrity error: %s", exc.orig)
        return JSONResponse(
            status_code=409,
            content=error_payload(409, "Resource conflicts with an existing record"),
        )

    media_dir = Path(settings.storage_local_dir)
    media_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/media", StaticFiles(directory=media_dir), name="media")

    @app.middleware("http")
    async def rate_limit_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        limited = check_rate_limit(request)
        if limited is not None:
            return limited
        return await call_next(request)

    @app.middleware("http")
    async def security_headers_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        apply_security_headers(response)
        return response

    @app.middleware("http")
    async def request_context_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        token = REQUEST_ID.set(request_id)
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            extra = {
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": status_code,
                "duration_ms": duration_ms,
                "client_ip": request.client.host if request.client else None,
            }
            if status_code >= 500:
                logger.error("request failed", extra=extra)
            elif duration_ms >= settings.slow_request_ms:
                logger.warning("slow request", extra=extra)
            else:
                logger.info("request", extra=extra)
            REQUEST_ID.reset(token)

        response.headers["X-Request-ID"] = request_id
        return response

    @app.get("/", tags=["system"], summary="Service metadata")
    async def root() -> dict[str, Any]:
        return {
            "name": "dojo",
            "version": __version__,
            "club": settings.club_name,
            "docs": "/docs",
        }

    @app.get("/health", tags=["system"], summary="Liveness and database check")
    async def health(
        db: Annotated[AsyncSession, Depends(get_db)],
    ) -> dict[str, str]:
        await db.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.get(
        "/health/ready",
        tags=["system"],
        summary="Readiness: database connectivity and Alembic revision",
    )
    async def ready(db: Annotated[AsyncSession, Depends(get_db)]) -> JSONResponse:
        report = await readiness_report(db)
        return JSONResponse(
            status_code=200 if report["status"] == "ready" else 503,
            content=report,
        )

    return app


app = create_app()
