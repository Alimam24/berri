# Berri Central Backend: architecture

This document is for the Central Backend developer, the Path teams and the Integration Lead.
It describes what the Central Backend owns, how it talks to the Path services, and why.

## System overview

```mermaid
flowchart LR
    app["Mobile app<br/>(Expo)"] -- "HTTPS · /api/v1 · parent JWT" --> central

    subgraph platform["Central Backend (this repository)"]
        central["FastAPI app<br/>auth · children · challenges<br/>sessions · executions · results · progress"]
        clients["Path clients<br/>(one per Path)"]
        central --> clients
    end

    central --> db[("PostgreSQL<br/>berri_central")]

    clients -- "Bearer service token<br/>X-Request-ID · X-Correlation-ID" --> p1["Path 1 service<br/>stories & skills"]
    clients --> p2["Path 2 service<br/>problem solving"]
    clients --> p3["Path 3 service<br/>Personalized recommendations"]

    p1 --> p1db[("Path 1 data")]
    p2 --> p2db[("Path 2 data")]
    p3 --> p3db[("Path 3 data")]
```

- The **mobile app talks only to the Central Backend**, through one versioned API (`/api/v1`).
- The **Central Backend talks to each Path only over HTTP**, through its own client. It never imports
  Path code and never reads a Path's database; Paths never read the Central database.
- The Central Backend contains **no Path-specific AI or business logic**. It validates, forwards, tracks
  and records. What a Path does with `input`, and what it puts in `result`, is the Path's business.

## What the Central Backend owns

| Module (`app/modules/`) | Responsibility |
|---|---|
| `auth` | Registration, login, refresh-token rotation, logout |
| `users` | User and parent profiles, password change, roles (`parent`, `admin`) |
| `children` | Child profiles and parent–child relationships (`owner`, `guardian`) |
| `challenges` | Central catalog: common ids, Path mapping, activation, versioning, Path-specific metadata |
| `sessions` | Platform activity sessions and their lifecycle; lifecycle notifications to Paths |
| `executions` | Orchestration: dispatch to the right Path, idempotency, status tracking, polling |
| `results` | Unified activity summaries (Level 1 reporting only) |
| `progress` | Cross-Path progress history and the per-child progress view |
| `paths` | Which Paths are configured and reachable |

Code layout: `app/api/v1/endpoints` (HTTP only) → `app/modules/*/service.py` (logic) → `app/database/models` (tables).
Path communication lives only in `app/integrations/`.

## Authentication and authorization

| Who | How |
|---|---|
| Parent / admin → Central | Email + password (Argon2id hashes, via `pwdlib`). Login returns a short-lived **JWT access token** (15 min, HS256, OAuth 2.0 Bearer) and an opaque **refresh token** (30 days). Refresh tokens are stored only as SHA-256 hashes and **rotate on every use**; re-using an old one revokes that whole login. Changing the password revokes every login. |
| Central → Path | One **Bearer service token per Path** (Addendum 01, section 2), from environment variables. Never sent to the app. Paths do not implement parent or child login. |

Authorization:

- **Ownership**: a user reaches a child only through a `child_guardians` row. Sessions, executions,
  results and progress are checked through their child. Anything not yours answers **404**, exactly like
  something that does not exist, so ids cannot be probed.
- **Permissions**: `owner` can read, update, delete and run activities; `guardian` can read and run
  activities (reserved for sharing a child between parents; no endpoint creates guardians yet).
- **Roles**: only `admin` can create or change challenges. Admins are created with
  `python -m app.cli create-admin`; there is no public admin sign-up. Admins get no access to child data.

## Version 1 service boundaries

Only Paths 1 and 2 have sessions. Path 3 accepts recommendation queries from Central. Guardian authorization precedes the profile read. The latest valid scored observation per registered skill wins by recorded time then immutable progress ID. Nulls, metrics, unmapped skills and Path 3 cannot change proficiency. The profile includes unassessed skills. Central sends only measured scores and top_k and validates the ranked response.

Deletion commits an owner-scoped pending record before contacting configured and previously used services. Pending children disappear from guardian access. Each confirmed service leaves the retry set. Central cascades after all confirmations and retains minimal status for a limited time. DELETE returns 202 while pending and 204 on completion or authorized replay.

Session events enter the outbox inside the state transaction. The worker retries delivery and polls unfinished executions independently of mobile. Finalizers lock the execution row and store status, summary and progress together. Unique execution and objective pairs protect progress without a summary. Replays of recorded work remain available after session closure.

## Sessions

```mermaid
stateDiagram-v2
    [*] --> active: POST /sessions (session.created)
    active --> active: POST /sessions again within the resume window (session.resumed)<br/>PATCH without status (heartbeat)
    active --> completed: PATCH status=completed
    active --> cancelled: PATCH status=cancelled<br/>or a different challenge is started in the same Path
    active --> expired: idle longer than SESSION_RESUME_WINDOW_MINUTES, next start
    completed --> [*]
    cancelled --> [*]
    expired --> [*]
```

- At most **one active session per child and Path** (a partial unique index enforces it, even under races).
- A temporary disconnect reuses the same `session_id`. Coming back later creates a new session; progress
  is kept, because progress belongs to the child and objective, not to a session.
- Every lifecycle change is sent to the Path (`POST /v1/session-events`) **after** the response, so a
  slow Path never delays the app. The outcome is stored on the session (`lifecycle_delivered`).

## Executions and orchestration

```mermaid
sequenceDiagram
    participant App
    participant Central
    participant DB as Central DB
    participant Path

    App->>Central: POST /sessions/{id}/executions {request_id, input}
    Central->>DB: find execution by request_id
    alt same request_id seen before
        Central-->>App: 200 existing execution (no second run)
    else new request
        Central->>DB: insert execution (accepted)
        Central->>Path: POST /v1/executions (service token, X-Request-ID, X-Correlation-ID)
        alt synchronous Path
            Path-->>Central: status=completed, result
            Central->>DB: store result summary + progress
        else asynchronous Path
            Path-->>Central: 202 status=accepted, execution_id
        end
        Central-->>App: 201 execution
    end
    App->>Central: GET /executions/{id} (poll)
    Central->>Path: GET /v1/executions/{path_execution_id} (refresh or retrieve output)
    Path-->>Central: processing / completed / failed
    Central-->>App: execution (+ result when completed)
```

Rules:

- **Identifiers**: `request_id` (one logical request; the idempotency key, also sent as `X-Request-ID`),
  `execution_id` (the Central record; the Path keeps its own id too), `correlation_id` (the app's whole
  operation, propagated on every Path call and in every log line), `session_id`, `child_id`. All UUIDs.
- **Idempotency**: same `request_id` + same payload → the existing execution. Same `request_id` with a
  different payload → `409 CONFLICT`. If an earlier attempt never reached the Path, a retry with the same
  `request_id` dispatches again; Paths must de-duplicate by `request_id`, so this is safe.
- **Failures**: limited retries with backoff for connection errors, timeouts and 429/502/503/504 only.
  Final failures map to `PATH_SERVICE_UNAVAILABLE` (503), `PATH_SERVICE_TIMEOUT` (504),
  `PATH_REQUEST_REJECTED` (422), `PROCESSING_FAILED` (502) or `PATH_INVALID_RESPONSE` (502).
  The execution is marked `failed` and the error says whether a retry makes sense.
- **Isolation**: each Path has its own client, connection pool, timeouts and credentials. A Path that is
  down or not deployed makes only that Path's activities fail; everything else keeps working.
- **Privacy**: the child's `input` is forwarded but **not stored** by the Central Backend (only a hash for
  idempotency checks). Results store summaries only (Addendum 01, section 5).

## Results and progress

When an execution completes, the Path's `result` is read as `{kind, summary, progress[]}`
(see `contracts/path-service.openapi.yaml`):

- `summary` → one row in `results` (Path-specific shape, stored as JSON).
- each `progress` item → one row in `progress_records` (objective, level, score, details).

`GET /children/{id}/progress` returns, per Path: completed activities, sessions started, last activity,
and the latest level per objective with its history count. This is the Central proposal for the
shared parent-dashboard structure, which is still open.

## Errors and logging

Every error, from the Central Backend and from every Path, uses one format:

```json
{"error": {"code": "PATH_SERVICE_UNAVAILABLE", "message": "...", "details": null, "request_id": "uuid"}}
```

| Situation | HTTP | code |
|---|---|---|
| Invalid request / validation | 422 (400) | `INVALID_REQUEST` |
| Not logged in / expired token | 401 | `UNAUTHORIZED` |
| Logged in but not allowed | 403 | `FORBIDDEN` |
| Missing (or not yours) | 404 | `NOT_FOUND` |
| Conflict (state, duplicate) | 409 | `CONFLICT` |
| Body over the limit | 413 | `REQUEST_TOO_LARGE` |
| Path down / not deployed | 503 | `PATH_SERVICE_UNAVAILABLE` |
| Path timed out | 504 | `PATH_SERVICE_TIMEOUT` |
| Path refused the request | 422 | `PATH_REQUEST_REJECTED` |
| Path failed or sent unreadable data | 502 | `PROCESSING_FAILED`, `PATH_INVALID_RESPONSE` |
| Anything unexpected | 500 | `INTERNAL_ERROR` (no stack trace, no exception text) |

Validation errors list the failing fields, never the submitted values. Logs are JSON lines with
`request_id` and `correlation_id`; they contain ids, routes, status codes and timings, never bodies,
names, answers, drawings or tokens.

## Deployment

- One Docker image; `docker-compose.yml` runs PostgreSQL, the Central Backend and a reconciliation worker and three configured Path images.
- Container start: `alembic upgrade head` → seed the challenge catalog → `uvicorn`.
- Use HTTPS in front of the Central Backend in every deployed environment (a reverse proxy or the
  platform's load balancer). Set `JWT_SECRET`, `POSTGRES_PASSWORD` and the Path tokens from a secrets
  manager or environment variables; the app refuses to start in production with the default JWT secret.
- No Kubernetes, message broker or service mesh (Handoff section 3).
