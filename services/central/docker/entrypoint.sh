#!/bin/sh
# Central Backend container start: migrate, seed the catalog, serve.
set -e

alembic upgrade head
if [ "${SEED_CHALLENGES:-true}" = "true" ]; then
  python -m app.cli seed-challenges "${SEED_FILE:-seed/challenges.json}"
fi
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}"
