from fastapi import APIRouter

from ....modules.users import service
from ....modules.users.schemas import UserOut, UserUpdate
from ....schemas.common import ERROR_RESPONSES
from ...deps import DB, CurrentUser

router = APIRouter(prefix="/users", tags=["Users"], responses=ERROR_RESPONSES)


@router.get("/me", response_model=UserOut, summary="The logged-in user's profile")
async def me(user: CurrentUser):
    return user


@router.patch("/me", response_model=UserOut, summary="Update your profile or password")
async def update_me(body: UserUpdate, db: DB, user: CurrentUser):
    return await service.update_me(db, user, body)
