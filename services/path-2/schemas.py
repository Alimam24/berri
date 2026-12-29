import json
from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StrictFloat, StrictInt, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


def finite_object(value: dict) -> dict:
    json.dumps(value, allow_nan=False)
    return value


JSONObject = Annotated[dict, AfterValidator(finite_object)]
ChallengeID = Annotated[str, Field(min_length=1, max_length=64)]
Point = tuple[StrictInt | StrictFloat, StrictInt | StrictFloat]
Strokes = Annotated[list[list[Point]], Field(max_length=600)]
Outcome = Literal["correct", "partially_correct", "incorrect"]


class SubmissionInput(StrictModel):
    action: Literal["submit_drawing"]
    challenge_id: ChallengeID
    strokes: Strokes
    replay: bool = Field(default=False, strict=True)


class CompletionInput(StrictModel):
    action: Literal["complete_challenge"]
    challenge_id: ChallengeID


class Execution(StrictModel):
    request_id: UUID
    child_id: UUID
    session_id: UUID
    challenge_id: ChallengeID | None = None
    input: Annotated[SubmissionInput | CompletionInput, Field(discriminator="action")]
    metadata: JSONObject = Field(default_factory=dict)
    child_profile: JSONObject = Field(default_factory=dict)


class Query(StrictModel):
    request_id: UUID
    child_id: UUID
    query: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    params: JSONObject
    child_profile: JSONObject = Field(default_factory=dict)


class SessionEvent(StrictModel):
    event_id: UUID
    child_id: UUID
    session_id: UUID
    challenge_id: ChallengeID | None = None
    event: str = Field(min_length=1, max_length=64)
    occurred_at: AwareDatetime
    metadata: JSONObject = Field(default_factory=dict)

    @field_validator("occurred_at", mode="before")
    @classmethod
    def check_utc_timestamp(cls, value):
        if not isinstance(value, str) or "T" not in value:
            raise ValueError("occurred_at must be an ISO 8601 UTC timestamp")
        timestamp = datetime.fromisoformat(value)
        if timestamp.utcoffset() != timedelta(0):
            raise ValueError("occurred_at must be in UTC")
        return timestamp


class Challenge(StrictModel):
    id: ChallengeID
    scene: str
    title: str
    instruction: str


class CurrentChallenge(StrictModel):
    finished: bool
    challenge: Challenge | None
    number: int = Field(ge=1)
    total: int = Field(ge=1)
    tries: int = Field(ge=0)


class CompletedChallenge(Challenge):
    status: Literal["done"]
    strokes: Strokes
    best_outcome: Outcome | None = None


class NextChallenge(Challenge):
    status: Literal["up_next"]
    strokes: None


class FutureChallenge(StrictModel):
    id: ChallengeID
    status: Literal["coming_up"]


class Progress(StrictModel):
    done: int = Field(ge=0)
    total: int = Field(ge=1)
    items: list[Annotated[CompletedChallenge | NextChallenge | FutureChallenge, Field(discriminator="status")]]


class QueryResponse(StrictModel):
    request_id: UUID
    result: CurrentChallenge | Progress


CompletionKind = Literal["solved", "effort"]


class DrawingSubmission(StrictModel):
    submission_id: int = Field(gt=0)
    outcome: Outcome
    tries: int = Field(ge=1)
    promote_continue: bool


class ChallengeCompletion(StrictModel):
    kind: CompletionKind
    strokes: Strokes
    next: CurrentChallenge


class Milestone(StrictModel):
    activity: Literal["drawing_challenge"]
    challenge_id: ChallengeID
    completion: CompletionKind
    outcome: Outcome


class ProgressUpdate(StrictModel):
    objective: str = Field(min_length=1, max_length=100)
    level: str | None = Field(max_length=50)
    score: float | None
    details: JSONObject


class SubmissionResult(StrictModel):
    kind: Literal["activity_summary"]
    summary: None
    progress: list[ProgressUpdate] = Field(max_length=0)
    output: DrawingSubmission


class CompletionResult(StrictModel):
    kind: Literal["activity_summary"]
    summary: Milestone
    progress: list[ProgressUpdate]
    output: ChallengeCompletion


class PathFailure(StrictModel):
    code: str
    message: str
    details: JSONObject | None = None


class HTTPFailure(PathFailure):
    request_id: UUID | None


class ErrorResponse(StrictModel):
    error: HTTPFailure


class ExecutionResponse(StrictModel):
    request_id: UUID
    execution_id: UUID


class Pending(ExecutionResponse):
    status: Literal["accepted", "processing"]
    result: None
    error: None


class Completed(ExecutionResponse):
    status: Literal["completed"]
    result: SubmissionResult | CompletionResult
    error: None


class Failed(ExecutionResponse):
    status: Literal["failed"]
    result: None
    error: PathFailure


ExecutionResult = Annotated[Pending | Completed | Failed, Field(discriminator="status")]


class Acknowledgement(StrictModel):
    received: Literal[True]


class HealthStatus(StrictModel):
    status: Literal["ok"]
    path: Literal["path_2"]
