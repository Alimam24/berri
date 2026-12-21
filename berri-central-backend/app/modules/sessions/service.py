"""Platform-level activity sessions (Addendum 01, section 3).

- A new independent activity gets a new session_id.
- Within the resume window, starting the same Path again resumes the active session (same id).
- After the window, the idle session is marked expired and a new one is created.
- Starting a different challenge in the same Path cancels the old active session.
"""

import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import Settings
from ...core.exceptions import Conflict, NotFound, PathServiceUnavailable
from ...core.security import as_utc, utcnow
from ...database.models import ActivitySession, Event, User
from ...integrations.registry import PathRegistry, require_activity
from ..challenges.service import require_active_for_path
from ..children.service import get_accessible
from .lifecycle import enqueue
from .schemas import SessionCreate, SessionOut, SessionUpdate

Events = list[tuple[uuid.UUID, str]]  # (session_id, lifecycle event) to deliver after the response


def to_out(session: ActivitySession, resumed: bool = False) -> SessionOut:
    out = SessionOut.model_validate(session)
    out.resumed = resumed
    return out


async def get_accessible_session(db: AsyncSession, user: User, session_id: uuid.UUID) -> ActivitySession:
    session = await db.get(ActivitySession, session_id)
    if session is None:
        raise NotFound("Session not found.")
    try:
        await get_accessible(db, user, session.child_id)
    except NotFound:
        raise NotFound("Session not found.")
    return session


def _end(session: ActivitySession, status: str, events: Events) -> None:
    session.status = status
    session.ended_at = utcnow()
    events.append((session.id, f"session.{status}"))


async def start_or_resume(
    db: AsyncSession, settings: Settings, paths: PathRegistry, user: User, body: SessionCreate
) -> tuple[SessionOut, list[Event]]:
    await get_accessible(db, user, body.child_id)
    require_activity(body.path)
    if not paths.get(body.path).configured:
        raise PathServiceUnavailable(
            "This activity is not available right now.", details={"path": body.path, "reason": "not_configured"}
        )
    if body.challenge_id:
        await require_active_for_path(db, body.challenge_id, body.path)

    for attempt in range(2):  # a second try only if a parallel request created the session first
        events: Events = []
        now = utcnow()
        active = await db.scalar(
            select(ActivitySession).where(
                ActivitySession.child_id == body.child_id,
                ActivitySession.path == body.path,
                ActivitySession.status == "active",
            )
        )
        if active is not None:
            idle = now - as_utc(active.last_activity_at)
            same_activity = body.challenge_id is None or body.challenge_id == active.challenge_id
            if idle <= timedelta(minutes=settings.session_resume_window_minutes) and same_activity:
                active.last_activity_at = now
                if body.metadata:
                    active.session_metadata = {**(active.session_metadata or {}), **body.metadata}
                queued = enqueue(db, [(active.id, "session.resumed")])
                await db.commit()
                await db.refresh(active)
                return to_out(active, resumed=True), queued
            _end(
                active,
                "expired" if idle > timedelta(minutes=settings.session_resume_window_minutes) else "cancelled",
                events,
            )
            await db.flush()

        session = ActivitySession(
            child_id=body.child_id,
            path=body.path,
            challenge_id=body.challenge_id,
            status="active",
            session_metadata=body.metadata,
            started_at=now,
            last_activity_at=now,
        )
        db.add(session)
        try:
            await db.flush()
            events.append((session.id, "session.created"))
            queued = enqueue(db, events)
            await db.commit()
        except IntegrityError:
            await db.rollback()
            if attempt == 0:
                continue
            raise Conflict("Another session was started at the same time. Please try again.")
        await db.refresh(session)
        return to_out(session), queued
    raise Conflict("Could not start the session.")  # pragma: no cover


async def update(
    db: AsyncSession, user: User, session_id: uuid.UUID, body: SessionUpdate, settings: Settings
) -> tuple[SessionOut, list[Event]]:
    session = await get_accessible_session(db, user, session_id)
    await check_active(db, session, settings)
    events: Events = []
    if body.metadata:
        session.session_metadata = {**(session.session_metadata or {}), **body.metadata}
    session.last_activity_at = utcnow()
    if body.status:
        _end(session, body.status, events)
    queued = enqueue(db, events)
    await db.commit()
    await db.refresh(session)
    return to_out(session), queued


async def touch(db: AsyncSession, session: ActivitySession) -> None:
    session.last_activity_at = utcnow()


async def list_for_child(
    db: AsyncSession,
    user: User,
    child_id: uuid.UUID,
    *,
    path: str | None,
    status: str | None,
    limit: int,
    offset: int,
) -> tuple[list[SessionOut], int]:
    await get_accessible(db, user, child_id)
    where = [ActivitySession.child_id == child_id]
    if path:
        where.append(ActivitySession.path == path)
    if status:
        where.append(ActivitySession.status == status)
    total = await db.scalar(select(func.count()).select_from(ActivitySession).where(*where))
    rows = await db.scalars(
        select(ActivitySession)
        .where(*where)
        .order_by(ActivitySession.started_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return [to_out(s) for s in rows], total or 0


async def check_active(db, session, settings):
    require_activity(session.path)
    if session.status == "active" and utcnow() - as_utc(session.last_activity_at) > timedelta(
        minutes=settings.session_resume_window_minutes
    ):
        events = []
        _end(session, "expired", events)
        enqueue(db, events)
        await db.commit()
    if session.status != "active":
        raise Conflict("Start a new session first.")
