"""Contract 0.2: read-only Path queries, execution output, steps that store nothing."""
import uuid

from tests.conftest import assert_error


async def test_query_is_forwarded_with_child_profile(api):
    parent = await api.register()
    child = await parent.add_child("Lina")
    r = await parent.post(f"/api/v1/children/{child['id']}/paths/path_1/queries",
                          json={"query": "report", "params": {"assessment_id": 7}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["path"] == "path_1" and body["query"] == "report"
    assert body["result"]["params"] == {"assessment_id": 7} and body["result"]["child_name"] == "Lina"


async def test_query_rules(api):
    parent, other = await api.register(), await api.register()
    child = await parent.add_child()
    url = f"/api/v1/children/{child['id']}/paths"
    assert_error(await other.post(f"{url}/path_1/queries", json={"query": "report"}), 404, "NOT_FOUND")
    err = assert_error(await parent.post(f"{url}/path_1/queries", json={"query": "missing"}), 404, "NOT_FOUND")
    assert err["message"] == "That was not found."  # the Path's own message is passed on
    assert_error(await parent.post(f"{url}/path_3/queries", json={"query": "x"}), 503, "PATH_SERVICE_UNAVAILABLE")
    assert_error(await parent.post(f"{url}/path_1/queries", json={"query": "Bad Name"}), 422, "INVALID_REQUEST")


async def test_bad_service_token_is_not_shown_to_the_app(make_api):
    api = await make_api(path_1_service_token="wrong-token")
    parent = await api.register()
    child = await parent.add_child()
    err = assert_error(await parent.post(f"/api/v1/children/{child['id']}/paths/path_1/queries",
                                         json={"query": "report"}), 503, "PATH_SERVICE_UNAVAILABLE")
    assert "token" not in err["message"].lower()


async def test_output_is_returned_but_not_stored(api):
    parent = await api.register()
    child = await parent.add_child("Omar")
    session = await parent.start_session(child["id"], "path_2", "p2.river")
    body = {"request_id": str(uuid.uuid4()), "input": {}}
    r = await parent.post(f"/api/v1/sessions/{session['id']}/executions", json=body)
    assert r.json()["output"] == {"message": "Well done!", "child_name": "Omar"}
    # a retry after a network error gets the output again (fetched from the Path)
    again = await parent.post(f"/api/v1/sessions/{session['id']}/executions", json=body)
    assert again.status_code == 200 and again.json()["output"]["message"] == "Well done!"
    stored = (await parent.get(f"/api/v1/results/{r.json()['result_id']}")).json()
    assert "message" not in str(stored["summary"])


async def test_steps_without_summary_store_no_result(api):
    parent = await api.register()
    child = await parent.add_child()
    session = await parent.start_session(child["id"], "path_1", "p1.cooperation")
    r = await parent.post(f"/api/v1/sessions/{session['id']}/executions", json={"input": {"step_only": True}})
    assert r.status_code == 201 and r.json()["status"] == "completed"
    assert r.json()["output"] == {"saved": True} and r.json()["result_id"] is None
    assert (await parent.get(f"/api/v1/children/{child['id']}/results")).json()["total"] == 0
