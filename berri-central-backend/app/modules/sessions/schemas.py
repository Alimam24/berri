import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ...schemas.common import PathName


class SessionCreate(BaseModel):
    child_id: uuid.UUID
    path: PathName
    challenge_id: str | None = Field(None, max_length=64)
    metadata: dict[str, Any] = Field(default_factory=dict, description="Path-specific session metadata")


class SessionUpdate(BaseModel):
    """status: end the session. Without status, the call is a heartbeat that keeps the session alive."""

    status: Literal["completed", "cancelled"] | None = None
    metadata: dict[str, Any] | None = Field(None, description="Merged into the existing metadata")


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    child_id: uuid.UUID
    path: PathName
    challenge_id: str | None
    status: Literal["active", "completed", "cancelled", "expired"]
    metadata: dict[str, Any] = Field(validation_alias="session_metadata")
    started_at: datetime
    last_activity_at: datetime
    ended_at: datetime | None
    last_lifecycle_event: str | None
    lifecycle_delivered: bool | None
    resumed: bool = Field(False, description="True when an active session was resumed instead of created")
