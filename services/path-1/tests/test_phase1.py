from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


def uid():
    return str(uuid4())


def start_body():
    return dict(request_id=uid(), session_id=uid(), child_id=uid(), metadata={},
                input={"action": "start_assessment", "skill_id": "SK1"})


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("BERRI_SERVICE_TOKEN", "test-token")
    monkeypatch.setenv("PATH1_DATABASE", str(tmp_path / "test.sqlite3"))
    with TestClient(create_app(), headers={"Authorization": "Bearer test-token"}) as c:
        yield c


def test_config(monkeypatch):
    monkeypatch.setenv("BERRI_SERVICE_TOKEN", "")
    with pytest.raises(RuntimeError):
        create_app()


def test_auth_and_trace(client):
    client.headers.clear()
    assert client.get("/health").status_code == 200
    headers = {"X-Request-ID": uid(), "X-Correlation-ID": uid()}
    for path, methods in client.app.openapi()["paths"].items():
        if path == "/health":
            continue
        path = path.replace("{child_id}", uid()).replace("{execution_id}", uid())
        for method in methods:
            r = client.request(method, path, headers=headers)
            assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHORIZED"
            assert all(r.headers[k] == v for k, v in headers.items())
    assert client.post("/v1/executions", json=start_body(),
                       headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_replay_resume_and_erase(client):
    path = "/v1/executions"
    body = start_body()
    first = client.post(path, json=body).json()
    assert client.post(path, json=body).json() == first
    assert client.post(path, json={**body, "metadata": {"changed": True}}).status_code == 409
    poll = f"{path}/{first['execution_id']}"
    assert client.get(poll).json() == first
    output = first["result"]["output"]
    assert len(output["questions"]) == 6 and output["current_question_index"] == 0
    assert not output["answers"] and not output["skipped_questions"]
    resumed = client.post(path, json={**body, "request_id": uid(), "session_id": uid()})
    assert resumed.json()["result"]["output"] == output
    query = dict(request_id=uid(), child_id=body["child_id"], query="assessment",
                 params={"assessment_id": output["id"]})
    assert client.post("/v1/queries", json=query).json()["result"] == output
    other = start_body()
    assert client.post("/v1/queries", json={**query, "child_id": other["child_id"]}).status_code == 404
    other_id = client.post(path, json=other).json()["execution_id"]
    for _ in range(2):
        assert client.delete("/v1/children/" + body["child_id"]).status_code == 204
    assert client.get(poll).status_code == 404
    assert client.post("/v1/queries", json=query).status_code == 404
    assert client.get(f"{path}/{other_id}").status_code == 200


def test_no_fake_scoring_or_input_echo(client):
    body = start_body()
    body["input"] = {"action": "save_answer", "text": "PRIVATE_VALUE"}
    r = client.post("/v1/executions", json=body)
    assert r.status_code == 422 and "PRIVATE_VALUE" not in r.text
    assert r.json()["error"]["code"] == "INVALID_INPUT"


def test_skills(client):
    from app.modules.assessments.initial_quiz import load_quiz

    body = dict(request_id=uid(), child_id=uid(), query="skills", params={})
    skills = client.post("/v1/queries", json=body).json()["result"]
    assert [s["id"] for s in skills] == ["SK1", "SK2"]
    for skill in skills:
        req = start_body()
        req["input"]["skill_id"] = skill["id"]
        output = client.post("/v1/executions", json=req).json()["result"]["output"]
        assert output["skill"]["id"] == skill["id"]
        assert output["questions"] == [
            {"id": q["question_id"], "story": q["story"], "question": q["assessment_question"]}
            for q in load_quiz(skill["id"])
        ]


def test_missing_quiz_fails_without_fallback(client, tmp_path, monkeypatch):
    from app.modules.assessments import assets
    monkeypatch.setattr(assets, "CONFIG", tmp_path)
    r = client.post("/v1/executions", json=start_body())
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "ASSETS_UNAVAILABLE"


def test_future_session_event(client):
    body = dict(event_id=uid(), session_id=uid(), child_id=uid(),
                occurred_at="2026-12-22T10:00:00Z", event="session.future")
    for _ in range(2):
        assert client.post("/v1/session-events", json=body).status_code == 202
