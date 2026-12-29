"""The Alembic migrations build exactly the schema the models describe."""
import asyncio
import sqlite3
import uuid
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine

from app.database.base import Base

ROOT = Path(__file__).resolve().parents[2]


def alembic_config(url: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.attributes["database_url"] = url
    cfg.attributes["skip_logging"] = True
    return cfg


async def _diff_and_tables(url: str):
    engine = create_async_engine(url)
    async with engine.connect() as conn:
        def check(sync_conn):
            ctx = MigrationContext.configure(sync_conn, opts={"compare_type": True})
            return compare_metadata(ctx, Base.metadata), set(inspect(sync_conn).get_table_names())
        result = await conn.run_sync(check)
    await engine.dispose()
    return result


def run_upgrade_check_downgrade(url: str) -> None:
    cfg = alembic_config(url)
    command.upgrade(cfg, "head")
    diff, tables = asyncio.run(_diff_and_tables(url))
    assert diff == [], f"models and migrations differ: {diff}"
    assert {"users", "children", "child_guardians", "challenges", "activity_sessions", "executions",
            "results", "progress_records", "refresh_tokens"} <= tables
    command.downgrade(cfg, "base")
    _, tables = asyncio.run(_diff_and_tables(url))
    assert tables <= {"alembic_version"}


def test_migrations_on_sqlite(tmp_path):
    run_upgrade_check_downgrade(f"sqlite+aiosqlite:///{(tmp_path / 'migrate.db').as_posix()}")


def test_existing_child_keeps_profile_on_recommendations_upgrade(tmp_path):
    database = tmp_path / "existing.db"
    cfg = alembic_config(f"sqlite+aiosqlite:///{database.as_posix()}")
    command.upgrade(cfg, "0002")
    child_id = uuid.uuid4().hex
    with sqlite3.connect(database) as db:
        db.execute(
            "INSERT INTO children (id, display_name, profile) VALUES (?, ?, ?)",
            (child_id, "Existing child", '{"fixture": true}'),
        )
    command.upgrade(cfg, "head")
    with sqlite3.connect(database) as db:
        child = db.execute(
            "SELECT display_name, profile, age_years FROM children WHERE id=?", (child_id,),
        ).fetchone()
        assert child == ("Existing child", '{"fixture": true}', None)
