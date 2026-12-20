# Assumptions and open questions

Handoff section 15: "If an important product requirement is missing, document the assumption and
request clarification." Every choice below is a **default that can be changed by configuration or a
small, local code change**. None of them changes a Path's internal design. Each needs confirmation
from the Integration Lead or the Path teams.

## Waiting on the open items in Addendum 01 (section 11)

| # | Open item | What the Central Backend does now | Where to change it |
|---|---|---|---|
| 1 | Path 3 name and function | Wired like the other Paths as `path_3`, display name "Path 3". Not configured = sessions answer `PATH_SERVICE_UNAVAILABLE`. | `app/integrations/path_3_client.py`, `PATH_3_BASE_URL` |
| 2 | Service token format, expiry, rotation, provisioning | One static Bearer token per Path from environment variables. Rotation = change the env var on both sides and restart. | `PATH_N_SERVICE_TOKEN`; `base_client.py` if signed tokens are chosen |
| 3 | File storage (provider, formats, sizes, retention) | Not implemented. No files pass through the Central Backend; request bodies are capped at 1 MiB. Signed-URL upload endpoints will be added once the provider is chosen. | new `storage` module |
| 4 | Shared parent-dashboard progress schema | Proposal: `GET /children/{id}/progress` (per Path: counts + latest level per objective). Paths report progress as `result.progress[]` items `{objective, level, score, details}`. | `app/schemas/result.py`, `app/schemas/execution.py` |
| 5 | Polling interval, timeouts, retries | Connect 3 s, read 15 s, 2 retries with backoff (0.3 s, 0.6 s). The app decides how often to poll `GET /executions/{id}`; the Central Backend calls the Path only while unfinished. | `.env` (`PATH_*`) |
| 6 | Progress pushed by the Path or pulled by the Central Backend | **Pull**: results are read from the execution response (sync) or on poll (async). No inbound endpoint for Paths yet. A push endpoint (`POST /internal/v1/executions/{id}/result`, authenticated with the Path's token) can be added without changing the app API. | `app/modules/executions` |
| 7 | Integration Lead | Unknown: contract changes are proposed in `contracts/path-service.openapi.yaml` and need sign-off. | – |

## Contract v0.2: additions that need Path team sign-off

The mobile app needs more from a Path than the handoff's request/response body, so
`contracts/path-service.openapi.yaml` is now **v0.2.0-draft**. Each addition is optional for a Path
that does not need it, and none changes how a Path works inside.

| Addition | Why | What a Path does |
|---|---|---|
| `POST /v1/queries {request_id, child_id, child_profile, query, params}` → `{request_id, result}` | Read-only screens (quiz questions, a story, the current drawing challenge, a parent report) need Path data that is not an activity step and must not be stored centrally. The app calls `POST /api/v1/children/{id}/paths/{path}/queries`; Central checks the parent's access and passes the call on. | Answers named queries. 404 = unknown query or item; 409 = conflict; other 4xx are refused requests. |
| `result.output` (any JSON) | What the app shows after a step (next question, feedback on a drawing). | Optional. Passed to the app and **never stored** by Central; re-fetched from the Path on a later `GET`. |
| `result.summary` may be `null` | Small steps (saving one answer, turning a page) are not milestones. Addendum 01 says Central stores summaries only. | Send a summary only for a milestone; Central stores a Result only then. |
| `child_profile {display_name, profile}` in executions and queries | Path 1 stories use the child's name. | Use it; do not keep a copy you cannot refresh (it is sent on every call). |
| A failed step's `error.code` | Central reports `PROCESSING_FAILED` and keeps the Path's own code in `error.details.path_error_code`, so apps can react to it (e.g. `blank_drawing`). | Use stable, lowercase codes and a message written for the child or parent. |

**Stand-in Paths.** Until the Path teams deliver their services, `path-standins/app/path_service.py` (in the
prototype folder) runs the prototype's Path 1 (quiz, stories) and Path 2 (drawing) code behind this
contract, one process per Path with its own database. Its actions and queries are listed at the top of
that file; the real Paths will define their own.

## Other assumptions made while building

1. **Path service endpoints.** The handoff fixes the request/response body but not the URLs. Proposed:
   `POST /v1/executions`, `GET /v1/executions/{id}`, `POST /v1/queries`, `POST /v1/session-events`, `GET /health`
   (`contracts/path-service.openapi.yaml`). The Path teams' own OpenAPI files take precedence.
2. **Session lifecycle events** are `session.created | resumed | completed | cancelled | expired`, sent
   best-effort after the response, with the client's limited retries. No durable outbox yet: an event
   that fails is recorded (`lifecycle_delivered=false`) but not redelivered later.
3. **Resume window**: an active session idle for up to 30 minutes is resumed; after that it is
   expired and a new session starts. Starting a different challenge in the same Path cancels the old
   session.
4. **Execution `result` shape**: `{kind, summary|null, progress[], output}`; any extra fields are kept inside the
   stored summary under `extra`. A `completed` execution whose `result` does not fit is marked `failed`
   with `PATH_INVALID_RESPONSE`.
5. **Initial challenge catalog** is copied from the prototype: one Path 1 challenge per skill
   (`p1.<skill>`), the six Path 2 drawing challenges (`p2.<scene>`). Ids and `path_metadata` must be
   confirmed with each Path.
6. **Child profile data** is limited to a display name plus a free `profile` object (≤ 2 KB) for fields
   the Paths need once their specifications say which. No birth date, surname or photo.
7. **Roles**: `parent` and `admin` only. Children do not log in (the parent hands the device over).
   Admins manage the catalog and have no access to child data.
8. **Guardians**: the data model supports a second parent (`guardian`), but there is no endpoint to invite
   one yet; that needs a product decision (invitation flow, consent).
9. **Deleting a child** removes the Central records. Telling the Paths to delete their data needs the
   central privacy policy (Addendum 01, section 4) and a contract operation for it.
10. **Admins** are created from the command line only (`python -m app.cli create-admin`).
11. **Access tokens** live 15 minutes; refresh tokens 30 days with rotation. There is no "forgot
    password" flow yet (it needs an email provider).

## Not built yet (deliberately)

- Object storage and signed URLs (waiting on item 3).
- A push endpoint for Path progress (waiting on item 6).
- A durable outbox for lifecycle events.
- Rate limiting on login (add at the reverse proxy, or in-app once deployment is chosen).
- Real Path services: the app runs against the stand-in Paths described above.
