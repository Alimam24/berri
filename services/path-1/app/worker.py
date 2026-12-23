"""One local worker. A durable execution doubles as the queue entry."""
from datetime import datetime, timezone
import json
import logging
from threading import Event, Thread
from time import time

from filelock import FileLock

from app.core.errors import require
from app.database.sqlite import owned
from app.modules.assessments.scoring import Result
from app.modules.executions.service import finish
from app.modules.progress import adaptive
from app.modules.progress.service import milestone, state_for
from app.modules.stories.service import story_view

log = logging.getLogger("uvicorn.error")


class Worker:
    def __init__(self, database, providers):
        self.database = database
        self.providers = providers
        self.stop = Event()
        self.thread = Thread(target=self.run, name="path1-inference", daemon=True)
        self.lock = FileLock(str(database.path) + ".worker.lock", timeout=0)

    def run(self):
        # The OS releases the lock on process exit, allowing immediate recovery.
        while not self.stop.is_set():
            try:
                if self.step():
                    continue
            except Exception:
                log.error("Path 1 worker could not access its queue.")
            self.stop.wait(0.25)

    def step(self):
        with self.database.transaction(False) as db:
            job = db.execute("""SELECT * FROM executions WHERE outcome IS NULL AND due<=?
                                ORDER BY due,rowid LIMIT 1""", (time(),)).fetchone()
            if not job:
                return False
            quiz = dict(owned(db, "quizzes", job["child"], job["quiz"]))
            story = owned(db, "stories", job["child"], job["story"]) if job["story"] else None
            offset = db.execute("SELECT COUNT(*) FROM stories WHERE child=?", (job["child"],)).fetchone()[0]
        try:
            state = state_for(quiz)
            if job["action"] == "new_story":
                generated = self.providers.generate(state, offset)
                require(generated.activity == state.pending and generated.story.strip()
                        and generated.question.strip())
                self.publish(job, generated)
            elif story:
                require(state.pending.activity_id == story["activity"])
                result = self.providers.grade(quiz, None, story["answer"], story, state.pending.component)
                if result.status == "SCORED":
                    self.commit_score(job, state, result, story)
                else:
                    self.retry(job, result.status)
            else:
                answers, scores = json.loads(quiz["answers"]), json.loads(quiz["scores"])
                i = len(scores)
                quiz["questions_data"] = json.loads(quiz["questions"])
                result = (Result("SCORED", 0) if answers[i] is None
                          else self.providers.grade(quiz, i, answers[i]))
                if result.status == "SCORED":
                    self.commit_score(job, state, result, scores=scores)
                else:
                    self.retry(job, result.status)
        except Exception as exc:
            log.warning("Activity processing failed: %s", type(exc).__name__)
            self.retry(job, "GENERATION_FAILED" if job["action"] == "new_story" else "PROCESSING_FAILED")
        return True

    def retry(self, job, code):
        # A failed execution may be retried with a fresh request ID. Confirmed
        # answers and successful scores still belong to the same activity.
        retries = {"GENERATION_FAILED": 1, "API_ERROR": 2, "INVALID_RESPONSE": 1}.get(code, 0)
        with self.database.transaction() as db:
            if job["failures"] < retries:
                db.execute("UPDATE executions SET failures=failures+1,due=? WHERE id=? AND outcome IS NULL",
                           (time() + 2 ** job["failures"], job["id"]))
            else:
                outcome = dict(status="failed", error=dict(code=code, message="Could not finish. Try again."))
                db.execute("UPDATE executions SET outcome=? WHERE id=? AND outcome IS NULL",
                           (json.dumps(outcome), job["id"]))

    @staticmethod
    def active(db, job):
        return db.execute("SELECT 1 FROM executions WHERE id=? AND outcome IS NULL",
                          (job["id"],)).fetchone()

    def publish(self, job, generated):
        with self.database.transaction() as db:
            if not self.active(db, job):
                return  # child erased while Ollama was running
            number = db.execute("""INSERT INTO stories(child,quiz,skill,activity,story,question,rubric,created)
                                   VALUES(?,?,?,?,?,?,?,?)""",
                                (job["child"], job["quiz"], generated.activity.skill,
                                 generated.activity.activity_id, generated.story, generated.question,
                                 generated.rubric_version, datetime.now(timezone.utc).isoformat())).lastrowid
            finish(db, job["id"], story_view(owned(db, "stories", job["child"], number)))

    def commit_score(self, job, state, result, story=None, scores=None):
        require(type(result.score) is int and result.score in (0, 1, 2))
        with self.database.transaction() as db:
            if not self.active(db, job):
                return
            component = None
            if story is None:
                scores.append(result.score)
                db.execute("UPDATE quizzes SET scores=? WHERE id=?", (json.dumps(scores), job["quiz"]))
                if len(scores) < 6:
                    db.execute("UPDATE executions SET failures=0,due=? WHERE id=?", (time(), job["id"]))
                    return
                for score in scores:
                    state = adaptive.apply(state, state.pending, Result("SCORED", score))
                output = {"ok": True}
            else:
                component = state.pending.component
                state = adaptive.apply(state, state.pending, result)
                db.execute("UPDATE stories SET status='answered' WHERE id=?", (story["id"],))
                output = story_view(owned(db, "stories", job["child"], story["id"]))
            db.execute("UPDATE quizzes SET status='submitted',checkpoint=? WHERE id=?",
                       (json.dumps(adaptive.snapshot(state)), job["quiz"]))
            finish(db, job["id"], output, **milestone(state, component))
