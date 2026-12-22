"""Service authentication and request tracing."""
import logging
from secrets import compare_digest
from uuid import UUID, uuid4

from fastapi import Header, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import PathFailure

log = logging.getLogger("uvicorn.error")
bearer = HTTPBearer(auto_error=False, scheme_name="serviceToken")


def trace_id(value: str | None) -> str:
    try:
        return str(UUID(value or ""))
    except ValueError:
        return str(uuid4())


async def trace(request: Request, call_next):
    rid = trace_id(request.headers.get("X-Request-ID"))
    cid = trace_id(request.headers.get("X-Correlation-ID"))
    response = await call_next(request)
    response.headers.update({"X-Request-ID": rid, "X-Correlation-ID": cid})
    log.info("request_id=%s correlation_id=%s status=%s", rid, cid, response.status_code)
    return response


def service_token(token):
    async def authenticate(
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
        x_request_id: UUID | None = Header(None, alias="X-Request-ID"),
        x_correlation_id: UUID | None = Header(None, alias="X-Correlation-ID"),
    ):
        if not credentials or not compare_digest(credentials.credentials.encode(), token.encode()):
            raise PathFailure(401, "UNAUTHORIZED", "Valid service token required.")
    return authenticate
