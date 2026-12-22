"""Registration, login, refresh-token rotation and logout."""
import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import Settings
from ...core.exceptions import Conflict, Unauthorized
from ...core.security import (as_utc, create_access_token, hash_password, hash_token, new_refresh_token,
                              utcnow, verify_password)
from ...database.models import RefreshToken, User
from ..users.schemas import UserOut
from .schemas import LoginIn, RegisterIn, TokenPair

BAD_LOGIN = "The email or password is not right."


def normalise_email(email: str) -> str:
    return email.strip().lower()


async def _issue(db: AsyncSession, settings: Settings, user: User, family_id: uuid.UUID | None = None) -> TokenPair:
    access, access_ttl = create_access_token(settings, user_id=user.id, role=user.role)
    refresh = new_refresh_token()
    lifetime = timedelta(days=settings.refresh_token_days)
    db.add(RefreshToken(user_id=user.id, family_id=family_id or uuid.uuid4(), token_hash=hash_token(refresh),
                        expires_at=utcnow() + lifetime))
    await db.commit()
    return TokenPair(access_token=access, expires_in=access_ttl, refresh_token=refresh,
                     refresh_expires_in=int(lifetime.total_seconds()), user=UserOut.model_validate(user))


async def register(db: AsyncSession, settings: Settings, body: RegisterIn) -> TokenPair:
    user = User(email=normalise_email(body.email), password_hash=hash_password(body.password),
                role="parent", display_name=(body.display_name or "").strip() or None)
    db.add(user)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise Conflict("There is already an account with this email. Try logging in.")
    return await _issue(db, settings, user)


async def login(db: AsyncSession, settings: Settings, body: LoginIn) -> TokenPair:
    user = await db.scalar(select(User).where(User.email == normalise_email(body.email)))
    ok = verify_password(body.password, user.password_hash if user else None)
    if not user or not ok or not user.is_active:
        raise Unauthorized(BAD_LOGIN)
    return await _issue(db, settings, user)


async def refresh(db: AsyncSession, settings: Settings, refresh_token: str) -> TokenPair:
    row = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token)))
    if row is None:
        raise Unauthorized("Please log in again.")
    if row.revoked_at is not None:
        # A rotated token was used again: it may have been stolen. End the whole login.
        await _revoke_family(db, row.family_id)
        await db.commit()
        raise Unauthorized("Please log in again.")
    if as_utc(row.expires_at) <= utcnow():
        raise Unauthorized("Please log in again.")
    user = await db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise Unauthorized("Please log in again.")
    # Claim the token atomically: if two requests race with the same token, only one wins.
    claimed = await db.execute(update(RefreshToken)
                               .where(RefreshToken.id == row.id, RefreshToken.revoked_at.is_(None))
                               .values(revoked_at=utcnow()))
    if claimed.rowcount != 1:
        await _revoke_family(db, row.family_id)
        await db.commit()
        raise Unauthorized("Please log in again.")
    return await _issue(db, settings, user, family_id=row.family_id)


async def logout(db: AsyncSession, refresh_token: str) -> None:
    row = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token)))
    if row is not None:
        await _revoke_family(db, row.family_id)
        await db.commit()


async def _revoke_family(db: AsyncSession, family_id: uuid.UUID) -> None:
    await db.execute(update(RefreshToken)
                     .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
                     .values(revoked_at=utcnow()))


async def revoke_all_for_user(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(update(RefreshToken)
                     .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
                     .values(revoked_at=utcnow()))
