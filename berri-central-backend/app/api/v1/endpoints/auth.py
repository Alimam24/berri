from fastapi import APIRouter, status

from ....modules.auth import service
from ....modules.auth.schemas import LoginIn, RefreshIn, RegisterIn, TokenPair
from ....schemas.common import ERROR_RESPONSES
from ...deps import DB, SettingsDep

router = APIRouter(prefix="/auth", tags=["Authentication"], responses=ERROR_RESPONSES)


@router.post("/register", response_model=TokenPair, status_code=status.HTTP_201_CREATED,
             summary="Create a parent account and log in")
async def register(body: RegisterIn, db: DB, settings: SettingsDep):
    return await service.register(db, settings, body)


@router.post("/login", response_model=TokenPair, summary="Log in with email and password")
async def login(body: LoginIn, db: DB, settings: SettingsDep):
    return await service.login(db, settings, body)


@router.post("/refresh", response_model=TokenPair,
             summary="Swap a refresh token for new tokens (the old refresh token stops working)")
async def refresh(body: RefreshIn, db: DB, settings: SettingsDep):
    return await service.refresh(db, settings, body.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="End this login (revokes its refresh tokens)")
async def logout(body: RefreshIn, db: DB):
    await service.logout(db, body.refresh_token)
