"""Path 1 envelopes compatible with the shared Central contract v1.0.0."""
from typing import Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, model_validator
from typing import Annotated

Number = Annotated[int, Field(gt=0, strict=True)]


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ChildRequest(BaseModel):
    request_id: UUID
    child_id: UUID
    child_profile: dict[str, Any] = Field(default_factory=dict)


class StartAssessment(Action):
    action: Literal["start_assessment"]
    skill_id: Literal["SK1", "SK2"]


class SaveAnswer(Action):
    action: Literal["save_answer"]
    assessment_id: Number
    question_id: str
    text: str = Field(max_length=1000)
    skipped: StrictBool = False

    @model_validator(mode="after")
    def explicit_skip(self):
        if self.skipped == bool(self.text):
            raise ValueError("Confirm text or explicitly skip.")
        return self


class Submit(Action):
    action: Literal["submit_assessment"]
    assessment_id: Number


class NewStory(Action):
    action: Literal["new_story"]
    skill_id: Literal["SK1", "SK2"]


class Progress(Action):
    action: Literal["story_progress"]
    story_id: Number


class Answer(Action):
    action: Literal["story_answer"]
    story_id: Number
    text: str = Field(min_length=1, max_length=1000)


class ExecutionRequest(ChildRequest):
    session_id: UUID
    challenge_id: str | None = Field(None, max_length=64)
    input: StartAssessment | SaveAnswer | Submit | NewStory | Progress | Answer = Field(discriminator="action")
    metadata: dict[str, Any]


class QueryRequest(ChildRequest):
    query: Literal["skills", "overview", "assessment", "report", "stories", "story"]
    params: dict[str, Any]


class SessionLifecycleEvent(BaseModel):
    event_id: UUID
    event: str = Field(min_length=1)
    session_id: UUID
    child_id: UUID
    occurred_at: AwareDatetime
    challenge_id: str | None = Field(None, max_length=64)
    metadata: dict[str, Any] = Field(default_factory=dict)


class Skill(BaseModel):
    id: str
    name: str


class AvailableSkill(Skill):
    available: bool


class Question(BaseModel):
    id: str
    story: str
    question: str


class AssessmentView(BaseModel):
    id: int = Field(gt=0)
    child_id: UUID
    child_name: str
    skill: Skill
    status: Literal["in_progress", "evaluating", "submitted"] = "in_progress"
    questions: list[Question] = Field(min_length=6, max_length=6)
    answers: dict[str, str] = Field(default_factory=dict)
    skipped_questions: list[str] = Field(default_factory=list)
    current_question_index: int | None = Field(0, ge=0, le=5)


class StoryView(BaseModel):
    id: Number
    child_id: UUID
    skill: Skill
    story: str
    question: str
    status: Literal["new", "reading", "answered"]
    answer: str | None
    created_at: AwareDatetime
    evaluation_status: Literal["pending", "scored"] | None = None


class StorySummary(BaseModel):
    id: Number
    skill_id: str
    created_at: AwareDatetime
    status: Literal["new", "reading", "answered"]


class ReportSkill(AvailableSkill):
    assessment: dict | None
    complete: bool
    assessed: bool
    components: dict[str, float | None]


class Report(BaseModel):
    skills: list[ReportSkill]


class QueryResponse(BaseModel):
    request_id: UUID
    result: Report | StoryView | AssessmentView | list[AvailableSkill] | list[StorySummary]


class Saved(BaseModel):
    ok: Literal[True]


class Measurement(BaseModel):
    objective: str
    score: float = Field(ge=0, le=100)
    details: dict[str, str]


class ActivityResult(BaseModel):
    kind: Literal["activity_summary", "assessment_summary"] = "activity_summary"
    output: StoryView | AssessmentView | Saved
    summary: dict | None = None
    progress: list[Measurement] = Field(default_factory=list)


class ExecutionResponse(BaseModel):
    request_id: UUID
    execution_id: UUID
    status: Literal["completed", "processing", "failed"]
    result: ActivityResult | None = None
    error: dict | None = None


class PathError(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: PathError
