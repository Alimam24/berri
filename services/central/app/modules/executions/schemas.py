import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ...schemas.common import PathName
from ...schemas.execution import ExecutionStatus


class ExecutionCreate(BaseModel):
    request_id: uuid.UUID | None = Field(
        None, description="Idempotency key. Send the same value when retrying the same request; "
                          "a new value means a new execution. Generated if omitted.")
    challenge_id: str | None = Field(None, max_length=64, description="Defaults to the session's challenge")
    input: dict[str, Any] = Field(default_factory=dict, description="Path-specific input")
    metadata: dict[str, Any] = Field(default_factory=dict)


class ExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="Central execution id (use it to poll)")
    request_id: uuid.UUID
    correlation_id: uuid.UUID
    session_id: uuid.UUID
    child_id: uuid.UUID
    path: PathName
    challenge_id: str | None
    status: ExecutionStatus
    result_id: uuid.UUID | None = None
    result: dict[str, Any] | None = Field(None, description="The stored summary, once completed")
    output: Any = Field(None, description="What the app shows next (Path-specific). Not stored centrally.")
    error: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
    stale: bool = Field(False, description="True if the Path could not be reached to refresh the status")
