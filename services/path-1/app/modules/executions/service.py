"""Durable executions, idempotency, and transactional action dispatch."""
from hashlib import sha256
import json
from uuid import uuid4

from app.core.errors import PathFailure, require
from app.modules.assessments import service as assessments
from app.modules.stories import service as stories


def transition(db, child, action, profile):
    """Return quiz ID, optional story ID and immediate output. None queues work."""
    kind = action.action
    if kind == "start_assessment":
        return assessments.start(db, child, action, profile)
    if kind == "save_answer":
        return assessments.save_answer(db, child, action)
    if kind == "submit_assessment":
        return assessments.submit(db, child, action)
    if kind == "new_story":
        return stories.open_story(db, child, action)
    if kind == "story_progress":
        return stories.record_progress(db, child, action)
    return stories.accept_answer(db, child, action)


def response(row):
    outcome = json.loads(row["outcome"]) if row["outcome"] else {"status": "processing"}
    return dict(execution_id=row["id"], request_id=row["request"], **outcome)


def read_job(db, job_id):
    row = db.execute("SELECT * FROM executions WHERE id=?", (job_id,)).fetchone()
    if not row:
        raise PathFailure(404, "NOT_FOUND", "Execution not found.")
    return row


def finish(db, job_id, output, **fields):
    result = dict(status="completed", result=dict(output=output, **fields))
    db.execute("UPDATE executions SET outcome=? WHERE id=? AND outcome IS NULL",
               (json.dumps(result), job_id))


class ExecutionService:
    def __init__(self, database):
        self.database = database

    def start(self, body):
        try:
            canonical = json.dumps(body.model_dump(mode="json"), sort_keys=True, allow_nan=False)
        except ValueError as exc:
            raise PathFailure(422, "INVALID_INPUT", "Only finite JSON values are supported.") from exc
        digest = sha256(canonical.encode()).hexdigest()
        child, rid = str(body.child_id), str(body.request_id)
        with self.database.transaction() as db:
            prior = db.execute("SELECT * FROM executions WHERE request=?", (rid,)).fetchone()
            if prior:
                require(prior["digest"] == digest, "Request ID already used with different data.")
                return response(prior)
            quiz, story, output = transition(db, child, body.input, body.child_profile)
            if output is None:
                pending = db.execute("SELECT id FROM executions WHERE quiz=? AND outcome IS NULL",
                                     (quiz,)).fetchone()
                require(not pending, "Activity processing. Poll the existing execution.")
            job = str(uuid4())
            # Insert immediate responses as terminal to avoid competing with an active job.
            result = json.dumps(dict(status="completed", result=dict(output=output))) if output else None
            db.execute("""INSERT INTO executions(id,request,child,digest,action,quiz,story,outcome)
                          VALUES(?,?,?,?,?,?,?,?)""",
                       (job, rid, child, digest, body.input.action, quiz, story, result))
            return response(read_job(db, job))

    def poll(self, job):
        with self.database.transaction(False) as db:
            return response(read_job(db, job))
