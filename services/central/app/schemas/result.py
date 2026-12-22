"""Public result and progress shapes (what the mobile app reads)."""
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from ..modules.recommendations.service import Profile
from .common import Page, PathName


class ResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    child_id: uuid.UUID
    session_id: uuid.UUID | None
    execution_id: uuid.UUID | None
    challenge_id: str | None
    path: PathName
    kind: str
    summary: dict[str, Any]
    recorded_at: datetime


class ResultPage(Page):
    items: list[ResultOut]


class ObjectiveProgress(BaseModel):
    objective: str
    level: str | None
    score: float | None
    details: dict[str, Any]
    updated_at: datetime
    history_count: int


class PathProgress(BaseModel):
    path: PathName
    activities_completed: int
    sessions_started: int
    last_activity_at: datetime | None
    objectives: list[ObjectiveProgress]



class ChildProgress(BaseModel):
    child_id: uuid.UUID
    paths: list[PathProgress]
    skill_profile: Profile
