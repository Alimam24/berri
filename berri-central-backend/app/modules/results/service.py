"""Unified results: activity summaries from every Path (Level 1 reporting only)."""
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.exceptions import NotFound
from ...core.security import utcnow
from ...database.models import Execution, ProgressRecord, Result, User
from ...schemas.execution import PathResultPayload
from ...schemas.result import ResultOut, ResultPage
from ..children.service import get_accessible


async def record_completed_execution(db: AsyncSession, execution: Execution, payload: PathResultPayload) -> Result | None:
    """Store the summary and progress of a completed execution exactly once.
    Steps without a summary (not a reportable milestone) store only their progress items, if any."""
    existing = await db.scalar(select(Result).where(Result.execution_id == execution.id))
    if existing is not None:
        return existing
    now = utcnow()
    result = None
    if payload.summary is not None:
        summary = dict(payload.summary)
        extra = payload.model_extra or {}
        if extra:
            summary["extra"] = extra
        result = Result(child_id=execution.child_id, session_id=execution.session_id, execution_id=execution.id,
                        challenge_id=execution.challenge_id, path=execution.path, kind=payload.kind,
                        summary=summary, recorded_at=now)
        db.add(result)
        await db.flush()
    for item in payload.progress:
        db.add(ProgressRecord(child_id=execution.child_id, path=execution.path, objective=item.objective,
                              level=item.level, score=item.score, details=item.details,
                              result_id=result.id if result else None, recorded_at=now))
    return result


async def list_for_child(db: AsyncSession, user: User, child_id: uuid.UUID, *, path: str | None,
                         limit: int, offset: int) -> ResultPage:
    await get_accessible(db, user, child_id)
    where = [Result.child_id == child_id]
    if path:
        where.append(Result.path == path)
    total = await db.scalar(select(func.count()).select_from(Result).where(*where))
    rows = await db.scalars(select(Result).where(*where).order_by(Result.recorded_at.desc(), Result.id)
                            .limit(limit).offset(offset))
    return ResultPage(total=total or 0, limit=limit, offset=offset, items=[ResultOut.model_validate(r) for r in rows])


async def get(db: AsyncSession, user: User, result_id: uuid.UUID) -> ResultOut:
    result = await db.get(Result, result_id)
    if result is None:
        raise NotFound("Result not found.")
    try:
        await get_accessible(db, user, result.child_id)
    except NotFound:
        raise NotFound("Result not found.")
    return ResultOut.model_validate(result)
