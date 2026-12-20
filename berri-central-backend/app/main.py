"""Berri Central Backend: the platform API and the orchestration layer for the three Path services.

Run locally:  uvicorn app.main:app --reload
"""
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.v1.router import api_router
from .core.config import Settings, get_settings
from .core.exceptions import install_exception_handlers
from .core.logging import configure_logging
from .core.middleware import RequestContextMiddleware
from .database.session import make_engine, make_sessionmaker
from .integrations.registry import PathRegistry

DEFAULT_SECRET = "change-me-in-every-environment"


def create_app(settings: Settings | None = None,
               path_transports: dict[str, httpx.AsyncBaseTransport] | None = None) -> FastAPI:
    """path_transports lets tests route Path calls to in-process mock services."""
    settings = settings or get_settings()
    if settings.environment == "production" and (len(settings.jwt_secret.get_secret_value())<32 or settings.jwt_secret.get_secret_value().startswith("change-me")):
        raise RuntimeError("Set JWT_SECRET before running in production.")
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings
        app.state.engine = make_engine(settings.database_url, settings.database_echo)
        app.state.sessionmaker = make_sessionmaker(app.state.engine)
        app.state.paths = PathRegistry(settings, transports=path_transports)
        try:
            yield
        finally:
            await app.state.paths.aclose()
            await app.state.engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="Platform API for the Berri mobile app. Owns accounts, children, the challenge catalog, "
                    "sessions, Path orchestration, results and progress. Every error uses the shared error format.",
        lifespan=lifespan,
        openapi_url=None if settings.environment=="production" else "/openapi.json",
    )
    install_exception_handlers(app)
    if settings.cors_allow_origins:
        app.add_middleware(CORSMiddleware, allow_origins=settings.cors_allow_origins,
                           allow_methods=["*"], allow_headers=["*"], expose_headers=["X-Request-ID", "X-Correlation-ID"])
    app.add_middleware(RequestContextMiddleware, max_body_bytes=settings.max_request_body_bytes)
    app.include_router(api_router)

    @app.get("/health", include_in_schema=False)
    async def liveness():
        return {"status": "ok"}

    return app


app = create_app()
