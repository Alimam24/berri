"""Session lifecycle notifications to the Path services (Addendum 01, section 3).

Delivered after the response is sent (background task) so a slow or unavailable Path never
delays the app. The outcome is recorded on the session (last_lifecycle_event, lifecycle_delivered).
Retries follow the Path client's limited-retry policy. A durable outbox with redelivery can be
added once the shared specification fixes delivery guarantees.
"""
import logging
import uuid

from ...core.exceptions import AppError
from ...core.security import utcnow
from ...database.models import ActivitySession
from ...schemas.execution import SessionLifecycleEvent

log = logging.getLogger("berri.lifecycle")


async def deliver(app_state, session_id: uuid.UUID, event: str) -> None:
    async with app_state.sessionmaker() as db:
        session = await db.get(ActivitySession, session_id)
        if session is None:
            return
        client = app_state.paths.get(session.path)
        delivered = False
        if client.configured:
            payload = SessionLifecycleEvent(
                event_id=uuid.uuid4(), event=event, session_id=session.id, child_id=session.child_id,
                challenge_id=session.challenge_id, occurred_at=utcnow(), metadata=session.session_metadata or {},
            )
            try:
                await client.send_session_event(payload)
                delivered = True
            except AppError as exc:
                log.warning("session event not delivered",
                            extra={"fields": {"path": session.path, "session_id": str(session.id),
                                              "event": event, "error_code": exc.code}})
        session.last_lifecycle_event = event
        session.lifecycle_delivered = delivered
        await db.commit()
