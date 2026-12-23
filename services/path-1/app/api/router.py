"""Assemble the public API with dependencies supplied by the app factory."""
from fastapi import APIRouter, Depends

from app.schemas import ErrorResponse

from .dependencies import service_token
from .endpoints import audio, executions, health, lifecycle, queries


def create_router(*, token, version, jev_configured, database, execution_service, query_service, audio_service):
    router = APIRouter()
    protected = [Depends(service_token(token))]
    errors = {status: {"model": ErrorResponse} for status in (401, 422, 503)}

    health.register(router, version, jev_configured)
    executions.register(router, execution_service, protected, errors)
    queries.register(router, query_service, protected, errors)
    lifecycle.register(router, database, protected, errors)
    audio.register(router, database, audio_service, protected, errors)
    return router
