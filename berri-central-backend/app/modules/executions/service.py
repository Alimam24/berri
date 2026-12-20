"""Path orchestration: select the Path, validate, forward, track, and record results.

Idempotency (Addendum 01, section 7):
- request_id identifies one logical request. The same request_id + same payload returns the
  existing execution instead of running it twice.
- The same request_id with a different payload or session is a conflict.
- If an earlier attempt never reached the Path (no path execution id yet), a retry with the
  same request_id dispatches again. Paths de-duplicate by request_id, so this is safe.

Synchronous Paths answer "completed" at once; asynchronous Paths answer "accepted"/"processing"
and are refreshed when the execution is read (GET /executions/{id}).
"""
import hashlib
import json
import logging
import uuid

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.exceptions import AppError, Conflict, ErrorCode, NotFound
from ...core.request_context import current_correlation_id
from ...core.security import utcnow
from ...database.models import Child, Execution, Result, User
from ...database.models.executions import TERMINAL
from ...integrations.registry import PathRegistry
from ...schemas.execution import PathExecutionRequest, PathExecutionResponse, PathResultPayload
from ..challenges.service import require_active_for_path
from ..children.service import get_accessible
from ..results.service import record_completed_execution
from ..sessions.service import get_accessible_session
from .schemas import ExecutionCreate, ExecutionOut

log = logging.getLogger("berri.executions")


def _digest(challenge_id: str | None, body: ExecutionCreate) -> str:
    canonical = json.dumps({"challenge_id": challenge_id, "input": body.input, "metadata": body.metadata},
                           sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _correlation_uuid() -> uuid.UUID:
    try:
        return uuid.UUID(current_correlation_id())
    except ValueError:
        return uuid.uuid4()


async def to_out(db: AsyncSession, execution: Execution, *, stale: bool = False, output=None) -> ExecutionOut:
    out = ExecutionOut.model_validate(execution)
    if execution.status == "completed":
        result = await db.scalar(select(Result).where(Result.execution_id == execution.id))
        if result is not None:
            out.result_id, out.result = result.id, result.summary
    out.output = output
    out.stale = stale
    return out


def child_profile(child: Child) -> dict:
    """The profile fields sent to a Path (Handoff 4B: 'relevant profile information required by the Paths')."""
    return {"display_name": child.display_name, "profile": child.profile or {}}


def _output_of(response: PathExecutionResponse):
    if response.status == "completed" and isinstance(response.result, dict):
        return response.result.get("output")
    return None


async def _with_output(db: AsyncSession, paths: PathRegistry, execution: Execution) -> ExecutionOut:
    """A finished execution read again (idempotent replay or later GET): the output is not stored
    centrally, so ask the Path for it. Best effort: if the Path cannot answer, return without it."""
    if execution.status != "completed" or not execution.path_execution_id:
        return await to_out(db, execution)
    try:
        response = await paths.get(execution.path).get_execution(execution.path_execution_id, execution.request_id)
    except AppError:
        return await to_out(db, execution, stale=True)
    return await to_out(db, execution, output=_output_of(response))


async def _apply(db: AsyncSession, execution: Execution, response: PathExecutionResponse) -> None:
    execution.path_execution_id = response.execution_id
    if response.status == "completed":
        try:
            payload = PathResultPayload.model_validate(response.result or {})
        except ValidationError as exc:
            execution.status = "failed"
            execution.error = {"code": ErrorCode.PATH_INVALID_RESPONSE,
                               "message": "The path sent a result we could not read.",
                               "details": [e.get("msg") for e in exc.errors()][:5]}
            execution.completed_at = utcnow()
            return
        await record_completed_execution(db, execution, payload)
        execution.status, execution.error, execution.completed_at = "completed", None, utcnow()
    elif response.status == "failed":
        err = response.error
        execution.status = "failed"
        execution.error = {"code": ErrorCode.PROCESSING_FAILED,
                           "message": err.message if err else "The path could not complete this activity.",
                           "details": {"path_error_code": err.code} if err else None}
        execution.completed_at = utcnow()
    else:
        execution.status = response.status


async def create(db: AsyncSession, paths: PathRegistry, user: User, session_id: uuid.UUID,
                 body: ExecutionCreate) -> tuple[ExecutionOut, bool]:
    """Returns (execution, created). created=False means an idempotent replay."""
    session = await get_accessible_session(db, user, session_id)
    if session.status != "active":
        raise Conflict(f"This session is {session.status}. Start a new session first.")
    challenge_id = body.challenge_id or session.challenge_id
    if challenge_id:
        await require_active_for_path(db, challenge_id, session.path)
    request_id = body.request_id or uuid.uuid4()
    digest = _digest(challenge_id, body)
    # plain values: a rollback below expires ORM objects, and async sessions cannot lazy-reload them
    s_id, s_child, s_path = session.id, session.child_id, session.path

    execution = await db.scalar(select(Execution).where(Execution.request_id == request_id))
    created = execution is None
    if execution is None:
        execution = Execution(request_id=request_id, correlation_id=_correlation_uuid(), session_id=s_id,
                              child_id=s_child, path=s_path, challenge_id=challenge_id,
                              status="accepted", input_digest=digest)
        db.add(execution)
        try:
            await db.commit()
        except IntegrityError:  # the same request_id arrived twice at the same moment
            await db.rollback()
            execution = await db.scalar(select(Execution).where(Execution.request_id == request_id))
            created = False
            if execution is None:  # pragma: no cover
                raise
    if not created:
        if execution.session_id != s_id or execution.input_digest != digest:
            raise Conflict("This request_id was already used for a different request.",
                           details={"request_id": str(request_id)})
        if execution.path_execution_id is not None or execution.status not in ("accepted", "failed"):
            return await _with_output(db, paths, execution), False
        # never reached the Path: dispatch again below

    client = paths.get(s_path)
    execution.dispatch_attempts += 1
    session = await get_accessible_session(db, user, s_id)
    session.last_activity_at = utcnow()
    child = await db.get(Child, s_child)
    request = PathExecutionRequest(request_id=request_id, child_id=s_child, session_id=s_id,
                                   challenge_id=challenge_id, child_profile=child_profile(child),
                                   input=body.input, metadata=body.metadata)
    try:
        response = await client.execute(request)
    except AppError as exc:
        execution.status = "failed"
        execution.error = {"code": exc.code, "message": exc.message, "details": None}
        await db.commit()
        exc.details = {**(exc.details or {}), "execution_id": str(execution.id), "request_id": str(request_id),
                       "retryable": exc.code in (ErrorCode.PATH_SERVICE_UNAVAILABLE, ErrorCode.PATH_SERVICE_TIMEOUT)}
        raise
    await _apply(db, execution, response)
    execution.error = execution.error if execution.status == "failed" else None
    await db.commit()
    await db.refresh(execution)
    log.info("execution dispatched", extra={"fields": {
        "execution_id": str(execution.id), "path": execution.path, "status": execution.status}})
    return await to_out(db, execution, output=_output_of(response) if execution.status == "completed" else None), created


async def get(db: AsyncSession, paths: PathRegistry, user: User, execution_id: uuid.UUID) -> ExecutionOut:
    execution = await db.get(Execution, execution_id)
    if execution is None:
        raise NotFound("Execution not found.")
    try:
        await get_accessible(db, user, execution.child_id)
    except NotFound:
        raise NotFound("Execution not found.")

    if execution.status in TERMINAL or not execution.path_execution_id:
        return await _with_output(db, paths, execution)
    try:
        response = await paths.get(execution.path).get_execution(execution.path_execution_id, execution.request_id)
    except AppError as exc:
        log.warning("execution refresh failed", extra={"fields": {
            "execution_id": str(execution.id), "path": execution.path, "error_code": exc.code}})
        return await to_out(db, execution, stale=True)
    await _apply(db, execution, response)
    try:
        await db.commit()
    except IntegrityError:  # another request recorded the same result first
        await db.rollback()
    await db.refresh(execution)
    return await to_out(db, execution, output=_output_of(response) if execution.status == "completed" else None)
