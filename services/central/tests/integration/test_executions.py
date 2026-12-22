"""Path orchestration through the API, against the mock Path services."""
import uuid

import pytest

from mock_services.path_service import create_mock_path
from tests.conftest import assert_error


async def setup(api, path="path_2", challenge="p2.river"):
    parent = await api.register()
    child = await parent.add_child()
    session = await parent.start_session(child["id"], path, challenge)
    return parent, child, session


async def test_sync_execution_stores_result_and_progress(api, mock_paths):
    parent, child, session = await setup(api)
    r = await parent.post(f"/api/v1/sessions/{session['id']}/executions", json={"input": {"strokes": [[[1, 2]]]}})
    assert r.status_code == 201, r.text
    ex = r.json()
    assert ex["status"] == "completed" and ex["challenge_id"] == "p2.river"
    assert ex["result"]["outcome"] == "completed" and ex["result_id"]

    results = (await parent.get(f"/api/v1/children/{child['id']}/results")).json()
    assert results["total"] == 1 and results["items"][0]["execution_id"] == ex["id"]
    one = await parent.get(f"/api/v1/results/{ex['result_id']}")
    assert one.json()["path"] == "path_2"

    progress = (await parent.get(f"/api/v1/children/{child['id']}/progress")).json()
    p2 = next(p for p in progress["paths"] if p["path"] == "path_2")
    assert p2["activities_completed"] == 1 and p2["sessions_started"] == 1
    assert p2["objectives"][0]["objective"] == "path_2.demo_objective" and p2["objectives"][0]["level"] == "developing"

    # what the Path received: the shared contract, with the child's input forwarded as is
    sent = next(iter(mock_paths["path_2"].state.mock.executions.values()))
    assert sent["request_id"] == ex["request_id"]


async def test_same_request_id_is_not_run_twice(api, mock_paths):
    parent, _, session = await setup(api)
    body = {"request_id": str(uuid.uuid4()), "input": {"answer": 1}}
    first = await parent.post(f"/api/v1/sessions/{session['id']}/executions", json=body)
    again = await parent.post(f"/api/v1/sessions/{session['id']}/executions", json=body)
    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["id"] == again.json()["id"]
    assert mock_paths["path_2"].state.mock.execute_calls == 1

    changed = {**body, "input": {"answer": 2}}
    assert_error(await parent.post(f"/api/v1/sessions/{session['id']}/executions", json=changed), 409, "CONFLICT")


async def test_async_path_is_polled_until_complete(make_api, mock_paths):
    mock_paths["path_2"] = create_mock_path("path_2", token="path-2-token", mode="async", polls_until_complete=2)
    api = await make_api()
    parent, child, session = await setup(api)
    r = await parent.post(f"/api/v1/sessions/{session['id']}/executions", json={})
    assert r.status_code == 201 and r.json()["status"] == "accepted" and r.json()["result"] is None
    ex_id = r.json()["id"]
    assert (await parent.get(f"/api/v1/executions/{ex_id}")).json()["status"] == "processing"
    done = (await parent.get(f"/api/v1/executions/{ex_id}")).json()
    assert done["status"] == "completed" and done["result"]["outcome"] == "completed" and done["completed_at"]
    # completed: no more calls to the Path, result stored once
    assert (await parent.get(f"/api/v1/executions/{ex_id}")).json()["result_id"] == done["result_id"]
    assert (await parent.get(f"/api/v1/children/{child['id']}/results")).json()["total"] == 1


async def test_transient_path_failure_is_retried(api, mock_paths):
    parent, _, session = await setup(api)
    mock_paths["path_2"].state.mock.fail_next = 2  # two 503s, then OK (limit is 2 retries)
    r = await parent.post(f"/api/v1/sessions/{session['id']}/executions", json={})
    assert r.status_code == 201 and r.json()["status"] == "completed"
    assert mock_paths["path_2"].state.mock.execute_calls == 3


async def test_path_down_fails_cleanly_and_can_be_retried(api, mock_paths):
    parent, _, session = await setup(api)
    mock_paths["path_2"].state.mock.fail_next = 10
    body = {"request_id": str(uuid.uuid4()), "input": {}}
    r = await parent.post(f"/api/v1/sessions/{session['id']}/executions", json=body)
    err = assert_error(r, 503, "PATH_SERVICE_UNAVAILABLE")
    assert err["details"]["retryable"] is True and err["details"]["request_id"] == body["request_id"]
    failed = (await parent.get(f"/api/v1/executions/{err['details']['execution_id']}")).json()
    assert failed["status"] == "failed" and failed["error"]["code"] == "PATH_SERVICE_UNAVAILABLE"

    mock_paths["path_2"].state.mock.fail_next = 0  # Path is back: retrying the same request works
    r = await parent.post(f"/api/v1/sessions/{session['id']}/executions", json=body)
    assert r.status_code == 200 and r.json()["status"] == "completed"
    assert r.json()["id"] == err["details"]["execution_id"]


async def test_one_path_down_does_not_affect_another(api, mock_paths):
    parent = await api.register()
    child = await parent.add_child()
    s1 = await parent.start_session(child["id"], "path_1")
    s2 = await parent.start_session(child["id"], "path_2")
    mock_paths["path_2"].state.mock.fail_next = 10
    assert_error(await parent.post(f"/api/v1/sessions/{s2['id']}/executions", json={}), 503, "PATH_SERVICE_UNAVAILABLE")
    r = await parent.post(f"/api/v1/sessions/{s1['id']}/executions", json={})
    assert r.status_code == 201 and r.json()["status"] == "completed"
    statuses = {p["path"]: p["status"] for p in (await parent.get("/api/v1/paths")).json()}
    assert statuses == {"path_1": "ok", "path_2": "ok", "path_3": "not_configured"}


async def test_path_reports_failure(api):
    parent, child, session = await setup(api)
    r = await parent.post(f"/api/v1/sessions/{session['id']}/executions", json={"input": {"force_failure": True}})
    assert r.status_code == 201
    assert r.json()["status"] == "failed" and r.json()["error"]["code"] == "PROCESSING_FAILED"
    assert (await parent.get(f"/api/v1/children/{child['id']}/results")).json()["total"] == 0


async def test_rules(api):
    parent, child, session = await setup(api)
    other = await api.register()
    r = await parent.post(f"/api/v1/sessions/{session['id']}/executions", json={})
    ex_id = r.json()["id"]
    # other parents cannot see or use it
    assert_error(await other.get(f"/api/v1/executions/{ex_id}"), 404, "NOT_FOUND")
    assert_error(await other.get(f"/api/v1/results/{r.json()['result_id']}"), 404, "NOT_FOUND")
    assert_error(await other.post(f"/api/v1/sessions/{session['id']}/executions", json={}), 404, "NOT_FOUND")
    # challenge from another Path
    assert_error(await parent.post(f"/api/v1/sessions/{session['id']}/executions", json={"challenge_id": "p1.cooperation"}),
                 422, "INVALID_REQUEST")
    # ended session
    await parent.patch(f"/api/v1/sessions/{session['id']}", json={"status": "completed"})
    assert_error(await parent.post(f"/api/v1/sessions/{session['id']}/executions", json={}), 409, "CONFLICT")


@pytest.mark.parametrize("bad_result", [{"progress": [{"no_objective": 1}]}, {"summary": "not an object"}])
async def test_unreadable_result_marks_execution_failed(api, mock_paths, bad_result):
    parent, child, session = await setup(api)
    mock = mock_paths["path_2"]
    mock.router.routes[:] = [r for r in mock.router.routes if getattr(r, "path", "") != "/v1/executions"]

    @mock.post("/v1/executions")
    async def bad(body: dict):
        return {"request_id": body["request_id"], "execution_id": "x", "status": "completed", "result": bad_result}

    r = await parent.post(f"/api/v1/sessions/{session['id']}/executions", json={})
    assert r.json()["status"] == "failed" and r.json()["error"]["code"] == "PATH_INVALID_RESPONSE"
    assert (await parent.get(f"/api/v1/children/{child['id']}/results")).json()["total"] == 0
