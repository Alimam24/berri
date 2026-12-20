"""Contract tests: the Central Backend, the written contract and the mock Paths all agree.

Run these against each real Path service as soon as it exists: point CONTRACT_PATH_<N>_URL and
CONTRACT_PATH_<N>_TOKEN at it (see test_live_path_service) to check the Path keeps the contract.
"""
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
import yaml

from app.schemas.execution import (PathExecutionRequest, PathExecutionResponse, PathQueryRequest,
                                   PathQueryResponse, PathResultPayload, SessionLifecycleEvent)
from mock_services.path_service import create_mock_path

SPEC = yaml.safe_load((Path(__file__).resolve().parents[2] / "contracts" / "path-service.openapi.yaml").read_text())
SCHEMAS = SPEC["components"]["schemas"]
PATHS = ("path_1", "path_2", "path_3")


def test_spec_declares_every_operation_the_central_backend_uses():
    assert {"/health", "/v1/executions", "/v1/executions/{execution_id}", "/v1/queries",
            "/v1/session-events"} <= set(SPEC["paths"])
    assert SPEC["components"]["securitySchemes"]["serviceToken"]["scheme"] == "bearer"


@pytest.mark.parametrize("schema_name,model", [
    ("ExecutionRequest", PathExecutionRequest),
    ("ExecutionResponse", PathExecutionResponse),
    ("QueryRequest", PathQueryRequest),
    ("QueryResponse", PathQueryResponse),
    ("SessionLifecycleEvent", SessionLifecycleEvent),
])
def test_written_contract_matches_central_models(schema_name, model):
    written = SCHEMAS[schema_name]
    model_fields = set(model.model_fields)
    assert set(written["properties"]) == model_fields, f"{schema_name} fields differ"
    required_in_model = {n for n, f in model.model_fields.items() if f.is_required()}
    assert required_in_model <= set(written["required"])


def test_status_and_event_values_match():
    statuses = SCHEMAS["ExecutionResponse"]["properties"]["status"]["enum"]
    assert set(statuses) == {"accepted", "processing", "completed", "failed"}
    events = SCHEMAS["SessionLifecycleEvent"]["properties"]["event"]["enum"]
    assert set(events) == set(SessionLifecycleEvent.model_fields["event"].annotation.__args__)


def _request() -> dict:
    return PathExecutionRequest(request_id=uuid.uuid4(), child_id=uuid.uuid4(), session_id=uuid.uuid4(),
                                challenge_id="c1", input={"a": 1}).model_dump(mode="json")


async def check_path_service(transport: httpx.AsyncBaseTransport, base_url: str, token: str) -> None:
    """The checks every Path service must pass. Used for the mocks and for live services."""
    auth = {"Authorization": f"Bearer {token}", "X-Request-ID": str(uuid.uuid4()),
            "X-Correlation-ID": str(uuid.uuid4())}
    async with httpx.AsyncClient(transport=transport, base_url=base_url, timeout=10) as client:
        assert (await client.get("/health")).status_code == 200

        body = _request()
        first = await client.post("/v1/executions", json=body, headers=auth)
        assert first.status_code in (200, 202), first.text
        parsed = PathExecutionResponse.model_validate(first.json())
        assert str(parsed.request_id) == body["request_id"]
        if parsed.status == "completed":
            PathResultPayload.model_validate(parsed.result or {})

        # idempotency: same request_id -> same execution
        again = await client.post("/v1/executions", json=body, headers=auth)
        assert PathExecutionResponse.model_validate(again.json()).execution_id == parsed.execution_id

        polled = await client.get(f"/v1/executions/{parsed.execution_id}", headers=auth)
        assert polled.status_code == 200
        PathExecutionResponse.model_validate(polled.json())

        # unknown execution -> shared error format
        missing = await client.get("/v1/executions/does-not-exist", headers=auth)
        assert missing.status_code == 404 and {"code", "message"} <= set(missing.json()["error"])

        # no or wrong service token -> refused with the shared error format
        refused = await client.post("/v1/executions", json=_request(), headers={"Authorization": "Bearer wrong"})
        assert refused.status_code in (401, 403) and "error" in refused.json()

        query = PathQueryRequest(request_id=uuid.uuid4(), child_id=uuid.uuid4(), query=os.environ.get(
            "CONTRACT_QUERY", "progress"), params={}).model_dump(mode="json")
        answered = await client.post("/v1/queries", json=query, headers=auth)
        assert answered.status_code in (200, 404), answered.text
        if answered.status_code == 200:
            assert str(PathQueryResponse.model_validate(answered.json()).request_id) == query["request_id"]
        else:
            assert {"code", "message"} <= set(answered.json()["error"])

        event = SessionLifecycleEvent(event_id=uuid.uuid4(), event="session.created", session_id=uuid.uuid4(),
                                      child_id=uuid.uuid4(), occurred_at=datetime.now(timezone.utc))
        sent = await client.post("/v1/session-events", json=event.model_dump(mode="json"), headers=auth)
        assert sent.status_code in (200, 202)


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_mock_path_services_keep_the_contract(path, mode):
    mock = create_mock_path(path, token="t0ken", mode=mode)
    await check_path_service(httpx.ASGITransport(app=mock), "http://mock", "t0ken")


@pytest.mark.parametrize("path", PATHS)
async def test_live_path_service(path):
    n = path[-1]
    url, token = os.environ.get(f"CONTRACT_PATH_{n}_URL"), os.environ.get(f"CONTRACT_PATH_{n}_TOKEN", "")
    if not url:
        pytest.skip(f"CONTRACT_PATH_{n}_URL not set (no live {path} service to check)")
    await check_path_service(httpx.AsyncHTTPTransport(), url, token)
