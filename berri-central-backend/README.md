# Berri Central Backend

The platform backend for Berri: one API for the mobile app, and the orchestration layer for the
three independent Path services. It owns accounts, children, the challenge catalog, sessions,
executions, results and progress. It contains **no Path logic**: Paths are separate services reached
over HTTP.

Built to the *Central Backend Development Handoff* and *Integration Decisions Addendum 01*.

| Document | What is in it |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, auth, sessions, orchestration, errors |
| [docs/ERD.md](docs/ERD.md) | Database diagram and constraints |
| [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md) | Open items, the defaults chosen, and what still needs sign-off |
| [contracts/path-service.openapi.yaml](contracts/path-service.openapi.yaml) | The contract every Path service implements (draft) |
| [docs/openapi.json](docs/openapi.json) | The Central API (also live at `/docs` and `/openapi.json`) |

**Stack:** Python 3.12 (3.11+), FastAPI, Pydantic v2, PostgreSQL, SQLAlchemy 2 (async), Alembic,
HTTPX, PyJWT, pwdlib (Argon2), Pytest, Docker Compose.

---

## Run it with Docker (recommended)

You need Docker Desktop.

```sh
cp .env.example .env              # then edit: set POSTGRES_PASSWORD, JWT_SECRET and the three PATH_N_SERVICE_TOKEN
docker compose up --build
```

- Central API docs: http://localhost:8100/docs
- Health: http://localhost:8100/api/v1/health
- `path-1`, `path-2`, `path-3` are **mock** Path services (Path 2 behaves asynchronously, like a slow AI
  step). When a Path team publishes its image, replace that service in `docker-compose.yml`; the Central
  Backend needs no change.

On start, the container runs the migrations and loads the challenge catalog from `seed/challenges.json`.

Create an administrator (to manage challenges):

```sh
docker compose exec central python -m app.cli create-admin admin@example.com
```

## Run it on this computer with the mobile app (no Docker, no PostgreSQL)

From the project folder above this one, run `1-setup.bat` once, then `2-start.bat` each time. That:

- writes `.env` with new secrets and a SQLite database (`python -m app.cli local-env`), migrates it and loads the challenges;
- starts the stand-in Path 1 and Path 2 services from the prototype (`path-standins/app/path_service.py`) on ports 8001 and 8002, reachable from this computer only;
- starts this backend on port 8000 and the Expo app, which talks only to this backend.

## Run it without Docker

You need Python 3.11+ and a PostgreSQL 14+ server.

```sh
python -m venv .venv
.venv\Scripts\activate                 # Mac/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                    # set DATABASE_URL, JWT_SECRET, PATH_N_BASE_URL / tokens
alembic upgrade head
python -m app.cli seed-challenges
uvicorn app.main:app --reload --port 8100
```

To try it with the mock Paths, start them in three more terminals:

```sh
set MOCK_PATH_NAME=path_1& set MOCK_SERVICE_TOKEN=change-me-path-1& uvicorn mock_services.path_service:app --port 8001
set MOCK_PATH_NAME=path_2& set MOCK_SERVICE_TOKEN=change-me-path-2& uvicorn mock_services.path_service:app --port 8002
```

(On Mac/Linux: `MOCK_PATH_NAME=path_1 MOCK_SERVICE_TOKEN=... uvicorn ...`.)

## Tests

```sh
pytest                      # everything; needs no database server and no Path service
pytest tests/unit           # modules on their own
pytest tests/integration    # API, database, mock Paths, end-to-end lifecycle, migrations
pytest tests/contract       # the written contract, the Central models and the mock Paths agree
```

| Handoff test requirement | Where |
|---|---|
| Unit tests for each module | `tests/unit/` |
| API tests | `tests/integration/test_*.py` |
| Database integration tests | `test_migrations.py` (SQLite), `test_postgres.py` (PostgreSQL) |
| Mock Path service tests | `test_executions.py`, `test_sessions.py` |
| Contract tests against the Path specifications | `tests/contract/test_path_contract.py` |
| End-to-end child activity lifecycle | `test_lifecycle_e2e.py` |
| Authentication and authorization | `test_auth.py`, `test_children.py` |
| Timeout and service failure | `tests/unit/test_path_client.py`, `test_executions.py` |

Two groups are skipped unless you point them at real services:

```sh
# PostgreSQL (an EMPTY, throwaway database; the test migrates it up and back down)
set BERRI_TEST_POSTGRES_URL=postgresql+asyncpg://berri:PASSWORD@localhost:5432/berri_test
pytest -m postgres

# a real Path service, to check it keeps the contract
set CONTRACT_PATH_2_URL=http://localhost:8002
set CONTRACT_PATH_2_TOKEN=change-me-path-2
pytest tests/contract
```

With Docker running, create the test database once:
`docker compose exec db createdb -U berri berri_test`.

## API at a glance (`/api/v1`)

| Group | Endpoints |
|---|---|
| Authentication | `POST /auth/register` · `POST /auth/login` · `POST /auth/refresh` · `POST /auth/logout` |
| Users | `GET /users/me` · `PATCH /users/me` |
| Children | `POST /children` · `GET /children` · `GET/PATCH/DELETE /children/{id}` · `GET /children/{id}/sessions` |
| Challenges | `GET /challenges` · `GET /challenges/{id}` · `POST /challenges` (admin) · `PATCH /challenges/{id}` (admin) |
| Sessions | `POST /sessions` (start or resume) · `GET /sessions/{id}` · `PATCH /sessions/{id}` (complete, cancel, heartbeat) |
| Executions | `POST /sessions/{id}/executions` · `GET /executions/{id}` |
| Path queries | `POST /children/{id}/paths/{path}/queries` (read-only Path data, e.g. a quiz or story) |
| Results & progress | `GET /children/{id}/results` · `GET /children/{id}/progress` · `GET /results/{id}` |
| System | `GET /health` (public) · `GET /paths` (which Paths are up) |

Calls need `Authorization: Bearer <access_token>` from login. In `/docs`, click **Authorize** and paste it.

A child's activity, from the app's side:

1. `POST /sessions {child_id, path, challenge_id}` → a session (201 new, 200 resumed).
2. `POST /sessions/{id}/executions {request_id, input}` → an execution. Keep the `request_id` and send
   the same one when retrying after a network error; it will not run twice.
3. If the status is `accepted` or `processing`, poll `GET /executions/{id}` until `completed` or `failed`.
4. `PATCH /sessions/{id} {status: "completed"}` when the activity ends.
5. The parent dashboard reads `GET /children/{id}/progress` and `/results`.

## Configuration

All settings come from environment variables; see [.env.example](.env.example). Nothing is hardcoded
per environment. In production: put HTTPS in front, set `ENVIRONMENT=production` (the app then refuses
to start with the default `JWT_SECRET`), and keep secrets in a secrets manager.

## Project layout

```
app/
  main.py                 app factory, middleware, lifespan
  cli.py                  create-admin · seed-challenges · export-openapi
  core/                   config, security, exceptions (error format), logging, request ids
  api/v1/endpoints/       HTTP layer only
  modules/                auth, users, children, challenges, sessions, executions, results, progress, paths
  integrations/           base_client.py + path_1/2/3_client.py + registry (HTTP only, no Path code)
  database/               base, session, models/
  schemas/                shared contract (execution.py), common error/page shapes, results
migrations/               Alembic (0001_initial_schema)
mock_services/            a contract-following mock Path service
contracts/                path-service.openapi.yaml (draft contract for the Path teams)
seed/                     initial challenge catalog
tests/                    unit · integration · contract
docker/, Dockerfile, docker-compose.yml, .env.example
```
