"""Run one periodic worker per deployment. Durable queues survive restarts."""

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import delete, or_, select

from .core.security import utcnow
from .database.models import Deletion, Event, Execution
from .modules.children.service import erase
from .modules.executions.service import refresh
from .modules.sessions.lifecycle import deliver

log = logging.getLogger("berri.worker")


async def reconcile(state, key):
    async with state.sessionmaker() as db:
        job = await db.get(Execution, key)
        if not job or job.status not in ("accepted", "processing") or await db.get(Deletion, job.child_id):
            return
        job.polls += 1
        job.next_poll = utcnow() + timedelta(seconds=min(300, 2 ** min(9, job.polls)))
        await db.commit()
        await refresh(db, state.paths, job)


async def retry_delete(state, key):
    async with state.sessionmaker() as db:
        await erase(db, state.paths, key)


async def tick(state):
    now = utcnow()
    slots = asyncio.Semaphore(state.settings.worker_concurrency)

    async def run(fn, key):
        async with slots:
            try:
                await fn(state, key)
            except Exception:
                log.error("Background operation failed", extra={"fields": {"operation": fn.__name__}})

    work = []
    async with state.sessionmaker() as db:
        await db.execute(
            delete(Deletion).where(
                Deletion.completed_at < now - timedelta(days=state.settings.deletion_retention_days)
            )
        )
        for fn, query in (
            (
                retry_delete,
                select(Deletion.child_id)
                .where(Deletion.completed_at.is_(None), Deletion.next_attempt <= now)
                .order_by(Deletion.next_attempt),
            ),
            (
                reconcile,
                select(Execution.id)
                .where(
                    Execution.status.in_(("accepted", "processing")),
                    Execution.path_execution_id.is_not(None),
                    ~Execution.child_id.in_(select(Deletion.child_id)),
                    or_(Execution.next_poll.is_(None), Execution.next_poll <= now),
                )
                .order_by(Execution.next_poll.asc().nulls_first()),
            ),
            (deliver, select(Event.id).where(Event.next_attempt <= now).order_by(Event.next_attempt)),
        ):
            work.extend((fn, key) for key in await db.scalars(query.limit(50)))
        await db.commit()
    await asyncio.gather(*(run(fn, key) for fn, key in work))


async def main():
    from .main import app

    async with app.router.lifespan_context(app):
        while True:
            await tick(app.state)
            await asyncio.sleep(app.state.settings.worker_interval)


if __name__ == "__main__":
    asyncio.run(main())
