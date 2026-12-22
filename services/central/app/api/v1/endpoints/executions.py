import uuid

from fastapi import APIRouter

from ....modules.executions import service
from ....modules.executions.schemas import ExecutionOut
from ....schemas.common import ERROR_RESPONSES
from ...deps import DB, CurrentUser, Registry

router = APIRouter(prefix="/executions", tags=["Executions"], responses=ERROR_RESPONSES)


@router.get("/{execution_id}", response_model=ExecutionOut,
            summary="Execution status. Unfinished executions are refreshed from the Path.")
async def get_execution(execution_id: uuid.UUID, db: DB, user: CurrentUser, paths: Registry):
    return await service.get(db, paths, user, execution_id)
