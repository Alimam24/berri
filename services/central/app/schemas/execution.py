"""The shared execution contract between the Central Backend and every Path (Handoff section 8).

These models are the Central Backend's side of the contract. The same shapes are written out
in contracts/path-service.openapi.yaml for the Path teams. Path-specific fields live inside
`input`, `metadata` and `result`, which are free-form objects.
"""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

ExecutionStatus = Literal["accepted", "processing", "completed", "failed"]

SessionEvent = Literal[
    "session.created", "session.resumed", "session.completed", "session.cancelled", "session.expired"
]


class PathError(BaseModel):
    model_config = ConfigDict(extra="allow")

    code: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1)
    details: Any = None


class PathExecutionRequest(BaseModel):
    """Central Backend -> Path: POST {PATH_BASE_URL}/v1/executions"""

    request_id: uuid.UUID
    child_id: uuid.UUID
    session_id: uuid.UUID
    challenge_id: str | None = Field(None, max_length=64)
    child_profile: dict[str, Any] = Field(
        default_factory=dict, description="Profile fields the Path needs: display_name and profile"
    )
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
    result: Any


class PathExecutionResponse(BaseModel):
    """Path -> Central Backend. Returned by POST /v1/executions and GET /v1/executions/{id}.

    Synchronous Paths answer with status "completed" (or "failed") and the result straight away.
    Asynchronous Paths answer "accepted" or "processing" and are polled later.
    """

    model_config = ConfigDict(extra="allow")

    request_id: uuid.UUID
    execution_id: str = Field(..., min_length=1, max_length=128, pattern=r"^[^/?#]+$")
    status: ExecutionStatus
    result: dict[str, Any] | None = None
    error: PathError | None = None

    @model_validator(mode="after")
    def conditional(self):
        if self.execution_id in (".", ".."):
            raise ValueError("Invalid execution ID")
        if (self.status == "completed") != (self.result is not None) or (self.status == "failed") != (
            self.error is not None
        ):
            raise ValueError("Status does not match result/error")
        return self


class ProgressUpdate(BaseModel):
    """One learning-objective milestone inside a completed result (proposed; see docs/ASSUMPTIONS.md)."""

    model_config = ConfigDict(extra="forbid")

    objective: str = Field(..., min_length=1, max_length=100)
    level: str | None = Field(None, max_length=50)
    score: float | None = Field(None, strict=True, allow_inf_nan=False)

    @model_validator(mode="after")
    def valid_score(self):
        if self.objective.startswith("skill.") and self.score is not None:
            if not 0 <= self.score <= 100 or not all(
                isinstance(self.details.get(k), str) and self.details[k].strip()
                for k in ("source", "scoring_version")
            ):
                raise ValueError("Invalid skill score or provenance")
        return self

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

    """

    model_config = ConfigDict(extra="allow")

    @model_validator(mode="after")
    def unique(self):
        for fields in [self.summary or {}, *(p.details for p in self.progress)]:
            if any(
                k.lower()
                in {
                    "answer",
                    "answers",
                    "strokes",
                    "drawing",
                    "prompt",
                    "trace",
                    "token",
                    "password",
                    "child_name",
                    "input",
                    "output",
                    "text",
                    "report",
                    "scenes",
                    "questions",
                }
                or isinstance(v, (list, dict))
                for k, v in fields.items()
            ):
                raise ValueError("Interaction data is forbidden in milestones")
        if len({p.objective for p in self.progress}) != len(self.progress):
            raise ValueError("Duplicate objective")
        return self

    kind: Literal["activity_summary", "assessment_summary", "progress_update", "skill_progress"] = (
        "activity_summary"
    )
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
    challenge_id: str | None = Field(None, max_length=64)
    occurred_at: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)


class DrawingSubmission(BaseModel):
    model_config = ConfigDict(strict=True)
    submission_id: int = Field(gt=0)
    outcome: Literal["correct", "partially_correct", "incorrect"]
    tries: int = Field(gt=0)
    promote_continue: bool


class ChallengeCompletion(BaseModel):
    kind: Literal["solved", "effort"]
    strokes: list[list[tuple[float, float]]]
    next: dict


class Saved(BaseModel):
    ok: Literal[True]


class SkillRef(BaseModel):
    id: str
    name: str


class AssessmentQuestion(BaseModel):
    id: str
    story: str
    question: str


class AssessmentView(BaseModel):
    id: int = Field(strict=True, gt=0)
    child_id: uuid.UUID
    child_name: str
    skill: SkillRef
    status: Literal["in_progress", "evaluating", "submitted"]
    questions: list[AssessmentQuestion] = Field(min_length=6, max_length=6)
    answers: dict[str, str]
    skipped_questions: list[str]
    current_question_index: int | None = Field(ge=0, le=5)


class StoryView(BaseModel):
    id: int = Field(strict=True, gt=0)
    child_id: uuid.UUID
    skill: SkillRef
    story: str
    question: str
    status: Literal["new", "reading", "answered"]
    answer: str | None
    created_at: AwareDatetime
    evaluation_status: Literal["pending", "scored"] | None
