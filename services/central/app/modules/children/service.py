"""Child profiles and the parent-child relationship.

Access rule: a user sees a child only through a child_guardians row. Anything else is
reported as "not found", so the API never reveals which child ids exist.
owner: read, update, delete, run activities. guardian: read, run activities.
"""

import asyncio
import uuid
from datetime import timedelta

from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.exceptions import AppError, Forbidden, NotFound
from ...core.security import utcnow
from ...database.models import ActivitySession, Child, ChildGuardian, Deletion, User
from .schemas import ChildCreate, ChildOut, ChildUpdate


def to_out(child: Child, relationship: str) -> ChildOut:
    return ChildOut(
        id=child.id,
        display_name=child.display_name,
        profile=child.profile or {},
        age_years=child.age_years,
        relationship=relationship,
        created_at=child.created_at,
        updated_at=child.updated_at,
    )


async def get_accessible(
    db: AsyncSession, user: User, child_id: uuid.UUID, *, owner_only: bool = False
) -> tuple[Child, str]:
    row = (
        await db.execute(
            select(Child, ChildGuardian.relationship)
            .join(ChildGuardian, ChildGuardian.child_id == Child.id)
            .where(
                ~Child.id.in_(select(Deletion.child_id)), Child.id == child_id, ChildGuardian.user_id == user.id
            )
        )
    ).first()
    if row is None:
        raise NotFound("Child not found.")
    child, relationship = row
    if owner_only and relationship != "owner":
        raise Forbidden("Only the parent who added this child can do this.")
    return child, relationship


async def create(db: AsyncSession, user: User, body: ChildCreate) -> ChildOut:
    child = Child(display_name=body.display_name, profile=body.profile, age_years=body.age_years)
    db.add(child)
    await db.flush()
    db.add(ChildGuardian(child_id=child.id, user_id=user.id, relationship="owner"))
    await db.commit()
    await db.refresh(child)
    return to_out(child, "owner")


async def list_for_user(db: AsyncSession, user: User) -> list[ChildOut]:
    rows = (
        await db.execute(
            select(Child, ChildGuardian.relationship)
            .join(ChildGuardian, ChildGuardian.child_id == Child.id)
            .where(~Child.id.in_(select(Deletion.child_id)), ChildGuardian.user_id == user.id)
            .order_by(Child.created_at, Child.id)
        )
    ).all()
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
    if "age_years" in body.model_fields_set:
        child.age_years = body.age_years
    await db.commit()
    await db.refresh(child)
    return to_out(child, relationship)


async def deletion_status(db, user, child_id):
    row = await db.get(Deletion, child_id)
    if not row or row.owner_id != user.id:
        raise NotFound("Deletion not found.")
    return row


async def delete(db, user, child_id, paths):
    row = await db.get(Deletion, child_id)
    if row:
        await deletion_status(db, user, child_id)
    else:
        await get_accessible(db, user, child_id, owner_only=True)
        await db.scalar(select(Child).where(Child.id == child_id).with_for_update())
        if not await db.get(Deletion, child_id):
            used = set(await db.scalars(select(ActivitySession.path).where(ActivitySession.child_id == child_id)))
            used.update(k for k, v in paths.clients.items() if v.configured)
            db.add(Deletion(child_id=child_id, owner_id=user.id, pending=sorted(used), next_attempt=utcnow()))
            await db.commit()
    return await erase(db, paths, child_id)


async def erase(db, paths, child_id):
    row = await db.scalar(
        select(Deletion)
        .where(Deletion.child_id == child_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not row or row.completed_at:
        return True

    async def confirm(path):
        try:
            await paths.get(path).delete_child(child_id)
        except AppError:
            return path

    row.pending = list(filter(None, await asyncio.gather(*(confirm(p) for p in row.pending))))
    row.next_attempt = utcnow() + timedelta(seconds=30)
    if not row.pending:
        await db.execute(sql_delete(Child).where(Child.id == child_id))
        row.completed_at = utcnow()
    await db.commit()
    return not row.pending
