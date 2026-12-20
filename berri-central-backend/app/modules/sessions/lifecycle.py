"""Transactional outbox. Success removes the row and records delivery on the session."""

from datetime import timedelta

from sqlalchemy import select

from ...core.exceptions import AppError
from ...core.security import utcnow
from ...database.models import ActivitySession, Deletion, Event
from ...schemas.execution import SessionLifecycleEvent


def enqueue(db, events):
    now = utcnow()
    rows = [Event(session_id=sid, event=name, occurred_at=now, next_attempt=now) for sid, name in events]
    db.add_all(rows)
    return rows


async def deliver(state, event_id):
    async with state.sessionmaker() as db:
        row = await db.scalar(select(Event).where(Event.id == event_id).with_for_update())
        if not row:
            return
        session = await db.get(ActivitySession, row.session_id)
        if not session or await db.get(Deletion, session.child_id):
            return
        payload = SessionLifecycleEvent(
            event_id=row.id,
            event=row.event,
            session_id=session.id,
            child_id=session.child_id,
            challenge_id=session.challenge_id,
            occurred_at=row.occurred_at,
        )
        session.last_lifecycle_event = row.event
        try:
            await state.paths.get(session.path).send_session_event(payload)
        except AppError:
            session.lifecycle_delivered = False
            row.attempts += 1
            row.next_attempt = utcnow() + timedelta(seconds=2 ** min(10, row.attempts))
        else:
            session.lifecycle_delivered = True
            await db.delete(row)
        await db.commit()
