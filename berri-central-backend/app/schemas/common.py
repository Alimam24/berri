"""Schemas shared by the public API and the Path contract."""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

PathName = Literal["path_1", "path_2", "path_3"]


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Any = None
    request_id: str | None = None


class ErrorResponse(BaseModel):
    """The one error format used by the Central Backend and every Path."""

    error: ErrorDetail


class Page(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    total: int
    limit: int
    offset: int


# Documented on every route so the OpenAPI file shows the error format.
ERROR_RESPONSES = {
    400: {"model": ErrorResponse, "description": "Invalid request"},
    401: {"model": ErrorResponse, "description": "Not logged in or token expired"},
    403: {"model": ErrorResponse, "description": "Logged in but not allowed"},
    404: {"model": ErrorResponse, "description": "Not found (or not yours)"},
    422: {"model": ErrorResponse, "description": "Validation failed"},
}
