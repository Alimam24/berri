from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from app import create_app

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("BERRI_SERVICE_TOKEN", "test-token")
    monkeypatch.setenv("RECOMMENDER_TARGET_SCORE", "80")
    with TestClient(create_app(), headers={"Authorization": "Bearer test-token"}) as http:
        yield http


def query(client, scores, age=10, excluded=(), **params):
    body = dict(request_id=str(uuid4()), child_id=str(uuid4()), query="recommend_activities",
                child_profile={"age_years": age},
                params={"skill_scores": scores, "excluded_activity_ids": list(excluded), **params})
    return client.post("/v1/queries", json=body, headers={"X-Request-ID": body["request_id"]})


@pytest.mark.parametrize(("scores", "age", "status"), [
    ({}, 10, "insufficient_assessment_data"),
    ({"perspective_taking": 80, "shared_goal": 100}, 10, "no_positive_gaps"),
    ({"perspective_taking": 0}, None, "missing_age"),
    ({"perspective_taking": 0}, 8, "no_matching_activities"),
    ({"perspective_taking": 0}, 13, "no_matching_activities"),
])
def test_empty_states(client, scores, age, status):
    answer = query(client, scores, age).raise_for_status().json()["result"]
    assert answer["status"] == status
    assert answer["recommendations"] == []


@pytest.mark.parametrize("scores", [
    {"unknown": 10}, {"perspective_taking": -1}, {"perspective_taking": 101},
    {"perspective_taking": "0"}, {"perspective_taking": False},
])
def test_invalid_scores(client, scores):
    assert query(client, scores).status_code == 422


def test_partial_zero_determinism_diversity_and_exclusions(client):
    scores = {"perspective_taking": 0, "shared_goal": 33.333, "accepting_differences": 80}
    first = query(client, scores, 9).raise_for_status().json()["result"]
    assert first == query(client, dict(reversed(list(scores.items()))), 12).raise_for_status().json()["result"]
    assert first["skill_gaps"]["perspective_taking"] == 1
    items = first["recommendations"]
    assert len(items) == 5 and first["status"] == "ok"
    assert items == sorted(items, key=lambda a: (-a["score"], a["activity_id"]))
    assert all(0 < item["score"] <= 1 and
               set(item["targeted_skills"]) <= {"perspective_taking", "shared_goal"} for item in items)
    assert any(item["score"] != round(item["score"], 4) for item in items)
    assert len({item["details"]["category"] for item in items}) >= 2
    excluded = [items[0]["activity_id"]]
    result = query(client, scores, excluded=excluded).raise_for_status().json()["result"]
    assert not set(excluded) & {item["activity_id"] for item in result["recommendations"]}
    result = query(client, scores, excluded=[f"ACT{i:03}" for i in range(1, 100)], top_k=20).json()["result"]
    assert len(result["recommendations"]) <= 1
    assert query(client, scores, excluded=[f"ACT{i:03}" for i in range(1, 101)]).json()["result"]["status"] == (
        "no_matching_activities"
    )


def test_protocol_and_openapi(client):
    rid, cid, child = (str(uuid4()) for _ in range(3))
    assert client.get("/health", headers={"Authorization": ""}).json() == {"status": "ok", "path": "path_3"}
    denied = client.post("/v1/queries", headers={"Authorization": "Bearer wrong"}, json={})
    assert denied.status_code == 401
    assert denied.json()["error"]["request_id"] == denied.headers["X-Request-ID"]
    unsupported = client.post("/v1/executions", headers={"X-Request-ID": rid, "X-Correlation-ID": cid}, json={})
    assert unsupported.status_code == 422 and unsupported.json()["error"]["code"] == "UNSUPPORTED_OPERATION"
    assert unsupported.headers["X-Request-ID"] == rid and unsupported.headers["X-Correlation-ID"] == cid
    assert client.get("/v1/executions/" + rid).status_code == 404
    assert client.post("/v1/session-events", json={
        "event_id": rid, "session_id": cid, "child_id": child, "event": "session.future",
        "occurred_at": "2026-01-01T00:00:00Z",
    }).status_code == 202
    assert client.delete("/v1/children/" + child).status_code == 204
    assert client.delete("/v1/children/" + child).status_code == 204
    assert query(client, {"shared_goal": 30}, age=True).status_code == 422
    assert query(client, {"shared_goal": 30}, top_k=21).status_code == 422
    path_spec = yaml.safe_load((ROOT / "contracts/path-3.openapi.yaml").read_bytes())
    runtime = client.get("/openapi.json").json()
    assert path_spec["paths"].keys() == runtime["paths"].keys()
    shared = yaml.safe_load((ROOT.parent / "central/contracts/path-service.openapi.yaml").read_bytes())
    schemas = {"components": shared["components"]}
    Draft202012Validator({**schemas, "$ref": "#/components/schemas/Recommendations"}).validate(
        query(client, {"shared_goal": 20}).raise_for_status().json()["result"]
    )
