"""The shared execution contract between the Central Backend and every Path (Handoff section 8).

These models are the Central Backend's side of the contract. The same shapes are written out
in contracts/path-service.openapi.yaml for the Path teams. Path-specific fields live inside
`input`, `metadata` and `result`, which are free-form objects.
"""
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ExecutionStatus = Literal["accepted", "processing", "completed", "failed"]

SessionEvent = Literal["session.created", "session.resumed", "session.completed", "session.cancelled", "session.expired"]


class PathError(BaseModel):
    model_config = ConfigDict(extra="allow")

    code: str
    message: str
    details: Any = None


class PathExecutionRequest(BaseModel):
    """Central Backend -> Path: POST {PATH_BASE_URL}/v1/executions"""

    request_id: uuid.UUID
    child_id: uuid.UUID
    session_id: uuid.UUID
    challenge_id: str | None = None
    child_profile: dict[str, Any] = Field(default_factory=dict,
                                          description="Profile fields the Path needs: display_name and profile")
    input: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)


class PathQueryRequest(BaseModel):
    """Central Backend -> Path: POST {PATH_BASE_URL}/v1/queries

    Read-only questions about a child's state in the Path (e.g. a quiz report, challenge progress).
    No session needed, nothing is stored centrally, and the Path must not change state.
    """

    request_id: uuid.UUID
    child_id: uuid.UUID
    child_profile: dict[str, Any] = Field(default_factory=dict)
    query: str = Field(..., pattern=r"^[a-z][a-z0-9_]{0,63}$")
    params: dict[str, Any] = Field(default_factory=dict)


class PathQueryResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    request_id: uuid.UUID
    result: Any = None


class PathExecutionResponse(BaseModel):
    """Path -> Central Backend. Returned by POST /v1/executions and GET /v1/executions/{id}.

    Synchronous Paths answer with status "completed" (or "failed") and the result straight away.
    Asynchronous Paths answer "accepted" or "processing" and are polled later.
    """

    model_config = ConfigDict(extra="allow")

    request_id: uuid.UUID
    execution_id: str = Field(..., min_length=1, max_length=128)
    status: ExecutionStatus
    result: dict[str, Any] | None = None
    error: PathError | None = None


class ProgressUpdate(BaseModel):
    """One learning-objective milestone inside a completed result (proposed; see docs/ASSUMPTIONS.md)."""

    model_config = ConfigDict(extra="forbid")

    objective: str = Field(..., min_length=1, max_length=100)
    level: str | None = Field(None, max_length=50)
    score: float | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class PathResultPayload(BaseModel):
    """How the Central Backend reads `result` when an execution completes (proposed convention).

    summary  -> stored as the unified Result (Level 1 reporting); Path-specific shape.
                Omit it (or send null) for steps that are not a reportable milestone, such as
                saving one quiz answer: then nothing is stored centrally.
    progress -> optional milestones stored in the cross-Path progress history.
    output   -> what the app needs to show next (Path-specific). Passed back to the app,
                never stored by the Central Backend.
    kind     -> activity_summary | assessment_summary | skill_progress | progress_update
    Anything else in `result` is kept inside the stored summary under "extra".
    """

    model_config = ConfigDict(extra="allow")

    kind: str = Field("activity_summary", max_length=32)
    summary: dict[str, Any] | None = None
    progress: list[ProgressUpdate] = Field(default_factory=list)
    output: Any = None


class SessionLifecycleEvent(BaseModel):
    """Central Backend -> Path: POST {PATH_BASE_URL}/v1/session-events (Addendum 01, section 3).
    The exact shape is to be agreed in the shared specification; this is the Central proposal."""

    event_id: uuid.UUID
    event: SessionEvent
    session_id: uuid.UUID
    child_id: uuid.UUID
    challenge_id: str | None = None
    occurred_at: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)
