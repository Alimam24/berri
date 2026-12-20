"""Child profiles and the parent-child relationship.

Access rule: a user sees a child only through a child_guardians row. Anything else is
reported as "not found", so the API never reveals which child ids exist.
owner: read, update, delete, run activities. guardian: read, run activities.
"""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.exceptions import Forbidden, NotFound
from ...database.models import Child, ChildGuardian, User
from .schemas import ChildCreate, ChildOut, ChildUpdate


def to_out(child: Child, relationship: str) -> ChildOut:
    return ChildOut(id=child.id, display_name=child.display_name, profile=child.profile or {},
                    relationship=relationship, created_at=child.created_at, updated_at=child.updated_at)


async def get_accessible(db: AsyncSession, user: User, child_id: uuid.UUID, *, owner_only: bool = False) -> tuple[Child, str]:
    row = (await db.execute(
        select(Child, ChildGuardian.relationship)
        .join(ChildGuardian, ChildGuardian.child_id == Child.id)
        .where(Child.id == child_id, ChildGuardian.user_id == user.id)
    )).first()
    if row is None:
        raise NotFound("Child not found.")
    child, relationship = row
    if owner_only and relationship != "owner":
        raise Forbidden("Only the parent who added this child can do this.")
    return child, relationship


async def create(db: AsyncSession, user: User, body: ChildCreate) -> ChildOut:
    child = Child(display_name=body.display_name, profile=body.profile)
    db.add(child)
    await db.flush()
    db.add(ChildGuardian(child_id=child.id, user_id=user.id, relationship="owner"))
    await db.commit()
    await db.refresh(child)
    return to_out(child, "owner")


async def list_for_user(db: AsyncSession, user: User) -> list[ChildOut]:
    rows = (await db.execute(
        select(Child, ChildGuardian.relationship)
        .join(ChildGuardian, ChildGuardian.child_id == Child.id)
        .where(ChildGuardian.user_id == user.id)
        .order_by(Child.created_at, Child.id)
    )).all()
    return [to_out(c, r) for c, r in rows]


async def get(db: AsyncSession, user: User, child_id: uuid.UUID) -> ChildOut:
    child, relationship = await get_accessible(db, user, child_id)
    return to_out(child, relationship)


async def update(db: AsyncSession, user: User, child_id: uuid.UUID, body: ChildUpdate) -> ChildOut:
    child, relationship = await get_accessible(db, user, child_id, owner_only=True)
    if body.display_name is not None:
        child.display_name = body.display_name
    if body.profile is not None:
        child.profile = body.profile
    await db.commit()
    await db.refresh(child)
    return to_out(child, relationship)


async def delete(db: AsyncSession, user: User, child_id: uuid.UUID) -> None:
    """Deletes the profile and, by cascade, its sessions, executions, results and progress.
    Path services keep their own data; deletion across services follows the central privacy
    policy, which is still to be defined (Addendum 01, section 4)."""
    child, _ = await get_accessible(db, user, child_id, owner_only=True)
    await db.delete(child)
    await db.commit()
