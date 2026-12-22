"""Read-only questions to a Path about one child (e.g. a quiz report, drawing progress).

The parent screens need Path-specific state that is not a child activity, so it does not belong
in a session. The Central Backend checks access to the child, forwards the query and passes the
Path's answer back. Nothing is stored.
"""

import uuid
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ...database.models import User
from ...integrations.registry import PathRegistry, require_activity
from ...schemas.common import PathName
from ...schemas.execution import PathQueryRequest
from ..children.service import get_accessible
from ..executions.service import child_profile, validate_json


class QueryIn(BaseModel):
    query: str = Field(..., pattern=r"^[a-z][a-z0-9_]{0,63}$", description="Query name defined by the Path")
    params: dict[str, Any] = Field(default_factory=dict)


class QueryOut(BaseModel):
    path: PathName
    query: str
    result: Any


async def run(
    db: AsyncSession, paths: PathRegistry, user: User, child_id: uuid.UUID, path: str, body: QueryIn
) -> QueryOut:
    child, _ = await get_accessible(db, user, child_id)
    require_activity(path)
    validate_json(body.params)
    request = PathQueryRequest(
        request_id=uuid.uuid4(),
        child_id=child.id,
        child_profile=child_profile(child, path),
        query=body.query,
        params=body.params,
    )
    await db.commit()
    response = await paths.get(path).query(request)
    return QueryOut(path=path, query=body.query, result=response.result)
