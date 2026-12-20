"""Child profiles and the parent-child relationship."""
import uuid

from tests.conftest import assert_error


async def test_child_crud(api):
    parent = await api.register()
    child = await parent.add_child("  Yara  ")
    assert child["display_name"] == "Yara" and child["relationship"] == "owner"
    uuid.UUID(child["id"])

    assert [c["id"] for c in (await parent.get("/api/v1/children")).json()] == [child["id"]]
    r = await parent.patch(f"/api/v1/children/{child['id']}", json={"display_name": "Yari", "profile": {"age_band": "9-10"}})
    assert r.status_code == 200 and r.json()["display_name"] == "Yari" and r.json()["profile"] == {"age_band": "9-10"}
    assert (await parent.delete(f"/api/v1/children/{child['id']}")).status_code == 204
    assert_error(await parent.get(f"/api/v1/children/{child['id']}"), 404, "NOT_FOUND")


async def test_validation(api):
    parent = await api.register()
    assert_error(await parent.post("/api/v1/children", json={"display_name": "   "}), 422, "INVALID_REQUEST")
    assert_error(await parent.post("/api/v1/children", json={"display_name": "x" * 31}), 422, "INVALID_REQUEST")
    assert_error(await parent.post("/api/v1/children", json={"display_name": "A", "profile": {"x": "y" * 3000}}),
                 422, "INVALID_REQUEST")


async def test_parents_only_see_their_own_children(api):
    mum, dad = await api.register(), await api.register()
    child = await mum.add_child()
    cid = child["id"]
    assert (await dad.get("/api/v1/children")).json() == []
    for method, url, body in [
        ("GET", f"/api/v1/children/{cid}", None),
        ("PATCH", f"/api/v1/children/{cid}", {"display_name": "Hacked"}),
        ("DELETE", f"/api/v1/children/{cid}", None),
        ("GET", f"/api/v1/children/{cid}/results", None),
        ("GET", f"/api/v1/children/{cid}/progress", None),
        ("GET", f"/api/v1/children/{cid}/sessions", None),
    ]:
        r = await dad.request(method, url, json=body) if body else await dad.request(method, url)
        assert_error(r, 404, "NOT_FOUND")  # same answer as a child that does not exist
    assert_error(await dad.post("/api/v1/sessions", json={"child_id": cid, "path": "path_2"}), 404, "NOT_FOUND")
    assert (await mum.get(f"/api/v1/children/{cid}")).json()["display_name"] == "Yara"


async def test_guardian_can_view_but_not_edit(api):
    from app.database.models import ChildGuardian
    mum, gran = await api.register(), await api.register()
    child = await mum.add_child()
    gran_id = (await gran.get("/api/v1/users/me")).json()["id"]
    async with api.app.state.sessionmaker() as db:
        db.add(ChildGuardian(child_id=uuid.UUID(child["id"]), user_id=uuid.UUID(gran_id), relationship="guardian"))
        await db.commit()
    r = await gran.get(f"/api/v1/children/{child['id']}")
    assert r.status_code == 200 and r.json()["relationship"] == "guardian"
    assert_error(await gran.patch(f"/api/v1/children/{child['id']}", json={"display_name": "X"}), 403, "FORBIDDEN")
    assert_error(await gran.delete(f"/api/v1/children/{child['id']}"), 403, "FORBIDDEN")
