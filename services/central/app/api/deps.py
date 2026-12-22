"""FastAPI dependencies used by the endpoints."""
import uuid
from typing import Annotated

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import Settings
from ..core.exceptions import Forbidden, Unauthorized
from ..core.security import decode_access_token
from ..database.models import User
from ..database.session import get_db
from ..integrations.registry import PathRegistry

_bearer = HTTPBearer(auto_error=False, description="Access token from /api/v1/auth/login")


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_registry(request: Request) -> PathRegistry:
    return request.app.state.paths


DB = Annotated[AsyncSession, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
Registry = Annotated[PathRegistry, Depends(get_registry)]


async def current_user(
    db: DB,
    settings: SettingsDep,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> User:
    if creds is None:
        raise Unauthorized("Please log in.")
    try:
        claims = decode_access_token(settings, creds.credentials)
        user_id = uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise Unauthorized("Your login has expired. Please log in again.")
    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise Unauthorized("Your login has expired. Please log in again.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise Forbidden("Only administrators can do this.")
    return user


AdminUser = Annotated[User, Depends(require_admin)]
