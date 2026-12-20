"""Activity sessions and lifecycle notifications to the Paths."""
from datetime import timedelta

from tests.conftest import assert_error


async def test_create_and_resume(api, mock_paths):
    parent = await api.register()
    child = await parent.add_child()
    first = await parent.start_session(child["id"], "path_2", "p2.river", expect=(201,))
    assert first["status"] == "active" and first["resumed"] is False
    again = await parent.start_session(child["id"], "path_2", expect=(200,))
    assert again["id"] == first["id"] and again["resumed"] is True  # temporary disconnect: same session_id

    events = [e["event"] for e in mock_paths["path_2"].state.mock.events]
    assert events == ["session.created", "session.resumed"]
    assert all(e["session_id"] == first["id"] for e in mock_paths["path_2"].state.mock.events)
    stored = (await parent.get(f"/api/v1/sessions/{first['id']}")).json()
    assert stored["last_lifecycle_event"] == "session.resumed" and stored["lifecycle_delivered"] is True


async def test_returning_later_starts_a_new_session(api, mock_paths):
    from app.database.models import ActivitySession
    parent = await api.register()
    child = await parent.add_child()
    old = await parent.start_session(child["id"], "path_2")
    async with api.app.state.sessionmaker() as db:  # pretend the child left an hour ago
        s = await db.get(ActivitySession, __import__("uuid").UUID(old["id"]))
        s.last_activity_at = s.last_activity_at - timedelta(hours=1)
        await db.commit()
    new = await parent.start_session(child["id"], "path_2", expect=(201,))
    assert new["id"] != old["id"]
    assert (await parent.get(f"/api/v1/sessions/{old['id']}")).json()["status"] == "expired"
    assert [e["event"] for e in mock_paths["path_2"].state.mock.events][-2:] == ["session.expired", "session.created"]


async def test_different_challenge_replaces_active_session(api):
    parent = await api.register()
    child = await parent.add_child()
    a = await parent.start_session(child["id"], "path_2", "p2.river")
    b = await parent.start_session(child["id"], "path_2", "p2.kite", expect=(201,))
    assert a["id"] != b["id"]
    assert (await parent.get(f"/api/v1/sessions/{a['id']}")).json()["status"] == "cancelled"
    # one active session per Path; other Paths are independent
    c = await parent.start_session(child["id"], "path_1", expect=(201,))
    assert (await parent.get(f"/api/v1/sessions/{b['id']}")).json()["status"] == "active"
    listed = (await parent.get(f"/api/v1/children/{child['id']}/sessions", params={"status": "active"})).json()
    assert {s["id"] for s in listed["items"]} == {b["id"], c["id"]}


async def test_complete_cancel_and_heartbeat(api, mock_paths):
    parent = await api.register()
    child = await parent.add_child()
    s = await parent.start_session(child["id"], "path_1")
    r = await parent.patch(f"/api/v1/sessions/{s['id']}", json={"metadata": {"device": "tablet"}})
    assert r.json()["status"] == "active" and r.json()["metadata"] == {"device": "tablet"}
    r = await parent.patch(f"/api/v1/sessions/{s['id']}", json={"status": "completed"})
    assert r.json()["status"] == "completed" and r.json()["ended_at"]
    assert_error(await parent.patch(f"/api/v1/sessions/{s['id']}", json={"status": "cancelled"}), 409, "CONFLICT")
    assert mock_paths["path_1"].state.mock.events[-1]["event"] == "session.completed"
    assert_error(await parent.patch(f"/api/v1/sessions/{s['id']}", json={"status": "expired"}), 422, "INVALID_REQUEST")


async def test_session_rules(api):
    parent = await api.register()
    child = await parent.add_child()
    # Path 3 is not deployed
    assert_error(await parent.post("/api/v1/sessions", json={"child_id": child["id"], "path": "path_3"}),
                 503, "PATH_SERVICE_UNAVAILABLE")
    # challenge from another Path
    assert_error(await parent.post("/api/v1/sessions", json={"child_id": child["id"], "path": "path_1",
                                                              "challenge_id": "p2.river"}), 422, "INVALID_REQUEST")
    assert_error(await parent.post("/api/v1/sessions", json={"child_id": child["id"], "path": "path_2",
                                                              "challenge_id": "nope"}), 422, "INVALID_REQUEST")


async def test_lifecycle_failure_does_not_block_the_app(api, mock_paths):
    parent = await api.register()
    child = await parent.add_child()

    # this Path stops accepting session events (its endpoint now answers 404)
    mock_paths["path_2"].router.routes[:] = [r for r in mock_paths["path_2"].router.routes
                                             if getattr(r, "path", "") != "/v1/session-events"]
    s = await parent.start_session(child["id"], "path_2", expect=(201,))
    stored = (await parent.get(f"/api/v1/sessions/{s['id']}")).json()
    assert stored["status"] == "active"
    assert stored["last_lifecycle_event"] == "session.created" and stored["lifecycle_delivered"] is False
