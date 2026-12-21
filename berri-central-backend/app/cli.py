"""Admin commands.

python -m app.cli create-admin <email>          (asks for the password)
python -m app.cli seed-challenges [file]        (default: seed/challenges.json)
python -m app.cli export-openapi [file]         (default: docs/openapi.json)
python -m app.cli local-env                     (writes .env for running on this computer with SQLite)
"""

import argparse
import asyncio
import getpass
import json
import os
import sys
from pathlib import Path

from dotenv import dotenv_values

from .core.config import get_settings
from .database.session import make_engine, make_sessionmaker

ROOT = Path(__file__).resolve().parent.parent


async def _with_db(fn):
    settings = get_settings()
    engine = make_engine(settings.database_url)
    try:
        async with make_sessionmaker(engine)() as db:
            return await fn(db)
    finally:
        await engine.dispose()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser("create-admin")
    admin.add_argument("email")
    seed = sub.add_parser("seed-challenges")
    seed.add_argument(
        "file",
        nargs="?",
        default=str(
            ROOT / os.getenv("SEED_FILE", dotenv_values(ROOT / ".env").get("SEED_FILE", "seed/challenges.json"))
        ),
    )
    export = sub.add_parser("export-openapi")
    export.add_argument("file", nargs="?", default=str(ROOT / "docs" / "openapi.json"))
    sub.add_parser("local-env")
    args = parser.parse_args(argv)

    if args.command == "create-admin":
        from .modules.users.service import create_user

        password = getpass.getpass("Password (at least 8 characters): ")
        user = asyncio.run(_with_db(lambda db: create_user(db, args.email, password, role="admin")))
        print(f"Created admin {user.email}")
    elif args.command == "seed-challenges":
        from .modules.challenges.service import seed_from_file

        created, updated = asyncio.run(_with_db(lambda db: seed_from_file(db, Path(args.file))))
        print(f"Challenges: {created} created, {updated} updated")
    elif args.command == "export-openapi":
        from .main import create_app

        spec = create_app().openapi()
        Path(args.file).parent.mkdir(parents=True, exist_ok=True)
        Path(args.file).write_text(json.dumps(spec, indent=2), encoding="utf-8")
        print(f"Wrote {args.file}")
    elif args.command == "local-env":
        target = ROOT / ".env"
        if target.exists():
            print(f"{target} already exists; left unchanged")
            return 0
        import secrets

        target.write_text(
            LOCAL_ENV.format(
                jwt=secrets.token_urlsafe(48),
                t1=secrets.token_urlsafe(32),
                t2=secrets.token_urlsafe(32),
                t3=secrets.token_urlsafe(32),
            ),
            encoding="utf-8",
        )
        print(f"Wrote {target}")
    return 0


# Local development without Docker or PostgreSQL. The Path URLs are the stand-in services from
# the prototype (path-standins/app/path_service.py), started by 2-start.bat.
LOCAL_ENV = """ENVIRONMENT=development
SEED_FILE=seed/prototype.json
DATABASE_URL=sqlite+aiosqlite:///./central.db
JWT_SECRET={jwt}
PATH_1_BASE_URL=http://127.0.0.1:8001
PATH_2_BASE_URL=http://127.0.0.1:8002
PATH_3_BASE_URL=
PATH_1_SERVICE_TOKEN={t1}
PATH_2_SERVICE_TOKEN={t2}
PATH_3_SERVICE_TOKEN={t3}
"""


if __name__ == "__main__":
    sys.exit(main())
