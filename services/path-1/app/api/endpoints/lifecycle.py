"""Central session events and child data erasure."""
from uuid import UUID

from fastapi import Response

from app.schemas import SessionLifecycleEvent


def register(router, database, protected, errors):
    @router.post("/v1/session-events", dependencies=protected, status_code=202, responses=errors)
    async def event(body: SessionLifecycleEvent) -> Response:
        """Acknowledge idempotently. Activities survive Central session changes."""
        return Response(status_code=202)

    @router.delete("/v1/children/{child_id}", dependencies=protected, status_code=204, responses=errors)
    def erase(child_id: UUID) -> Response:
        database.erase(child_id)
        return Response(status_code=204)
