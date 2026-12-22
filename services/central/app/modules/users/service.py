"""User and parent profile management."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.exceptions import Conflict, InvalidRequest
from ...core.security import hash_password, verify_password
from ...database.models import User
from ..auth.service import normalise_email, revoke_all_for_user
from .schemas import UserUpdate


async def update_me(db: AsyncSession, user: User, body: UserUpdate) -> User:
    fields = body.model_fields_set
    if "display_name" in fields:
        user.display_name = (body.display_name or "").strip() or None
    if body.new_password:
        if not verify_password(body.current_password or "", user.password_hash):
            raise InvalidRequest("The current password is not right.")
        user.password_hash = hash_password(body.new_password)
        await revoke_all_for_user(db, user.id)  # log out every other device
    await db.commit()
    await db.refresh(user)
    return user


async def create_user(db: AsyncSession, email: str, password: str, role: str = "parent") -> User:
    """Used by the CLI to create administrators (there is no public admin sign-up)."""
    if len(password) < 8:
        raise InvalidRequest("Password needs at least 8 characters.")
    email = normalise_email(email)
    if await db.scalar(select(User).where(User.email == email)):
        raise Conflict("A user with this email already exists.")
    user = User(email=email, password_hash=hash_password(password), role=role)
    db.add(user)
    await db.commit()
    return user
