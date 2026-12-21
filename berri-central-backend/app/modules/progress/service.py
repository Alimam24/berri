"""Cross-Path progress for one child (the source for the parent dashboard).

The shared dashboard schema is still open (Addendum 01, section 11, item 4); this is the
Central proposal: per Path, activity counts plus the latest level per learning objective.
"""
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import PATH_NAMES
from ...core.security import as_utc
from ...database.models import ActivitySession, ProgressRecord, Result, User
from ...schemas.result import ChildProgress, ObjectiveProgress, PathProgress
from ..children.service import get_accessible
from ..recommendations.service import profile


async def child_progress(db: AsyncSession, user: User, child_id: uuid.UUID,registry) -> ChildProgress:
    await get_accessible(db, user, child_id)

    completed = dict((await db.execute(
        select(Result.path, func.count()).where(Result.child_id == child_id, Result.kind == "activity_summary")
        .group_by(Result.path))).all())
    sessions = {p: (n, last) for p, n, last in (await db.execute(
        select(ActivitySession.path, func.count(), func.max(ActivitySession.last_activity_at))
        .where(ActivitySession.child_id == child_id).group_by(ActivitySession.path))).all()}
    records = (await db.scalars(
        select(ProgressRecord).where(ProgressRecord.child_id == child_id)
        .order_by(ProgressRecord.path, ProgressRecord.objective, ProgressRecord.recorded_at.desc(), ProgressRecord.id.desc())
    )).all()

    objectives: dict[str, dict[str, ObjectiveProgress]] = {p: {} for p in PATH_NAMES}
    for rec in records:
        seen = objectives[rec.path].get(rec.objective)
        if seen is None:
            objectives[rec.path][rec.objective] = ObjectiveProgress(
                objective=rec.objective, level=rec.level, score=rec.score, details=rec.details or {},
                updated_at=as_utc(rec.recorded_at), history_count=1)
        else:
            seen.history_count += 1

    return ChildProgress(child_id=child_id,skill_profile=await profile(db,child_id,registry), paths=[
        PathProgress(path=p, activities_completed=completed.get(p, 0),
                     sessions_started=sessions.get(p, (0, None))[0],
                     last_activity_at=as_utc(sessions.get(p, (0, None))[1]),
                     objectives=list(objectives[p].values()))
        for p in PATH_NAMES
    ])
