"""Which Paths exist and whether each one is reachable. Internal URLs are never exposed."""
import asyncio

from pydantic import BaseModel

from ...integrations.registry import PathRegistry
from ...schemas.common import PathName


class PathStatus(BaseModel):
    path: PathName
    name: str
    status: str  # ok | unavailable | not_configured


async def statuses(paths: PathRegistry) -> list[PathStatus]:
    clients = list(paths.clients.values())
    results = await asyncio.gather(*(c.health() for c in clients))
    return [PathStatus(path=c.path, name=c.display_name, status=s) for c, s in zip(clients, results)]
