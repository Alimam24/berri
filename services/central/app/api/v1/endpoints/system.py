from fastapi import APIRouter, Request
from sqlalchemy import text

from ....core.exceptions import ErrorCode, error_response
from ....modules.paths import service as paths_service
from ....modules.paths.service import PathStatus
from ...deps import CurrentUser, Registry

router = APIRouter(tags=["System"])


@router.get("/health", summary="Liveness and database check (public)")
async def health(request: Request):
    try:
        async with request.app.state.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:
        return error_response(503, ErrorCode.INTERNAL_ERROR, "Database unavailable.")
    return {"status": "ok", "database": "ok"}


@router.get("/paths", response_model=list[PathStatus], summary="Which activity Paths are available right now")
async def paths(_: CurrentUser, registry: Registry):
    return await paths_service.statuses(registry)
