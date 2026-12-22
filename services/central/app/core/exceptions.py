"""One error format for every response:

    {"error": {"code": "...", "message": "...", "details": null, "request_id": "..."}}

Raw exceptions and stack traces never reach the client.
"""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .request_context import current_request_id

log = logging.getLogger("berri.errors")


class ErrorCode:
    INVALID_REQUEST = "INVALID_REQUEST"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    REQUEST_TOO_LARGE = "REQUEST_TOO_LARGE"
    PATH_SERVICE_UNAVAILABLE = "PATH_SERVICE_UNAVAILABLE"
    PATH_SERVICE_TIMEOUT = "PATH_SERVICE_TIMEOUT"
    PATH_REQUEST_REJECTED = "PATH_REQUEST_REJECTED"
    PATH_INVALID_RESPONSE = "PATH_INVALID_RESPONSE"
    PROCESSING_FAILED = "PROCESSING_FAILED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class AppError(Exception):
    """An expected failure with a stable code. Raise it from services and endpoints."""

    status_code = 400
    code = ErrorCode.INVALID_REQUEST

    def __init__(self, message: str, *, code: str | None = None, status_code: int | None = None, details=None):
        super().__init__(message)
        self.message = message
        self.details = details
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code


class InvalidRequest(AppError):
    status_code, code = 422, ErrorCode.INVALID_REQUEST


class Unauthorized(AppError):
    status_code, code = 401, ErrorCode.UNAUTHORIZED


class Forbidden(AppError):
    status_code, code = 403, ErrorCode.FORBIDDEN


class NotFound(AppError):
    status_code, code = 404, ErrorCode.NOT_FOUND


class Conflict(AppError):
    status_code, code = 409, ErrorCode.CONFLICT


class PathServiceUnavailable(AppError):
    status_code, code = 503, ErrorCode.PATH_SERVICE_UNAVAILABLE


class PathServiceTimeout(AppError):
    status_code, code = 504, ErrorCode.PATH_SERVICE_TIMEOUT


class PathRequestRejected(AppError):
    status_code, code = 422, ErrorCode.PATH_REQUEST_REJECTED


class PathInvalidResponse(AppError):
    status_code, code = 502, ErrorCode.PATH_INVALID_RESPONSE


def error_body(code: str, message: str, details=None) -> dict:
    return {"error": {"code": code, "message": message, "details": details, "request_id": current_request_id() or None}}


def error_response(status_code: int, code: str, message: str, details=None, headers=None) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=error_body(code, message, details), headers=headers)


_HTTP_CODES = {
    400: ErrorCode.INVALID_REQUEST,
    401: ErrorCode.UNAUTHORIZED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.INVALID_REQUEST,
    409: ErrorCode.CONFLICT,
    413: ErrorCode.REQUEST_TOO_LARGE,
    422: ErrorCode.INVALID_REQUEST,
}


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError):
        return error_response(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        # only field locations and messages: never echo the submitted values back
        details = [{"field": ".".join(str(p) for p in e.get("loc", ())), "message": e.get("msg", "")} for e in exc.errors()]
        return error_response(422, ErrorCode.INVALID_REQUEST, "The request is not valid.", details)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        code = _HTTP_CODES.get(exc.status_code, ErrorCode.INTERNAL_ERROR if exc.status_code >= 500 else ErrorCode.INVALID_REQUEST)
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return error_response(exc.status_code, code, message, headers=getattr(exc, "headers", None))

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception):
        log.exception("unhandled error")
        return error_response(500, ErrorCode.INTERNAL_ERROR, "Something went wrong on our side.")
