"""A mock Path service that follows the shared contract (contracts/path-service.openapi.yaml).

Used by the tests (in-process) and by Docker Compose (as path-1, path-2, path-3).
It has no educational logic: it only shows the contract working.

Environment (Docker):
  MOCK_PATH_NAME       path_1 | path_2 | path_3
  MOCK_SERVICE_TOKEN   the Bearer token the Central Backend must send
  MOCK_MODE            sync (completes at once) | async (accepted, then completes after N polls)
  MOCK_POLLS           polls before an async execution completes (default 1)
"""

import os
import uuid
from dataclasses import dataclass, field

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse


@dataclass
class MockState:
    executions: dict = field(default_factory=dict)  # execution_id -> record
    by_request: dict = field(default_factory=dict)  # request_id -> execution_id
    events: list = field(default_factory=list)  # received session events
    execute_calls: int = 0
    fail_next: int = 0  # answer 503 to the next N execute calls


def _error(status: int, code: str, message: str, request_id: str | None = None):
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message, "details": None, "request_id": request_id}},
    )


def create_mock_path(
    path_name: str, token: str = "", mode: str = "sync", polls_until_complete: int = 1
) -> FastAPI:
    app = FastAPI(title=f"Mock {path_name} service")
    state = MockState()
    app.state.mock = state

    def authorised(authorization: str | None) -> bool:
        return not token or authorization == f"Bearer {token}"

    def result_for(record: dict) -> dict:
        if record.get("step_only"):  # an intermediate step: output for the app, nothing to report
            return {"output": {"saved": True}}
        return {
            "kind": "activity_summary",
            "summary": {"outcome": "completed", "challenge_id": record["challenge_id"], "mock": True},
            "progress": [{"objective": f"{path_name}.demo_objective", "level": "developing", "score": 0.5}],
            "output": {"message": "Well done!", "child_name": record.get("child_name")},
        }

    def view(record: dict) -> dict:
        done = record["status"] == "completed"
        return {
            "request_id": record["request_id"],
            "execution_id": record["execution_id"],
            "status": record["status"],
            "result": result_for(record) if done else None,
            "error": None,
        }

    @app.delete("/v1/children/{child_id}", status_code=204)
    async def erase(child_id: str, authorization: str | None = Header(None)):
        if not authorised(authorization):
            return _error(401, "UNAUTHORIZED", "Invalid token")
        state.events[:] = [e for e in state.events if e.get("child_id") != child_id]
        for key, row in list(state.executions.items()):
            if row["child_id"] == child_id:
                state.by_request.pop(row["request_id"], None)
                del state.executions[key]

    @app.get("/health")
    async def health():
        return {"status": "ok", "path": path_name}

    @app.post("/v1/executions")
    async def execute(request: Request, authorization: str | None = Header(None)):
        body = await request.json()
        if not authorised(authorization):
            return _error(401, "UNAUTHORIZED", "Service token missing or wrong.", body.get("request_id"))
        if path_name == "path_3":
            return _error(422, "UNSUPPORTED_OPERATION", "Read-only service.")
        state.execute_calls += 1
        if state.fail_next > 0:
            state.fail_next -= 1
            return _error(503, "PATH_SERVICE_UNAVAILABLE", "Temporarily unavailable.", body.get("request_id"))
        for key in ("request_id", "child_id", "session_id"):
            if key not in body:
                return _error(422, "INVALID_REQUEST", f"{key} is required", body.get("request_id"))
        if body.get("input", {}).get("force_failure"):
            return JSONResponse(
                {
                    "request_id": body["request_id"],
                    "execution_id": str(uuid.uuid4()),
                    "status": "failed",
                    "result": None,
                    "error": {"code": "PROCESSING_FAILED", "message": "Mock failure"},
                }
            )
        existing = state.by_request.get(body["request_id"])  # idempotency: same request_id, same execution
        if existing:
            return JSONResponse(view(state.executions[existing]), status_code=200)
        record = {
            "child_id": body["child_id"],
            "request_id": body["request_id"],
            "execution_id": str(uuid.uuid4()),
            "challenge_id": body.get("challenge_id"),
            "child_name": (body.get("child_profile") or {}).get("display_name"),
            "step_only": bool(body.get("input", {}).get("step_only")),
            "status": "completed" if mode == "sync" else "accepted",
            "polls": 0,
        }
        state.executions[record["execution_id"]] = record
        state.by_request[record["request_id"]] = record["execution_id"]
        return JSONResponse(view(record), status_code=200 if mode == "sync" else 202)

    @app.get("/v1/executions/{execution_id}")
    async def get_execution(execution_id: str, authorization: str | None = Header(None)):
        if not authorised(authorization):
            return _error(401, "UNAUTHORIZED", "Service token missing or wrong.")
        record = state.executions.get(execution_id)
        if record is None:
            return _error(404, "NOT_FOUND", "Execution not found.")
        if record["status"] in ("accepted", "processing"):
            record["polls"] += 1
            record["status"] = "completed" if record["polls"] >= polls_until_complete else "processing"
        return view(record)

    @app.post("/v1/queries")
    async def query(request: Request, authorization: str | None = Header(None)):
        body = await request.json()
        if not authorised(authorization):
            return _error(401, "UNAUTHORIZED", "Service token missing or wrong.", body.get("request_id"))
        if body.get("query") == "missing":
            return _error(404, "NOT_FOUND", "That was not found.", body.get("request_id"))
        return {
            "request_id": body["request_id"],
            "result": {
                "query": body.get("query"),
                "params": body.get("params", {}),
                "child_name": (body.get("child_profile") or {}).get("display_name"),
                "mock": True,
            },
        }

    @app.post("/v1/session-events", status_code=202)
    async def session_event(request: Request, authorization: str | None = Header(None)):
        if not authorised(authorization):
            return _error(401, "UNAUTHORIZED", "Service token missing or wrong.")
        if path_name != "path_3":
            state.events.append(await request.json())
        return {"received": True}

    return app


app = create_mock_path(
    os.environ.get("MOCK_PATH_NAME", "path_1"),
    token=os.environ.get("MOCK_SERVICE_TOKEN", ""),
    mode=os.environ.get("MOCK_MODE", "sync"),
    polls_until_complete=int(os.environ.get("MOCK_POLLS", "1")),
)
