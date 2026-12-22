"""Every error uses {"error": {code, message, details, request_id}}; no stack traces or echoed input."""
import uuid

from tests.conftest import assert_error


async def test_unknown_route(api):
    assert_error(await api.get("/api/v1/nothing-here"), 404, "NOT_FOUND")


async def test_validation_error_lists_fields_but_not_values(api):
    r = await api.post("/api/v1/auth/register", json={"email": "not-an-email", "password": "secret-value-xyz"})
    err = assert_error(r, 422, "INVALID_REQUEST")
    assert any(d["field"].endswith("email") for d in err["details"])
    assert "secret-value-xyz" not in r.text and "not-an-email" not in r.text


async def test_missing_token(api):
    assert_error(await api.get("/api/v1/children"), 401, "UNAUTHORIZED")


async def test_request_too_large(make_api):
    api = await make_api(max_request_body_bytes=200)
    r = await api.post("/api/v1/auth/register", content=b"x" * 500, headers={"content-type": "application/json"})
    assert_error(r, 413, "REQUEST_TOO_LARGE")


async def test_request_and_correlation_ids_are_returned(api):
    rid, cid = str(uuid.uuid4()), str(uuid.uuid4())
    r = await api.get("/api/v1/health", headers={"X-Request-ID": rid, "X-Correlation-ID": cid})
    assert r.status_code == 200
    assert r.headers["x-request-id"] == rid and r.headers["x-correlation-id"] == cid
    # invalid incoming ids are replaced, never reflected
    r = await api.get("/api/v1/health", headers={"X-Request-ID": "<script>"})
    uuid.UUID(r.headers["x-request-id"])


async def test_unexpected_errors_hide_internals(api):
    @api.app.get("/boom")
    async def boom():
        raise RuntimeError("secret internal detail")

    r = await api.get("/boom")
    err = assert_error(r, 500, "INTERNAL_ERROR")
    assert "secret internal detail" not in r.text and "Traceback" not in r.text
