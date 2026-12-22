"""End-to-end: a parent's whole journey through the platform, across two Paths."""


async def test_child_activity_lifecycle(api, mock_paths):
    # 1. parent signs up and adds a child
    parent = await api.register("family@example.com")
    child = await parent.add_child("Omar")

    # 2. the app reads the catalog and which Paths are available
    challenges = (await parent.get("/api/v1/challenges", params={"path": "path_2"})).json()
    available = {p["path"] for p in (await parent.get("/api/v1/paths")).json() if p["status"] == "ok"}
    assert {"path_1", "path_2"} <= available

    # 3. the child does the first drawing challenge in one session
    session = await parent.start_session(child["id"], "path_2", challenges[0]["id"], expect=(201,))
    ex = (await parent.post(f"/api/v1/sessions/{session['id']}/executions", json={"input": {"strokes": []}})).json()
    assert ex["status"] == "completed"

    # 4. the app drops off and reconnects: same session, nothing is lost
    resumed = await parent.start_session(child["id"], "path_2", expect=(200,))
    assert resumed["id"] == session["id"]
    ex2 = (await parent.post(f"/api/v1/sessions/{session['id']}/executions", json={"input": {"strokes": [[[0, 0]]]}})).json()
    assert ex2["status"] == "completed"
    await parent.patch(f"/api/v1/sessions/{session['id']}", json={"status": "completed"})

    # 5. a story activity in Path 1, independently
    s1 = await parent.start_session(child["id"], "path_1", "p1.cooperation", expect=(201,))
    ex3 = (await parent.post(f"/api/v1/sessions/{s1['id']}/executions", json={"input": {"answer": "We share"}})).json()
    assert ex3["status"] == "completed"
    await parent.patch(f"/api/v1/sessions/{s1['id']}", json={"status": "completed"})

    # 6. the parent dashboard
    progress = (await parent.get(f"/api/v1/children/{child['id']}/progress")).json()
    by_path = {p["path"]: p for p in progress["paths"]}
    assert by_path["path_2"]["activities_completed"] == 2 and by_path["path_2"]["sessions_started"] == 1
    assert by_path["path_2"]["objectives"][0]["history_count"] == 2
    assert by_path["path_1"]["activities_completed"] == 1
    assert by_path["path_3"]["activities_completed"] == 0
    results = (await parent.get(f"/api/v1/children/{child['id']}/results", params={"path": "path_2"})).json()
    assert results["total"] == 2

    # 7. each Path was told about its own session lifecycle only
    p2_events = [e["event"] for e in mock_paths["path_2"].state.mock.events]
    p1_events = [e["event"] for e in mock_paths["path_1"].state.mock.events]
    assert p2_events == ["session.created", "session.resumed", "session.completed"]
    assert p1_events == ["session.created", "session.completed"]

    # 8. deleting the child removes the platform records
    assert (await parent.delete(f"/api/v1/children/{child['id']}")).status_code == 204
    assert (await parent.get(f"/api/v1/executions/{ex['id']}")).status_code == 404
    assert (await parent.get(f"/api/v1/results/{ex['result_id']}")).status_code == 404
