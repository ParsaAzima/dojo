from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.api.router import api_router
from app.core.config import settings
from app.core.headers import apply_security_headers
from app.core.ratelimit import check_rate_limit
from app.db.init_db import init_db
from app.db.session import get_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.auto_create_tables and not settings.is_production:
        await init_db()
    yield


def create_app() -> FastAPI:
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

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        limited = check_rate_limit(request)
        if limited is not None:
            return limited
        return await call_next(request)

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        apply_security_headers(response)
        return response

    @app.get("/", tags=["system"], summary="Service metadata")
    async def root() -> dict:
        return {
            "name": "dojo",
            "version": __version__,
            "club": settings.club_name,
            "docs": "/docs",
        }

    @app.get("/health", tags=["system"], summary="Liveness and database check")
    async def health(db: Annotated[AsyncSession, Depends(get_db)]) -> dict:
        await db.execute(text("SELECT 1"))
        return {"status": "ok"}

    return app


app = create_app()
