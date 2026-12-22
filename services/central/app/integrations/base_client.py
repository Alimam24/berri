"""Base HTTP client for one Path service.

Every Path gets its own client (own base URL, own service token, own connection pool), so one
Path being slow or down never blocks the others. Behaviour:

- Configurable connect/read timeouts.
- Limited retries with exponential backoff, only for transient failures
  (connection errors, timeouts, 429/502/503/504). Execution requests are safe to retry
  because the Path de-duplicates by request_id (shared contract).
- X-Request-ID and X-Correlation-ID on every call.
- Path errors are mapped to the Central error codes; Path internals never leak to the app.
"""

import asyncio
import json as jsonlib
import logging
import uuid
from urllib.parse import quote

import httpx
from pydantic import ValidationError

from ..core.config import Settings
from ..core.exceptions import (
    AppError,
    Conflict,
    ErrorCode,
    NotFound,
    PathInvalidResponse,
    PathRequestRejected,
    PathServiceTimeout,
    PathServiceUnavailable,
)
from ..core.request_context import current_correlation_id, current_request_id
from ..schemas.execution import (
    PathExecutionRequest,
    PathExecutionResponse,
    PathQueryRequest,
    PathQueryResponse,
    SessionLifecycleEvent,
)

log = logging.getLogger("berri.paths")

TRANSIENT_STATUS = {429, 502, 503, 504}


class PathClient:
    path: str = "path_x"
    display_name: str = "Path"

    def __init__(self, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None):
        self.base_url = settings.path_base_url(self.path)
        self.configured = bool(self.base_url)
        self.max_retries = max(0, settings.path_max_retries)
        self.backoff = settings.path_retry_backoff_seconds
        self.health_timeout = settings.path_health_timeout_seconds
        token = settings.path_service_token(self.path)
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._client = httpx.AsyncClient(
            base_url=self.base_url or "http://not-configured.invalid",
            headers=headers,
            timeout=httpx.Timeout(
                settings.path_read_timeouts.get(self.path, settings.path_read_timeout_seconds),
                connect=settings.path_connect_timeouts.get(self.path, settings.path_connect_timeout_seconds),
            ),
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    # ---------- transport ----------
    def _headers(self, request_id: str | None = None, correlation_id=None) -> dict:
        return {
            "X-Request-ID": request_id or current_request_id() or str(uuid.uuid4()),
            "X-Correlation-ID": str(correlation_id or current_correlation_id() or uuid.uuid4()),
        }

    async def _send(
        self,
        method: str,
        url: str,
        *,
        json=None,
        request_id: str | None = None,
        correlation_id=None,
        retry: bool = True,
        timeout: float | None = None,
    ) -> httpx.Response:
        if not self.configured:
            raise PathServiceUnavailable(
                f"{self.display_name} is not available right now.",
                details={"path": self.path, "reason": "not_configured"},
            )
        attempts = 1 + (self.max_retries if retry else 0)
        failure: AppError | None = None
        for attempt in range(attempts):
            delay = self.backoff * (2**attempt)
            try:
                kwargs = {"json": json, "headers": self._headers(request_id, correlation_id)}
                if timeout is not None:
                    kwargs["timeout"] = timeout
                response = await self._client.request(method, url, **kwargs)
            except httpx.TimeoutException:
                failure = PathServiceTimeout(
                    f"{self.display_name} took too long to answer.", details={"path": self.path}
                )
            except httpx.TransportError:
                failure = PathServiceUnavailable(
                    f"{self.display_name} is not available right now.", details={"path": self.path}
                )
            else:
                if response.status_code not in TRANSIENT_STATUS:
                    return response
                retry_after = response.headers.get("Retry-After", "")
                if retry_after.isdecimal() and len(retry_after) < 8:
                    delay = max(delay, min(10, int(retry_after)))
                failure = PathServiceUnavailable(
                    f"{self.display_name} is not available right now.",
                    details={"path": self.path, "status": response.status_code},
                )
            log.warning(
                "path call failed",
                extra={
                    "fields": {
                        "path": self.path,
                        "method": method,
                        "attempt": attempt + 1,
                        "error_code": failure.code,
                    }
                },
            )
            if attempt < attempts - 1:
                await asyncio.sleep(delay)
        raise failure

    def _refuse_bad_credentials(self, response: httpx.Response) -> None:
        # The Path refused our service token: a deployment problem, never the app's fault.
        if response.status_code in (401, 403):
            log.error("path refused service credentials", extra={"fields": {"path": self.path}})
            raise PathServiceUnavailable(
                f"{self.display_name} is not available right now.",
                details={"path": self.path, "reason": "credentials"},
            )

    def _read_execution(self, response: httpx.Response, expected_request_id=None) -> PathExecutionResponse:
        self._refuse_bad_credentials(response)
        if response.status_code >= 500:
            raise AppError(
                f"{self.display_name} could not process the request.",
                code=ErrorCode.PROCESSING_FAILED,
                status_code=502,
                details={"path": self.path, "status": response.status_code},
            )
        if response.status_code == 409:
            raise Conflict("The Path reported a conflict.")
        if response.status_code == 404:
            raise NotFound("Path resource not found.")
        if response.status_code >= 400:
            raise PathRequestRejected(
                f"{self.display_name} did not accept the request.",
                details={"path": self.path, "status": response.status_code, "path_error": _path_error(response)},
            )
        try:
            parsed = PathExecutionResponse.model_validate(_json(response))
        except (ValueError, ValidationError):
            raise PathInvalidResponse(
                f"{self.display_name} sent an answer we could not read.", details={"path": self.path}
            )
        if (
            response.status_code not in (200, 202)
            or response.status_code == 202
            and parsed.status in ("completed", "failed")
        ):
            raise PathInvalidResponse("Invalid execution status.")
        if expected_request_id is not None and parsed.request_id != expected_request_id:
            raise PathInvalidResponse(
                f"{self.display_name} answered a different request.", details={"path": self.path}
            )
        return parsed

    # ---------- contract operations ----------
    async def execute(self, request: PathExecutionRequest, correlation_id=None) -> PathExecutionResponse:
        """POST /v1/executions. Safe to retry: the Path de-duplicates by request_id."""
        payload = self.to_path_request(request)
        response = await self._send(
            "POST",
            "/v1/executions",
            json=payload,
            correlation_id=correlation_id,
            request_id=str(request.request_id),
        )
        return self._read_execution(response, expected_request_id=request.request_id)

    async def get_execution(
        self, path_execution_id: str, request_id=None, correlation_id=None
    ) -> PathExecutionResponse:
        response = await self._send(
            "GET",
            f"/v1/executions/{quote(path_execution_id, safe='')}",
            correlation_id=correlation_id,
            request_id=str(request_id) if request_id else None,
        )
        parsed = self._read_execution(response, expected_request_id=request_id)
        if response.status_code != 200 or parsed.execution_id != path_execution_id:
            raise PathInvalidResponse("Mismatched execution.")
        return parsed

    async def delete_child(self, child_id: uuid.UUID):
        response = await self._send("DELETE", f"/v1/children/{child_id}", retry=False)
        if response.status_code != 204:
            raise PathServiceUnavailable("Deletion unconfirmed.")

    async def query(self, request: PathQueryRequest) -> PathQueryResponse:
        """POST /v1/queries. Read-only, so it is always safe to retry.
        The Path's 4xx message is passed on (it is written for users); 404 and 409 keep their meaning."""
        response = await self._send(
            "POST", "/v1/queries", json=request.model_dump(mode="json"), request_id=str(request.request_id)
        )
        self._refuse_bad_credentials(response)
        if response.status_code >= 500:
            raise AppError(
                f"{self.display_name} could not answer.",
                code=ErrorCode.PROCESSING_FAILED,
                status_code=502,
                details={"path": self.path, "status": response.status_code},
            )
        if response.status_code >= 400:
            path_error = _path_error(response) or {}
            message = path_error.get("message") or f"{self.display_name} did not accept the request."
            details = {"path": self.path, "path_error_code": path_error.get("code")}
            if response.status_code == 404:
                raise NotFound(message, details=details)
            if response.status_code == 409:
                raise Conflict(message, details=details)
            raise PathRequestRejected(message, details=details)
        try:
            parsed = PathQueryResponse.model_validate(_json(response))
        except (ValueError, ValidationError):
            raise PathInvalidResponse(
                f"{self.display_name} sent an answer we could not read.", details={"path": self.path}
            )
        if response.status_code != 200 or parsed.request_id != request.request_id:
            raise PathInvalidResponse(
                f"{self.display_name} answered a different request.", details={"path": self.path}
            )
        return parsed

    async def send_session_event(self, event: SessionLifecycleEvent) -> None:
        response = await self._send("POST", "/v1/session-events", json=event.model_dump(mode="json"))
        if response.status_code not in (200, 202):
            raise PathRequestRejected(
                f"{self.display_name} did not accept the session event.",
                details={"path": self.path, "status": response.status_code},
            )

    async def health(self) -> str:
        """'ok' | 'unavailable' | 'not_configured'. Never raises; no retries."""
        if not self.configured:
            return "not_configured"
        try:
            response = await self._send("GET", "/health", retry=False, timeout=self.health_timeout)
            return "ok" if response.status_code == 200 else "unavailable"
        except AppError:
            return "unavailable"

    # ---------- Path-specific hook ----------
    def to_path_request(self, request: PathExecutionRequest) -> dict:
        """Override in a Path client if that Path needs a different wire shape."""
        return request.model_dump(mode="json")


def _json(response):
    body = response.json()
    jsonlib.dumps(body, allow_nan=False)
    return body


def _path_error(response: httpx.Response):
    try:
        body = response.json()
    except ValueError:
        return None
    err = body.get("error") if isinstance(body, dict) else None
    if isinstance(err, dict):
        return {"code": err.get("code"), "message": err.get("message")}
    return None
