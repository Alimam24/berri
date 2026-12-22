"""Shared test setup.

The app runs in-process against a fresh SQLite database per test. Path services are the mock
services from mock_services/, wired in through in-process HTTP transports, so no network and
no real Path is needed. Path 3 is left unconfigured on purpose (it does not exist yet).
"""
import uuid

import httpx
import pytest
import pytest_asyncio

from app.core.config import Settings
from app.database.base import Base
from app.main import create_app
from mock_services.path_service import create_mock_path

PASSWORD = "berries-123"


def make_settings(tmp_path, **overrides) -> Settings:
    values = dict(
        _env_file=None,
        environment="test",
        log_level="WARNING",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}",
        jwt_secret="test-secret-that-is-long-enough-for-hs256",
        path_1_base_url="http://path-1.test",
        path_2_base_url="http://path-2.test",
        path_1_service_token="path-1-token",
        path_2_service_token="path-2-token",
        path_retry_backoff_seconds=0,
    )
    values.update(overrides)
    return Settings(**values)


class Api:
    """A logged-in (or anonymous) caller with small helpers."""

    def __init__(self, client: httpx.AsyncClient, app):
        self.client = client
        self.app = app
        self.headers: dict = {}
        self.tokens: dict = {}

    async def request(self, method, url, **kw):
        headers = {**self.headers, **kw.pop("headers", {})}
        return await self.client.request(method, url, headers=headers, **kw)

    async def get(self, url, **kw):
        return await self.request("GET", url, **kw)

    async def post(self, url, **kw):
        return await self.request("POST", url, **kw)

    async def patch(self, url, **kw):
        return await self.request("PATCH", url, **kw)

    async def delete(self, url, **kw):
        return await self.request("DELETE", url, **kw)

    def as_(self, tokens: dict) -> "Api":
        other = Api(self.client, self.app)
        other.tokens = tokens
        other.headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        return other

    async def register(self, email: str | None = None) -> "Api":
        email = email or f"parent-{uuid.uuid4().hex[:8]}@example.com"
        r = await self.client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
        assert r.status_code == 201, r.text
        return self.as_(r.json())

    async def admin(self) -> "Api":
        from app.modules.users.service import create_user
        email = f"admin-{uuid.uuid4().hex[:8]}@example.com"
        async with self.app.state.sessionmaker() as db:
            await create_user(db, email, PASSWORD, role="admin")
        r = await self.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text
        return self.as_(r.json())

    async def add_child(self, name="Yara") -> dict:
        r = await self.post("/api/v1/children", json={"display_name": name})
        assert r.status_code == 201, r.text
        return r.json()

    async def start_session(self, child_id, path="path_2", challenge_id=None, expect=(201, 200)) -> dict:
        body = {"child_id": str(child_id), "path": path}
        if challenge_id:
            body["challenge_id"] = challenge_id
        r = await self.post("/api/v1/sessions", json=body)
        assert r.status_code in expect, r.text
        return r.json()


@pytest.fixture
def mock_paths():
    return {
        "path_1": create_mock_path("path_1", token="path-1-token", mode="sync"),
        "path_2": create_mock_path("path_2", token="path-2-token", mode="sync"),
    }


@pytest_asyncio.fixture
async def make_api(tmp_path, mock_paths):
    """make_api(**setting_overrides) -> anonymous Api with seeded challenges."""
    stack = []

    async def factory(**overrides) -> Api:
        settings = make_settings(tmp_path, **overrides)
        transports = {name: httpx.ASGITransport(app=mock) for name, mock in mock_paths.items()}
        app = create_app(settings, path_transports=transports)
        lifespan = app.router.lifespan_context(app)
        await lifespan.__aenter__()
        stack.append(lifespan)
        async with app.state.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        from pathlib import Path

        from app.modules.challenges.service import seed_from_file
        async with app.state.sessionmaker() as db:
            await seed_from_file(db, Path(__file__).resolve().parent.parent / "seed" / "prototype.json")
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                   base_url="http://central.test")
        stack.append(client)
        return Api(client, app)

    yield factory
    for item in reversed(stack):
        if isinstance(item, httpx.AsyncClient):
            await item.aclose()
        else:
            await item.__aexit__(None, None, None)


@pytest_asyncio.fixture
async def api(make_api) -> Api:
    return await make_api()


def assert_error(response: httpx.Response, status: int, code: str) -> dict:
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}, body
    err = body["error"]
    assert err["code"] == code, err
    assert set(err) == {"code", "message", "details", "request_id"}
    assert err["request_id"] == response.headers["x-request-id"]
    return err
