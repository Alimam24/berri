from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ...schemas.common import PathName

CHALLENGE_ID = r"^[a-z0-9][a-zA-Z0-9._-]{0,63}$"


class ChallengeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    path: PathName
    title: str
    version: int
    is_active: bool
    sort_order: int
    path_metadata: dict[str, Any] = Field(description="Path-specific fields; shape defined by each Path")
    created_at: datetime
    updated_at: datetime


class ChallengeCreate(BaseModel):
    id: str = Field(..., pattern=CHALLENGE_ID, description="Stable identifier shared with the Path service")
    path: PathName
    title: str = Field(..., min_length=1, max_length=200)
    is_active: bool = True
    sort_order: int = 0
    path_metadata: dict[str, Any] = Field(default_factory=dict)


class ChallengeUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    is_active: bool | None = None
    sort_order: int | None = None
    path_metadata: dict[str, Any] | None = None
