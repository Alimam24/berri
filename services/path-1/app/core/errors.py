"""Domain failures and their shared HTTP responses."""
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException


class PathFailure(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code


def require(condition, message="Activity state conflict."):
    if not condition:
        raise PathFailure(409, "CONFLICT", message)


def error(status: int, code: str, message: str):
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status,
                        headers={"WWW-Authenticate": "Bearer"} if status == 401 else None)


async def failure(request: Request, exc: PathFailure):
    return error(exc.status, exc.code, str(exc))

async def invalid(request: Request, exc: RequestValidationError):
    return error(422, "INVALID_INPUT", "Request does not match the Path 1 contract.")

async def http_error(request: Request, exc: HTTPException):
    return error(exc.status_code, "HTTP_ERROR", "Route or method unavailable.")


def register_error_handlers(api):
    api.add_exception_handler(PathFailure, failure)
    api.add_exception_handler(RequestValidationError, invalid)
    api.add_exception_handler(HTTPException, http_error)
