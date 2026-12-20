"""Pure ASGI middleware (no BaseHTTPMiddleware, so streaming and context vars behave).

RequestContextMiddleware: gives every request a request_id and a correlation_id
(taken from X-Request-ID / X-Correlation-ID when valid, otherwise new), returns them
as response headers, writes one access-log line, and rejects bodies over the size limit.
"""
import json
import logging
import time
import uuid

from .exceptions import ErrorCode, error_body
from .request_context import correlation_id_var, request_id_var

log = logging.getLogger("berri.access")


def _valid_id(value: str | None) -> str | None:
    if not value or len(value) > 64:
        return None
    try:
        return str(uuid.UUID(value))
    except ValueError:
        return None


class _BodyTooLarge(Exception):
    pass


class RequestContextMiddleware:
    def __init__(self, app, max_body_bytes: int):
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        request_id = _valid_id(headers.get("x-request-id")) or str(uuid.uuid4())
        correlation_id = _valid_id(headers.get("x-correlation-id")) or request_id
        t_req = request_id_var.set(request_id)
        t_cor = correlation_id_var.set(correlation_id)
        started = time.perf_counter()
        status = {"code": 500, "sent": False}

        async def send_with_ids(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
                status["sent"] = True
                extra = [(b"x-request-id", request_id.encode()), (b"x-correlation-id", correlation_id.encode())]
                message = {**message, "headers": list(message.get("headers", [])) + extra}
            await send(message)

        try:
            declared = headers.get("content-length")
            if declared is not None and declared.isdigit() and int(declared) > self.max_body_bytes:
                await self._too_large(send_with_ids)
                return

            received = 0

            async def limited_receive():
                nonlocal received
                message = await receive()
                if message["type"] == "http.request":
                    received += len(message.get("body", b""))
                    if received > self.max_body_bytes:
                        raise _BodyTooLarge()
                return message

            try:
                await self.app(scope, limited_receive, send_with_ids)
            except _BodyTooLarge:
                if not status["sent"]:
                    await self._too_large(send_with_ids)
            except Exception:
                # Caught here (not in an outer handler) so the answer still carries the request id.
                log.exception("unhandled error")
                if not status["sent"]:
                    await self._send_error(send_with_ids, 500, ErrorCode.INTERNAL_ERROR,
                                           "Something went wrong on our side.")
        finally:
            log.info(
                "request",
                extra={"fields": {
                    "method": scope.get("method"),
                    "route": scope.get("path"),  # path only: query strings may carry data
                    "status": status["code"],
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                }},
            )
            request_id_var.reset(t_req)
            correlation_id_var.reset(t_cor)

    async def _too_large(self, send):
        await self._send_error(send, 413, ErrorCode.REQUEST_TOO_LARGE, "The request is too large.")

    async def _send_error(self, send, status_code: int, code: str, message: str):
        body = json.dumps(error_body(code, message)).encode()
        await send({"type": "http.response.start", "status": status_code,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})
