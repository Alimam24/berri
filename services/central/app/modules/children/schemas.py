import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_PROFILE_BYTES = 2048
Age = Annotated[int, Field(strict=True, ge=1, le=17)]


def _clean_name(value: str) -> str:
    value = " ".join((value or "").split())
    if not value:
        raise ValueError("Please write a name or nickname.")
    return value


def _check_profile(value: dict | None) -> dict | None:
    import json
    if value is not None and len(json.dumps(value)) > MAX_PROFILE_BYTES:
        raise ValueError(f"profile is limited to {MAX_PROFILE_BYTES} bytes")
    return value


class ChildCreate(BaseModel):
    display_name: str = Field(..., max_length=30, description="First name or nickname only")
    profile: dict[str, Any] = Field(default_factory=dict, description="Profile fields required by the Paths")
    age_years: Age | None = None

    _name = field_validator("display_name")(_clean_name)
    _profile = field_validator("profile")(_check_profile)


class ChildUpdate(BaseModel):
    display_name: str | None = Field(None, max_length=30)
    profile: dict[str, Any] | None = None
    age_years: Age | None = None

    @field_validator("display_name")
    @classmethod
    def _name(cls, v):
        return None if v is None else _clean_name(v)

    _profile = field_validator("profile")(_check_profile)


class ChildOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str
    profile: dict[str, Any]
    age_years: Age | None
    relationship: Literal["owner", "guardian"]
    created_at: datetime
    updated_at: datetime
