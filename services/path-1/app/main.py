"""Run with python -m uvicorn app.main:create_app --factory --port 8001."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.dependencies import trace
from app.api.router import create_router
from app.core.config import SERVICE_ROOT, runtime_settings
from app.core.errors import register_error_handlers
from app.database.sqlite import Database
from app.integrations.providers import Providers
from app.modules.audio.service import Audio
from app.modules.executions.service import ExecutionService
from app.modules.queries.service import QueryService
from app.worker import Worker


def create_app(*, providers=None, audio=None) -> FastAPI:
    config = runtime_settings()
    database = Database(SERVICE_ROOT / (config.get("PATH1_DATABASE") or "local/path1.sqlite3"))
    worker = Worker(database, providers or Providers(config))
    audio = audio or Audio()

    @asynccontextmanager
    async def lifespan(app):
        worker.lock.acquire()
        worker.thread.start()
        try:
            yield
        finally:
            worker.stop.set()
            await asyncio.to_thread(worker.thread.join)
            worker.lock.release()

    api = FastAPI(title="Berri Path 1 — Social Skills", version="1.0.0", lifespan=lifespan,
                  description="Central v1.0.0. Single-worker pilot. Six actions, six queries and audio.")

    api.middleware("http")(trace)
    register_error_handlers(api)
    api.include_router(create_router(
        token=config["BERRI_SERVICE_TOKEN"],
        version=api.version,
        jev_configured=bool(config.get("JEV_API_KEY")),
        database=database,
        execution_service=ExecutionService(database),
        query_service=QueryService(database),
        audio_service=audio,
    ))
    return api
