"""Stand-in Path service: exposes this prototype's Path 1 or Path 2 logic through the shared
Path contract (berri-central-backend/contracts/path-service.openapi.yaml, version 0.2).

It lets the mobile app run end to end through the Central Backend until the Path teams deliver
their own services. It adds no new learning logic: it only translates contract calls into the
existing service functions in app/services.

Run one process per Path, each with its own database:
  set BERRI_PATH=path_1& set BERRI_DB=path1.db& set BERRI_SERVICE_TOKEN=...& uvicorn app.path_service:app --port 8001
  set BERRI_PATH=path_2& set BERRI_DB=path2.db& set BERRI_SERVICE_TOKEN=...& uvicorn app.path_service:app --port 8002

Identity: the Central Backend sends the child's UUID and display name. This service keeps its own
local child row for each UUID (table central_children) and never sees parent accounts.
"""
import hmac
import json
import os
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse

from . import db
from .errors import ServiceError
from .services import assessments, challenges, children, stories

PATH = os.environ.get("BERRI_PATH", "path_1")
TOKEN = os.environ.get("BERRI_SERVICE_TOKEN", "")
if PATH not in ("path_1", "path_2"):
    raise RuntimeError("BERRI_PATH must be path_1 or path_2")

BRIDGE_SCHEMA = """
CREATE TABLE IF NOT EXISTS central_children (
    central_id  TEXT PRIMARY KEY,
    child_id    INTEGER NOT NULL REFERENCES children(id) ON DELETE CASCADE
);
-- Every contract execution and its response, for idempotency (same request_id -> same answer)
-- and for GET /v1/executions/{id}.
CREATE TABLE IF NOT EXISTS contract_executions (
    execution_id  TEXT PRIMARY KEY,
    request_id    TEXT NOT NULL UNIQUE,
    response      TEXT NOT NULL,
    created_at    TEXT NOT NULL
);
"""


@asynccontextmanager
async def lifespan(app):
    db.init_db()
    with db.connect() as conn:
        conn.executescript(BRIDGE_SCHEMA)
    yield


app = FastAPI(title=f"Berri {PATH} stand-in service", version="0.2.0", lifespan=lifespan)


# ---------- contract plumbing ----------
def _error(status: int, code: str, message: str, request_id=None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message,
                                                               "details": None, "request_id": request_id}})


def _authorised(authorization: str | None) -> bool:
    if not TOKEN:
        return True  # local development without a token
    return hmac.compare_digest(authorization or "", f"Bearer {TOKEN}")


def _local_child(central_id: str, profile: dict) -> int:
    """This service's child id for a Central child UUID (created on first use, name kept in step)."""
    central_id = str(uuid.UUID(central_id))
    name = ((profile or {}).get("display_name") or "Friend").strip()[:30] or "Friend"
    with db.connect() as conn:
        row = conn.execute("SELECT child_id FROM central_children WHERE central_id = ?", (central_id,)).fetchone()
        if row:
            conn.execute("UPDATE children SET name = ? WHERE id = ? AND name != ?", (name, row["child_id"], name))
            return row["child_id"]
        cur = conn.execute("INSERT INTO children (name, created_at) VALUES (?, ?)", (name, db.now()))
        conn.execute("INSERT INTO central_children (central_id, child_id) VALUES (?, ?)", (central_id, cur.lastrowid))
        return cur.lastrowid


def _own(table: str, row_id, child_id: int, what: str) -> int:
    """Only this child's quizzes and stories can be read or changed."""
    try:
        row_id = int(row_id)
    except (TypeError, ValueError):
        raise ServiceError(404, f"{what} not found", "not_found")
    with db.connect() as conn:
        row = conn.execute(f"SELECT child_id FROM {table} WHERE id = ?", (row_id,)).fetchone()
    if not row or row["child_id"] != child_id:
        raise ServiceError(404, f"{what} not found", "not_found")
    return row_id


# ---------- Path 1: social-emotional skills (quiz + stories) ----------
def p1_start_assessment(child, data):
    return {"output": assessments.start_or_resume(child, str(data.get("skill_id", "")))}


def p1_save_answer(child, data):
    aid = _own("assessments", data.get("assessment_id"), child, "Assessment")
    assessments.save_answer(aid, str(data.get("question_id", "")), str(data.get("text", "")))
    return {"output": {"ok": True}}


def p1_submit_assessment(child, data):
    aid = _own("assessments", data.get("assessment_id"), child, "Assessment")
    report = assessments.submit(aid)
    skill_id = report["skill"]["id"]
    result = {
        "kind": "assessment_summary",
        # Level 1 reporting only: no answers, scores or notes leave this service.
        "summary": {"skill_id": skill_id, "assessment_id": aid, "status": report["status"],
                    "level": report["level"], "has_rubric": report["has_rubric"]},
        "output": {"ok": True},  # the child never sees scores
    }
    if report["level"]:
        result["progress"] = [{"objective": f"skill.{skill_id}", "level": report["level"],
                               "details": {"source": "assessment"}}]
    return result


def p1_new_story(child, data):
    return {"output": stories.create_or_resume(child, str(data.get("skill_id", "")))}


def p1_story_progress(child, data):
    sid = _own("stories", data.get("story_id"), child, "Story")
    return {"output": stories.set_progress(sid, int(data.get("scene", 0)))}


def p1_story_answer(child, data):
    sid = _own("stories", data.get("story_id"), child, "Story")
    story = stories.answer(sid, str(data.get("text", "")))
    return {"kind": "activity_summary",
            "summary": {"activity": "story", "skill_id": story["skill"]["id"], "story_id": sid, "status": "answered"},
            "output": story}


# ---------- Path 2: creative problem solving (drawing challenges) ----------
def p2_submit_drawing(child, data):
    return {"output": challenges.submit(child, str(data.get("challenge_id", "")), data.get("strokes"))}


def p2_complete_challenge(child, data):
    challenge_id = str(data.get("challenge_id", ""))
    done = challenges.complete(child, challenge_id)
    nxt = done["next"]
    finished = nxt["number"] - (0 if nxt["finished"] else 1)
    return {"kind": "activity_summary",
            "summary": {"activity": "drawing_challenge", "challenge_id": challenge_id, "completion": done["kind"]},
            "progress": [{"objective": "problem_solving.challenges", "score": finished / max(nxt["total"], 1),
                          "details": {"done": finished, "total": nxt["total"]}}],
            "output": done}


ACTIONS = {
    "path_1": {"start_assessment": p1_start_assessment, "save_answer": p1_save_answer,
               "submit_assessment": p1_submit_assessment, "new_story": p1_new_story,
               "story_progress": p1_story_progress, "story_answer": p1_story_answer},
    "path_2": {"submit_drawing": p2_submit_drawing, "complete_challenge": p2_complete_challenge},
}


def _q_overview(child, params):
    return {"skills": children.overview(child)["skills"]}


QUERIES = {
    "path_1": {
        "skills": lambda child, p: assessments.list_skills(),
        "overview": _q_overview,
        "assessment": lambda child, p: assessments.child_view(_own("assessments", p.get("assessment_id"), child, "Assessment")),
        "report": lambda child, p: assessments.report(_own("assessments", p.get("assessment_id"), child, "Assessment")),
        "stories": lambda child, p: stories.list_for_child(child),
        "story": lambda child, p: stories.get_story(_own("stories", p.get("story_id"), child, "Story")),
    },
    "path_2": {
        "current": lambda child, p: challenges.current(child),
        "progress": lambda child, p: challenges.progress(child),
    },
}


# ---------- contract endpoints ----------
@app.get("/health")
def health():
    return {"status": "ok", "path": PATH}


@app.post("/v1/executions")
def execute(body: dict, authorization: str | None = Header(None)):
    if not _authorised(authorization):
        return _error(401, "UNAUTHORIZED", "Service token missing or wrong.")
    request_id = str(body.get("request_id", ""))
    with db.connect() as conn:
        seen = conn.execute("SELECT response FROM contract_executions WHERE request_id = ?", (request_id,)).fetchone()
    if seen:
        return JSONResponse(json.loads(seen["response"]))
    try:
        child = _local_child(body.get("child_id", ""), body.get("child_profile") or {})
    except (ValueError, TypeError):
        return _error(422, "INVALID_REQUEST", "child_id must be a UUID.", request_id)

    data = body.get("input") or {}
    handler = ACTIONS[PATH].get(str(data.get("action", "")))
    execution_id = str(uuid.uuid4())
    response = {"request_id": request_id, "execution_id": execution_id, "status": "completed", "result": None, "error": None}
    if handler is None:
        response.update(status="failed", error={"code": "unknown_action", "message": "Unknown action."})
    else:
        try:
            response["result"] = handler(child, data)
        except ServiceError as exc:
            # Expected problems (blank drawing, quiz already sent...) are a failed execution whose
            # message is written for the child or parent.
            response.update(status="failed", error={"code": exc.code, "message": exc.message})
    with db.connect() as conn:
        conn.execute("INSERT OR IGNORE INTO contract_executions (execution_id, request_id, response, created_at) "
                     "VALUES (?, ?, ?, ?)", (execution_id, request_id, json.dumps(response), db.now()))
    return JSONResponse(response)


@app.get("/v1/executions/{execution_id}")
def get_execution(execution_id: str, authorization: str | None = Header(None)):
    if not _authorised(authorization):
        return _error(401, "UNAUTHORIZED", "Service token missing or wrong.")
    with db.connect() as conn:
        row = conn.execute("SELECT response FROM contract_executions WHERE execution_id = ?", (execution_id,)).fetchone()
    if not row:
        return _error(404, "NOT_FOUND", "Execution not found.")
    return JSONResponse(json.loads(row["response"]))


@app.post("/v1/queries")
def query(body: dict, authorization: str | None = Header(None)):
    if not _authorised(authorization):
        return _error(401, "UNAUTHORIZED", "Service token missing or wrong.")
    request_id = str(body.get("request_id", ""))
    handler = QUERIES[PATH].get(str(body.get("query", "")))
    if handler is None:
        return _error(404, "NOT_FOUND", "Unknown query.", request_id)
    try:
        child = _local_child(body.get("child_id", ""), body.get("child_profile") or {})
        result = handler(child, body.get("params") or {})
    except ServiceError as exc:
        return _error(exc.status, exc.code, exc.message, request_id)
    except (ValueError, TypeError):
        return _error(422, "INVALID_REQUEST", "The request is not valid.", request_id)
    return {"request_id": request_id, "result": result}


@app.post("/v1/session-events", status_code=202)
async def session_event(request: Request, authorization: str | None = Header(None)):
    if not _authorised(authorization):
        return _error(401, "UNAUTHORIZED", "Service token missing or wrong.")
    # This prototype keeps its own progress per child, so session events need no action.
    return {"received": True}
