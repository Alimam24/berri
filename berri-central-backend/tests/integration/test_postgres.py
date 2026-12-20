"""Database integration tests on a real PostgreSQL.

Skipped unless BERRI_TEST_POSTGRES_URL points to an EMPTY, disposable database, e.g.
  BERRI_TEST_POSTGRES_URL=postgresql+asyncpg://berri:berri@localhost:5432/berri_test
With Docker:  docker compose up -d db  (then create the berri_test database; see README).
"""

import os
import uuid

import httpx
import pytest

from app.main import create_app
from mock_services.path_service import create_mock_path
from tests.conftest import Api, make_settings
from tests.integration.test_migrations import (
    alembic_config,
    run_upgrade_check_downgrade,
)

URL = os.environ.get("BERRI_TEST_POSTGRES_URL")
pytestmark = [pytest.mark.postgres, pytest.mark.skipif(not URL, reason="BERRI_TEST_POSTGRES_URL not set")]


def test_migrations_on_postgres():
    run_upgrade_check_downgrade(URL)


async def test_full_flow_on_postgres(tmp_path):
    from alembic import command

    cfg = alembic_config(URL)
    await __import__("asyncio").to_thread(command.upgrade, cfg, "head")
    try:
        mocks = {"path_2": create_mock_path("path_2", token="path-2-token")}
        settings = make_settings(tmp_path, database_url=URL)
        app = create_app(settings, path_transports={"path_2": httpx.ASGITransport(app=mocks["path_2"])})
        async with app.router.lifespan_context(app):
            from pathlib import Path

            from app.modules.challenges.service import seed_from_file

            async with app.state.sessionmaker() as db:
                await seed_from_file(db, Path(__file__).resolve().parents[2] / "seed" / "prototype.json")
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
                parent = await Api(client, app).register(f"pg-{uuid.uuid4().hex[:6]}@example.com")
                child = await parent.add_child()
                session = await parent.start_session(child["id"], "path_2", "p2.river")
                # JSONB, UUID and the partial unique index behave on PostgreSQL
                again = await parent.start_session(child["id"], "path_2", expect=(200,))
                assert again["id"] == session["id"]
                ex = await parent.post(
                    f"/api/v1/sessions/{session['id']}/executions", json={"input": {"k": [1, 2]}}
                )
                assert ex.status_code == 201 and ex.json()["status"] == "completed"
                progress = (await parent.get(f"/api/v1/children/{child['id']}/progress")).json()
                assert next(p for p in progress["paths"] if p["path"] == "path_2")["activities_completed"] == 1
    finally:
        await __import__("asyncio").to_thread(command.downgrade, cfg, "base")


async def test_progress_concurrency_on_postgres(make_api, tmp_path, monkeypatch):
    import asyncio
    from alembic import command
    from tests.integration.test_v1 import test_profile_and_reconciliation

    cfg = alembic_config(URL)
    await asyncio.to_thread(command.upgrade, cfg, "head")
    try:

        async def factory(**settings):
            return await make_api(database_url=URL, **settings)

        await test_profile_and_reconciliation(factory, tmp_path, monkeypatch)
    finally:
        await asyncio.to_thread(command.downgrade, cfg, "base")
