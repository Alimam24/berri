from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from ..users.schemas import UserOut


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    display_name: str | None = Field(None, max_length=80)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class RefreshIn(BaseModel):
    refresh_token: str = Field(..., min_length=20, max_length=200)


class TokenPair(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(..., description="Access token lifetime in seconds")
    refresh_token: str
    refresh_expires_in: int
    user: UserOut
