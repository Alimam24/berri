"""Central challenge catalog."""
from tests.conftest import assert_error


async def test_catalog_is_seeded_and_filtered_by_path(api):
    parent = await api.register()
    items = (await parent.get("/api/v1/challenges")).json()
    assert {c["path"] for c in items} == {"path_1", "path_2"}
    p2 = (await parent.get("/api/v1/challenges", params={"path": "path_2"})).json()
    assert [c["id"] for c in p2] == ["p2.river", "p2.kite", "p2.garden", "p2.rain", "p2.ball", "p2.box"]
    assert p2[0]["path_metadata"]["scene"] == "river"  # Path-specific metadata kept as is


async def test_versioning_and_activation(api):
    admin, parent = await api.admin(), await api.register()
    r = await admin.patch("/api/v1/challenges/p2.river", json={"sort_order": 9})
    assert r.json()["version"] == 1  # ordering is not a content change
    r = await admin.patch("/api/v1/challenges/p2.river", json={"title": "River crossing 2"})
    assert r.json()["version"] == 2
    r = await admin.patch("/api/v1/challenges/p2.river", json={"path_metadata": {"scene": "river", "v": 2}})
    assert r.json()["version"] == 3

    await admin.patch("/api/v1/challenges/p2.kite", json={"is_active": False})
    ids = [c["id"] for c in (await parent.get("/api/v1/challenges")).json()]
    assert "p2.kite" not in ids
    assert_error(await parent.get("/api/v1/challenges/p2.kite"), 404, "NOT_FOUND")
    assert (await admin.get("/api/v1/challenges/p2.kite")).status_code == 200
    # parents cannot ask for inactive ones
    ids = [c["id"] for c in (await parent.get("/api/v1/challenges", params={"include_inactive": True})).json()]
    assert "p2.kite" not in ids


async def test_create_rules(api):
    admin = await api.admin()
    assert_error(await admin.post("/api/v1/challenges", json={"id": "p2.river", "path": "path_2", "title": "Dup"}),
                 409, "CONFLICT")
    assert_error(await admin.post("/api/v1/challenges", json={"id": "Bad Id!", "path": "path_2", "title": "x"}),
                 422, "INVALID_REQUEST")
    assert_error(await admin.post("/api/v1/challenges", json={"id": "x1", "path": "path_9", "title": "x"}),
                 422, "INVALID_REQUEST")
