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
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.exceptions import (
    AppError,
    Conflict,
    ErrorCode,
    InvalidRequest,
    NotFound,
    PathInvalidResponse,
)
from ...core.request_context import current_correlation_id
from ...core.security import utcnow
from ...database.models import (
    ActivitySession,
    Challenge,
    Child,
    Execution,
    Result,
    User,
)
from ...database.models.executions import TERMINAL
from ...integrations.registry import PathRegistry
from ...schemas.execution import (
    PathExecutionRequest,
    PathExecutionResponse,
    PathResultPayload,
)
from ..challenges.service import require_active_for_path
from ..children.service import get_accessible
from ..results.service import record_completed_execution
from ..sessions.service import check_active, get_accessible_session
from .schemas import ExecutionCreate, ExecutionOut

log = logging.getLogger("berri.executions")


def validate_json(*values):
    try:
        json.dumps(values, allow_nan=False)
    except ValueError:
        raise InvalidRequest("Use finite JSON numbers.") from None


def _digest(challenge_id: str | None, body: ExecutionCreate) -> str:
    validate_json(body.input, body.metadata)
    canonical = json.dumps(
        {"challenge_id": challenge_id, "input": body.input, "metadata": body.metadata},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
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


def child_profile(child: Child, path: str) -> dict:
    """The profile fields sent to a Path (Handoff 4B: 'relevant profile information required by the Paths')."""
    return {"display_name": child.display_name} if path == "path_1" else {}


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
        response = await paths.get(execution.path).get_execution(
            execution.path_execution_id, execution.request_id, execution.correlation_id
        )
    except PathInvalidResponse:
        raise
    except AppError:
        return await to_out(db, execution, stale=True)
    if response.status != "completed":
        raise PathInvalidResponse("Terminal execution changed.")
    validate_payload(execution, response)
    return await to_out(db, execution, output=_output_of(response))


async def _apply(db: AsyncSession, execution: Execution, response: PathExecutionResponse) -> None:
    await lock_execution(db, execution)
    if execution.path_execution_id and execution.path_execution_id != response.execution_id:
        raise PathInvalidResponse("Execution identifier changed.")
    if execution.status in TERMINAL and execution.path_execution_id:
        if response.status == "completed" and execution.status == "completed":
            validate_payload(execution, response)
        return
    if execution.status == "processing" and response.status == "accepted":
        return
    execution.path_execution_id = response.execution_id
    execution.error = None
    if response.status in TERMINAL:
        await db.execute(
            update(ActivitySession)
            .where(ActivitySession.id == execution.session_id, ActivitySession.status == "active")
            .values(last_activity_at=utcnow())
        )
    if response.status == "completed":
        try:
            payload = validate_payload(execution, response)
        except PathInvalidResponse:
            execution.status = "failed"
            execution.error = {
                "code": ErrorCode.PATH_INVALID_RESPONSE,
                "message": "The path sent a result we could not read.",
                "details": None,
            }
            execution.completed_at = utcnow()
            return
        await record_completed_execution(db, execution, payload)
        execution.status, execution.error, execution.completed_at = "completed", None, utcnow()
    elif response.status == "failed":
        err = response.error
        execution.status = "failed"
        execution.error = {
            "code": ErrorCode.PROCESSING_FAILED,
            "message": err.message if err else "The path could not complete this activity.",
            "details": {"path_error_code": err.code} if err else None,
        }
        execution.completed_at = utcnow()
    else:
        execution.status = response.status


async def create(
    db: AsyncSession, paths: PathRegistry, user: User, session_id: uuid.UUID, body: ExecutionCreate
) -> tuple[ExecutionOut, bool]:
    """Returns (execution, created). created=False means an idempotent replay."""
    session = await get_accessible_session(db, user, session_id)
    challenge_id = body.challenge_id or session.challenge_id
    request_id = body.request_id or uuid.uuid4()
    digest = _digest(challenge_id, body)
    # plain values: a rollback below expires ORM objects, and async sessions cannot lazy-reload them
    s_id, s_child, s_path = session.id, session.child_id, session.path

    execution = await db.scalar(select(Execution).where(Execution.request_id == request_id))
    created = execution is None
    if execution is None or (
        execution.session_id == s_id and execution.input_digest == digest and not execution.path_execution_id
    ):
        await check_active(db, session, paths.settings)
        if session.challenge_id and challenge_id != session.challenge_id:
            raise InvalidRequest("Start a session for this challenge.")
        challenge = await require_active_for_path(db, challenge_id, s_path) if challenge_id else None
        if s_path == "path_2" and body.input.get("action") in ("submit_drawing", "complete_challenge"):
            local = body.input.get("challenge_id")
            available = await db.scalars(
                select(Challenge).where(Challenge.path == s_path, Challenge.is_active.is_(True))
            )
            matching = [c for c in available if local and c.path_metadata.get("challenge_id") == local]
            if len(matching) != 1 or challenge and matching[0].id != challenge.id:
                raise InvalidRequest("Unknown or mismatched drawing challenge.")
        if (
            challenge
            and s_path == "path_1"
            and "skill_id" in body.input
            and challenge.path_metadata.get("skill_id") != body.input["skill_id"]
        ):
            raise InvalidRequest("Skill does not match challenge.")
    if execution is None:
        execution = Execution(
            action=body.input.get("action")
            if body.input.get("action")
            in (
                "submit_drawing",
                "complete_challenge",
                "start_assessment",
                "save_answer",
                "submit_assessment",
                "new_story",
                "story_progress",
                "story_answer",
            )
            else None,
            request_id=request_id,
            correlation_id=_correlation_uuid(),
            session_id=s_id,
            child_id=s_child,
            path=s_path,
            challenge_id=challenge_id,
            status="accepted",
            input_digest=digest,
        )
        db.add(execution)
        try:
            await db.commit()
        except IntegrityError:  # the same request_id arrived twice at the same moment
            await db.rollback()
            await db.refresh(user)
            execution = await db.scalar(select(Execution).where(Execution.request_id == request_id))
            created = False
            if execution is None:  # pragma: no cover
                raise
    if not created:
        if execution.session_id != s_id or execution.input_digest != digest:
            raise Conflict(
                "This request_id was already used for a different request.",
                details={"request_id": str(request_id)},
            )
        if execution.path_execution_id is not None or execution.status not in ("accepted", "failed"):
            return await _with_output(db, paths, execution), False
        # never reached the Path: dispatch again below

    client = paths.get(s_path)

    session = await get_accessible_session(db, user, s_id)
    session.last_activity_at = utcnow()
    child = await db.get(Child, s_child)
    request = PathExecutionRequest(
        request_id=request_id,
        child_id=s_child,
        session_id=s_id,
        challenge_id=challenge_id,
        child_profile=child_profile(child, s_path),
        input=body.input,
        metadata=body.metadata,
    )
    try:
        await db.commit()
        response = await client.execute(request, execution.correlation_id)
    except AppError as exc:
        await lock_execution(db, execution)
        if execution.path_execution_id:
            return await to_out(db, execution), False
        execution.dispatch_attempts += 1
        execution.status = "failed"
        execution.error = {"code": exc.code, "message": exc.message, "details": None}
        await db.commit()
        exc.details = {
            **(exc.details or {}),
            "execution_id": str(execution.id),
            "request_id": str(request_id),
            "retryable": exc.code in (ErrorCode.PATH_SERVICE_UNAVAILABLE, ErrorCode.PATH_SERVICE_TIMEOUT),
        }
        raise
    await _apply(db, execution, response)
    execution.dispatch_attempts += 1
    await db.commit()
    await db.refresh(execution)
    log.info(
        "execution dispatched",
        extra={"fields": {"execution_id": str(execution.id), "path": execution.path, "status": execution.status}},
    )
    return await to_out(
        db, execution, output=_output_of(response) if execution.status == "completed" else None
    ), created


async def get(db: AsyncSession, paths: PathRegistry, user: User, execution_id: uuid.UUID) -> ExecutionOut:
    execution = await db.get(Execution, execution_id)
    if execution is None:
        raise NotFound("Execution not found.")
    try:
        await get_accessible(db, user, execution.child_id)
    except NotFound:
        raise NotFound("Execution not found.")

    return await refresh(db, paths, execution)


async def refresh(db, paths, execution):
    if execution.status in TERMINAL or not execution.path_execution_id:
        return await _with_output(db, paths, execution)
    try:
        response = await paths.get(execution.path).get_execution(
            execution.path_execution_id, execution.request_id, execution.correlation_id
        )
    except PathInvalidResponse:
        raise
    except AppError as exc:
        log.warning(
            "execution refresh failed",
            extra={"fields": {"execution_id": str(execution.id), "path": execution.path, "error_code": exc.code}},
        )
        return await to_out(db, execution, stale=True)
    await _apply(db, execution, response)
    try:
        await db.commit()
    except IntegrityError:  # another request recorded the same result first
        await db.rollback()
    await db.refresh(execution)
    return await to_out(db, execution, output=_output_of(response) if execution.status == "completed" else None)


async def lock_execution(db, execution):
    # A write lock also serializes competing finalizers on SQLite.
    locked = await db.execute(
        update(Execution).where(Execution.id == execution.id).values(updated_at=Execution.updated_at)
    )
    if not locked.rowcount:
        raise NotFound("Execution not found.")
    await db.refresh(execution)


def validate_payload(execution, response):
    from ...schemas.execution import (
        AssessmentView,
        ChallengeCompletion,
        DrawingSubmission,
        Saved,
        StoryView,
    )

    try:
        payload = PathResultPayload.model_validate(response.result)
        model = {
            "start_assessment": AssessmentView,
            "save_answer": Saved,
            "submit_assessment": Saved,
            "new_story": StoryView,
            "story_progress": StoryView,
            "story_answer": StoryView,
            "submit_drawing": DrawingSubmission,
            "complete_challenge": ChallengeCompletion,
        }.get(execution.action)
        milestones = {
            "submit_assessment": "assessment_summary",
            "story_answer": "activity_summary",
            "complete_challenge": "activity_summary",
        }
        if execution.action in milestones:
            if payload.kind != milestones[execution.action] or payload.summary is None:
                raise PathInvalidResponse("Missing milestone.")
        elif model and (
            payload.summary is not None or (payload.progress and execution.action != "submit_drawing")
        ):
            raise PathInvalidResponse("Unexpected milestone.")
        if model:
            out = model.model_validate(payload.output)
            if isinstance(out, (AssessmentView, StoryView)) and out.child_id != execution.child_id:
                raise PathInvalidResponse("Mismatched child.")
        if execution.path == "path_1" and execution.action in ("submit_assessment", "story_answer"):
            skill = payload.summary.get("skill_id")
            if skill not in ("SK1", "SK2"):
                raise PathInvalidResponse("Invalid scored skill.")
            objectives = {f"skill.{skill.lower()}_c{i}" for i in (1, 2, 3)}
            observed = {p.objective for p in payload.progress if p.score is not None}
            if execution.action == "submit_assessment":
                valid = len(payload.progress) == 3 and observed == objectives
            else:
                valid = (len(payload.progress) == 1 and len(observed) == 1 and observed <= objectives
                         and out.skill.id == skill and out.status == "answered"
                         and out.evaluation_status == "scored")
            if not valid:
                raise PathInvalidResponse("Invalid Path 1 component measurements.")
        return payload
    except ValidationError:
        raise PathInvalidResponse("Invalid activity result.") from None
