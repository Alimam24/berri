from fastapi import APIRouter, status

from ....modules.challenges import service
from ....modules.challenges.schemas import ChallengeCreate, ChallengeOut, ChallengeUpdate
from ....schemas.common import ERROR_RESPONSES, PathName
from ...deps import DB, AdminUser, CurrentUser

router = APIRouter(prefix="/challenges", tags=["Challenges"], responses=ERROR_RESPONSES)


@router.get("", response_model=list[ChallengeOut], summary="Challenge catalog (admins also see inactive ones)")
async def list_challenges(db: DB, user: CurrentUser, path: PathName | None = None, include_inactive: bool = False):
    return await service.list_challenges(db, path=path, include_inactive=include_inactive and user.role == "admin")


@router.get("/{challenge_id}", response_model=ChallengeOut)
async def get_challenge(challenge_id: str, db: DB, user: CurrentUser):
    return await service.get(db, challenge_id, include_inactive=user.role == "admin")


@router.post("", response_model=ChallengeOut, status_code=status.HTTP_201_CREATED, summary="Add a challenge (admin)")
async def create_challenge(body: ChallengeCreate, db: DB, _: AdminUser):
    return await service.create(db, body)


@router.patch("/{challenge_id}", response_model=ChallengeOut,
              summary="Change, activate or deactivate a challenge (admin). Content changes increase the version.")
async def update_challenge(challenge_id: str, body: ChallengeUpdate, db: DB, _: AdminUser):
    return await service.update(db, challenge_id, body)
