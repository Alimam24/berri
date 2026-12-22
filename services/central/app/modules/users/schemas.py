import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: Literal["parent", "admin"]
    display_name: str | None
    created_at: datetime


class UserUpdate(BaseModel):
    display_name: str | None = Field(None, max_length=80)
    current_password: str | None = Field(None, max_length=128)
    new_password: str | None = Field(None, min_length=8, max_length=128)

    @model_validator(mode="after")
    def _password_change_needs_current(self):
        if self.new_password and not self.current_password:
            raise ValueError("current_password is required to set a new password")
        return self
