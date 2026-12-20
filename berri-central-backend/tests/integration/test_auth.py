"""Authentication and authorization through the API."""
from tests.conftest import PASSWORD, assert_error


async def test_register_login_and_me(api):
    r = await api.post("/api/v1/auth/register", json={"email": " Mum@Example.com", "password": PASSWORD})
    assert r.status_code == 201
    tokens = r.json()
    assert tokens["token_type"] == "bearer" and tokens["user"]["role"] == "parent"
    assert tokens["user"]["email"] == "mum@example.com"

    r = await api.post("/api/v1/auth/login", json={"email": "MUM@example.com", "password": PASSWORD})
    assert r.status_code == 200
    me = await api.as_(r.json()).get("/api/v1/users/me")
    assert me.json()["email"] == "mum@example.com"


async def test_duplicate_email_and_bad_login(api):
    await api.register("dad@example.com")
    assert_error(await api.post("/api/v1/auth/register", json={"email": "DAD@example.com", "password": PASSWORD}),
                 409, "CONFLICT")
    wrong_pw = await api.post("/api/v1/auth/login", json={"email": "dad@example.com", "password": "nope-nope"})
    no_user = await api.post("/api/v1/auth/login", json={"email": "who@example.com", "password": "nope-nope"})
    assert_error(wrong_pw, 401, "UNAUTHORIZED")
    assert wrong_pw.json()["error"]["message"] == no_user.json()["error"]["message"]  # no account enumeration


async def test_short_password_rejected(api):
    assert_error(await api.post("/api/v1/auth/register", json={"email": "a@example.com", "password": "short"}),
                 422, "INVALID_REQUEST")


async def test_refresh_rotates_and_detects_reuse(api):
    parent = await api.register()
    first = parent.tokens["refresh_token"]
    r = await api.post("/api/v1/auth/refresh", json={"refresh_token": first})
    assert r.status_code == 200
    second = r.json()["refresh_token"]
    assert second != first

    # the old token was rotated out; using it again ends the whole login (token theft protection)
    assert_error(await api.post("/api/v1/auth/refresh", json={"refresh_token": first}), 401, "UNAUTHORIZED")
    assert_error(await api.post("/api/v1/auth/refresh", json={"refresh_token": second}), 401, "UNAUTHORIZED")


async def test_logout_revokes_refresh_token(api):
    parent = await api.register()
    assert (await api.post("/api/v1/auth/logout", json={"refresh_token": parent.tokens["refresh_token"]})).status_code == 204
    assert_error(await api.post("/api/v1/auth/refresh", json={"refresh_token": parent.tokens["refresh_token"]}),
                 401, "UNAUTHORIZED")


async def test_bad_access_tokens(api):
    assert_error(await api.get("/api/v1/users/me", headers={"Authorization": "Bearer not.a.jwt"}), 401, "UNAUTHORIZED")
    assert_error(await api.get("/api/v1/users/me", headers={"Authorization": "Basic abc"}), 401, "UNAUTHORIZED")


async def test_change_password_logs_out_other_devices(api):
    parent = await api.register("pw@example.com")
    r = await parent.patch("/api/v1/users/me", json={"new_password": "new-berries-1"})
    assert_error(r, 422, "INVALID_REQUEST")  # current_password required
    r = await parent.patch("/api/v1/users/me", json={"current_password": "wrong-one", "new_password": "new-berries-1"})
    assert_error(r, 422, "INVALID_REQUEST")
    r = await parent.patch("/api/v1/users/me", json={"current_password": PASSWORD, "new_password": "new-berries-1",
                                                     "display_name": "Sam"})
    assert r.status_code == 200 and r.json()["display_name"] == "Sam"
    assert_error(await api.post("/api/v1/auth/refresh", json={"refresh_token": parent.tokens["refresh_token"]}),
                 401, "UNAUTHORIZED")
    r = await api.post("/api/v1/auth/login", json={"email": "pw@example.com", "password": "new-berries-1"})
    assert r.status_code == 200


async def test_role_based_access(api):
    parent = await api.register()
    admin = await api.admin()
    body = {"id": "p3.sample", "path": "path_3", "title": "Sample"}
    assert_error(await parent.post("/api/v1/challenges", json=body), 403, "FORBIDDEN")
    assert (await admin.post("/api/v1/challenges", json=body)).status_code == 201
