"""Path client behaviour: retries, timeouts, failure mapping, headers. No real network."""
import json
import uuid

import httpx
import pytest

from app.core.config import Settings
from app.core.exceptions import (AppError, ErrorCode, PathInvalidResponse, PathRequestRejected,
                                 PathServiceTimeout, PathServiceUnavailable)
from app.core.request_context import correlation_id_var, request_id_var
from app.integrations.path_2_client import Path2Client
from app.integrations.path_3_client import Path3Client
from app.schemas.execution import PathExecutionRequest


def settings(**kw):
    values = dict(_env_file=None, path_2_base_url="http://path-2.test", path_2_service_token="secret-2",
                  path_max_retries=2, path_retry_backoff_seconds=0)
    return Settings(**{**values, **kw})


def make_request():
    return PathExecutionRequest(request_id=uuid.uuid4(), child_id=uuid.uuid4(), session_id=uuid.uuid4(),
                                challenge_id="p2.river", input={"strokes": []})


def ok_body(req: httpx.Request, status="completed"):
    body = json.loads(req.content)
    return {"request_id": body["request_id"], "execution_id": "exec-1", "status": status,
            "result": {"summary": {}} if status == "completed" else None, "error": None}


async def test_sends_service_token_and_tracing_headers():
    seen = {}

    def handler(req):
        seen.update(req.headers)
        return httpx.Response(200, json=ok_body(req))

    rid, cid = str(uuid.uuid4()), str(uuid.uuid4())
    t1, t2 = request_id_var.set(rid), correlation_id_var.set(cid)
    try:
        client = Path2Client(settings(), transport=httpx.MockTransport(handler))
        request = make_request()
        response = await client.execute(request)
    finally:
        request_id_var.reset(t1)
        correlation_id_var.reset(t2)
    assert response.status == "completed"
    assert seen["authorization"] == "Bearer secret-2"
    assert seen["x-request-id"] == str(request.request_id)  # the logical request's id
    assert seen["x-correlation-id"] == cid
    await client.aclose()


async def test_retries_transient_failures_then_succeeds():
    calls = []

    def handler(req):
        calls.append(json.loads(req.content)["request_id"])
        return httpx.Response(503) if len(calls) < 3 else httpx.Response(200, json=ok_body(req))

    client = Path2Client(settings(), transport=httpx.MockTransport(handler))
    response = await client.execute(make_request())
    assert response.status == "completed"
    assert len(calls) == 3 and len(set(calls)) == 1  # same request_id on every retry
    await client.aclose()


async def test_gives_up_after_limited_retries():
    calls = []

    def handler(req):
        calls.append(1)
        raise httpx.ConnectError("refused", request=req)

    client = Path2Client(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(PathServiceUnavailable):
        await client.execute(make_request())
    assert len(calls) == 3  # 1 try + 2 retries
    await client.aclose()


async def test_timeout_maps_to_path_service_timeout():
    def handler(req):
        raise httpx.ReadTimeout("slow", request=req)

    client = Path2Client(settings(path_max_retries=0), transport=httpx.MockTransport(handler))
    with pytest.raises(PathServiceTimeout) as err:
        await client.execute(make_request())
    assert err.value.status_code == 504
    await client.aclose()


async def test_client_errors_are_not_retried():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(422, json={"error": {"code": "INVALID_REQUEST", "message": "bad strokes"}})

    client = Path2Client(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(PathRequestRejected) as err:
        await client.execute(make_request())
    assert len(calls) == 1
    assert err.value.details["path_error"] == {"code": "INVALID_REQUEST", "message": "bad strokes"}
    await client.aclose()


async def test_server_error_is_processing_failure():
    client = Path2Client(settings(), transport=httpx.MockTransport(lambda req: httpx.Response(500, text="boom")))
    with pytest.raises(AppError) as err:
        await client.execute(make_request())
    assert err.value.code == ErrorCode.PROCESSING_FAILED and "boom" not in err.value.message
    await client.aclose()


@pytest.mark.parametrize("body", [
    "not json",
    {"execution_id": "x", "status": "completed"},  # request_id missing
    {"request_id": str(uuid.uuid4()), "execution_id": "x", "status": "done"},  # unknown status
])
async def test_unreadable_answers_are_invalid_responses(body):
    def handler(req):
        return httpx.Response(200, text=body) if isinstance(body, str) else httpx.Response(200, json=body)

    client = Path2Client(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(PathInvalidResponse):
        await client.execute(make_request())
    await client.aclose()


async def test_answer_for_another_request_is_rejected():
    def handler(req):
        body = ok_body(req)
        body["request_id"] = str(uuid.uuid4())
        return httpx.Response(200, json=body)

    client = Path2Client(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(PathInvalidResponse):
        await client.execute(make_request())
    await client.aclose()


async def test_unconfigured_path_is_unavailable_without_network():
    def handler(req):  # pragma: no cover - must not be called
        raise AssertionError("no call expected")

    client = Path3Client(settings(), transport=httpx.MockTransport(handler))
    assert not client.configured
    with pytest.raises(PathServiceUnavailable) as err:
        await client.execute(make_request())
    assert err.value.details["reason"] == "not_configured"
    assert await client.health() == "not_configured"
    await client.aclose()


async def test_health_never_raises():
    def handler(req):
        raise httpx.ConnectError("down", request=req)

    client = Path2Client(settings(), transport=httpx.MockTransport(handler))
    assert await client.health() == "unavailable"
    await client.aclose()
