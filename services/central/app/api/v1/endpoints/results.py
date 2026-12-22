import uuid

from fastapi import APIRouter

from ....modules.results import service
from ....schemas.common import ERROR_RESPONSES
from ....schemas.result import ResultOut
from ...deps import DB, CurrentUser

router = APIRouter(prefix="/results", tags=["Results and progress"], responses=ERROR_RESPONSES)


@router.get("/{result_id}", response_model=ResultOut)
async def get_result(result_id: uuid.UUID, db: DB, user: CurrentUser):
    return await service.get(db, user, result_id)
