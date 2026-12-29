import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4


class PathError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


class Store:
    def __init__(self, filename, catalog, promote_after=3, skill_objective=None):
        self.filename, self.catalog = filename, catalog
        self.promote_after = promote_after
        self.skill_objective = skill_objective
        filename.parent.mkdir(parents=True, exist_ok=True)
        with self.connect(write=True) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS executions (
                    id TEXT PRIMARY KEY, request_id TEXT NOT NULL UNIQUE,
                    child TEXT NOT NULL, challenge TEXT NOT NULL, fingerprint TEXT NOT NULL,
                    status TEXT NOT NULL, image BLOB, strokes TEXT,
                    result TEXT, error TEXT, session_id TEXT,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS completions (
                    child TEXT NOT NULL, challenge TEXT NOT NULL, kind TEXT NOT NULL,
                    strokes TEXT NOT NULL, PRIMARY KEY(child, challenge)
                )
            """)
            self.migrate(db)
            db.execute("CREATE INDEX IF NOT EXISTS executions_child ON executions(child, challenge)")
            db.execute("CREATE INDEX IF NOT EXISTS executions_status ON executions(status)")
            db.execute("UPDATE executions SET status='accepted', updated_at=? WHERE status='processing'", (now(),))

    @staticmethod
    def migrate(db):
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 2:
            return
        if version == 1:
            db.execute("ALTER TABLE executions ADD COLUMN replay INTEGER NOT NULL DEFAULT 0")
            db.execute("PRAGMA user_version=2")
            return
        if version != 0:
            raise RuntimeError("The database schema is newer than this Path 2 service")
        columns = {column["name"] for column in db.execute("PRAGMA table_info(executions)")}
        if "session_id" not in columns:
            db.execute("ALTER TABLE executions ADD COLUMN session_id TEXT")
            db.execute("ALTER TABLE executions ADD COLUMN created_at TEXT")
            db.execute("ALTER TABLE executions ADD COLUMN updated_at TEXT")
            timestamp = now()
            db.execute("UPDATE executions SET created_at=?, updated_at=?", (timestamp, timestamp))
            rows = db.execute("SELECT id, result FROM executions WHERE status='completed'").fetchall()
            for row in rows:
                result = json.loads(row["result"])
                if result.keys() == {"output"}:
                    db.execute("UPDATE executions SET result=? WHERE id=?",
                               (json.dumps(submission_result(result["output"])), row["id"]))
        db.execute("ALTER TABLE executions ADD COLUMN replay INTEGER NOT NULL DEFAULT 0")
        db.execute("PRAGMA user_version=2")

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.filename, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA secure_delete=ON")
        try:
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
        finally:
            db.close()

    @staticmethod
    def response(row):
        return {"request_id": row["request_id"], "execution_id": row["id"],
                "status": row["status"], "result": json.loads(row["result"] or "null"),
                "error": json.loads(row["error"] or "null")}

    @staticmethod
    def attempts(db, child, challenge, replay=False):
        return db.execute(
            "SELECT result, strokes FROM executions WHERE child=? AND challenge=? "
            "AND replay=? AND status='completed' AND strokes IS NOT NULL ORDER BY rowid", (child, challenge, replay),
        ).fetchall()

    @staticmethod
    def best_drawing(db, child, challenge):
        return db.execute("""
            SELECT strokes, json_extract(result, '$.output.outcome') AS outcome
            FROM executions
            WHERE child=? AND challenge=? AND status='completed' AND strokes IS NOT NULL
              AND json_extract(result, '$.output.outcome') IN ('correct', 'partially_correct', 'incorrect')
            ORDER BY CASE outcome WHEN 'correct' THEN 3 WHEN 'partially_correct' THEN 2 ELSE 1 END DESC, rowid
            LIMIT 1
        """, (child, challenge)).fetchone()

    def progress(self, db, child):
        completed = {row["challenge"]: row for row in db.execute(
            "SELECT * FROM completions WHERE child=?", (child,),
        )}
        items, next_found = [], False
        for entry in self.catalog:
            challenge = {key: entry[key] for key in ("id", "scene", "title", "instruction")}
            cid = challenge["id"]
            if cid in completed:
                best = self.best_drawing(db, child, cid)
                items.append({**challenge, "status": "done",
                              "strokes": json.loads((best or completed[cid])["strokes"]),
                              "best_outcome": best["outcome"] if best else None})
            elif not next_found:
                items.append({**challenge, "status": "up_next", "strokes": None})
                next_found = True
            else:
                items.append({"id": cid, "status": "coming_up"})
        return {"done": len(completed), "total": len(items), "items": items}

    def current(self, db, child):
        completed = {row["challenge"] for row in db.execute("SELECT challenge FROM completions WHERE child=?", (child,))}
        total = len(self.catalog)
        for number, item in enumerate(self.catalog, 1):
            if item["id"] not in completed:
                challenge = {name: item[name] for name in ("id", "title", "scene", "instruction")}
                return {"finished": False, "challenge": challenge, "number": number,
                        "total": total, "tries": len(self.attempts(db, child, item["id"]))}
        return {"finished": True, "challenge": None, "number": total, "total": total, "tries": 0}

    def existing(self, db, request_id, fingerprint, legacy_fingerprint):
        row = db.execute("SELECT * FROM executions WHERE request_id=?", (request_id,)).fetchone()
        if row is not None:
            expected = fingerprint if row["session_id"] is not None else legacy_fingerprint
            if row["fingerprint"] != expected:
                raise PathError(409, "CONFLICT", "This request ID belongs to a different request.")
        return self.response(row) if row is not None else None

    def execute(self, request_id, child, session, challenge, fingerprints, submission, replay=False):
        with self.connect(write=True) as db:
            prior = self.existing(db, request_id, *fingerprints)
            if prior is not None:
                return prior
            if replay:
                if not db.execute("SELECT 1 FROM completions WHERE child=? AND challenge=?", (child, challenge)).fetchone():
                    raise PathError(409, "CONFLICT", "Finish this challenge before replaying it.")
            else:
                current = self.current(db, child)["challenge"]
                if current is None or current["id"] != challenge:
                    raise PathError(409, "CONFLICT", "This is not the current challenge.")
            execution_id, image, strokes = str(uuid4()), None, None
            if submission is not None:
                image, drawing = submission
                strokes = json.dumps(drawing)
            timestamp = now()
            db.execute("""
                INSERT INTO executions
                  (id, request_id, child, session_id, challenge, fingerprint, status, image, strokes, created_at, updated_at, replay)
                VALUES (?, ?, ?, ?, ?, ?, 'accepted', ?, ?, ?, ?, ?)
            """, (execution_id, request_id, child, session, challenge, fingerprints[0], image, strokes,
                  timestamp, timestamp, replay))
            status, result = "accepted", None
            if submission is None:
                result = self.complete(db, child, challenge, execution_id)
                status = "completed"
                db.execute("UPDATE executions SET status=?, result=?, updated_at=? WHERE id=?",
                           (status, json.dumps(result), now(), execution_id))
            return {"request_id": request_id, "execution_id": execution_id, "status": status,
                    "result": result, "error": None}

    def complete(self, db, child, challenge, execution_id):
        pending = db.execute("SELECT 1 FROM executions WHERE child=? AND challenge=? "
                             "AND id<>? AND status IN ('accepted', 'processing')",
                             (child, challenge, execution_id)).fetchone()
        if pending:
            raise PathError(409, "CONFLICT", "Wait for the drawing result first.")
        attempts = self.attempts(db, child, challenge)
        if not attempts:
            raise PathError(409, "CONFLICT", "Send a drawing first.")
        solved = any(json.loads(row["result"])["output"]["outcome"] == "correct" for row in attempts)
        kind, strokes = ("solved" if solved else "effort"), attempts[-1]["strokes"]
        db.execute("INSERT INTO completions VALUES (?, ?, ?, ?)", (child, challenge, kind, strokes))
        progress = self.progress(db, child)
        outcome = json.loads(attempts[-1]["result"])["output"]["outcome"]
        updates = [{"objective": "metric.problem_solving.challenge_completion", "level": None,
                    "score": 100 * progress["done"] / progress["total"],
                    "details": {"unit": "percent", "done": progress["done"], "total": progress["total"]}}]
        assessment = self.assessment(db, child, progress["items"])
        if assessment is not None:
            updates.append(assessment)
        return {
            "kind": "activity_summary",
            "summary": {"activity": "drawing_challenge", "challenge_id": challenge, "completion": kind,
                        "outcome": outcome},
            "progress": updates,
            "output": {"kind": kind, "strokes": json.loads(strokes), "next": self.current(db, child)},
        }

    def assessment(self, db, child, items):
        if not self.skill_objective or len(items) != 5 or any(item["status"] != "done" for item in items):
            return None
        counts = {"correct": 0, "partially_correct": 0, "incorrect": 0}
        stars_by_outcome = {"correct": 3, "partially_correct": 2, "incorrect": 1}
        challenge_details = {}
        earned_stars = 0
        for item in items:
            challenge = item["id"]
            attempts = self.attempts(db, child, challenge)
            if not attempts:
                return None
            outcome = json.loads(attempts[-1]["result"])["output"].get("outcome")
            if outcome not in counts:
                return None
            counts[outcome] += 1
            stars = stars_by_outcome[outcome]
            earned_stars += stars
            challenge_details[f"challenge.{challenge}.outcome"] = outcome
            challenge_details[f"challenge.{challenge}.stars"] = stars
        completed = sum(counts.values())
        return {
            "objective": self.skill_objective,
            "level": None,
            "score": 100 * (counts["correct"] + 0.5 * counts["partially_correct"]) / completed,
            "details": {
                "correct_count": counts["correct"],
                "partially_correct_count": counts["partially_correct"],
                "incorrect_count": counts["incorrect"],
                "completed_challenges": completed,
                "total_challenges": len(items),
                "completion_percentage": 100 * completed / len(items),
                "earned_stars": earned_stars,
                "maximum_stars": 3 * len(items),
                **challenge_details,
                "attempt_policy": "last_attempt",
                "source": "path_2",
                "scoring_version": "1.0",
            },
        }

    def claim(self):
        with self.connect(write=True) as db:
            row = db.execute("SELECT rowid AS submission_id, * FROM executions WHERE status='accepted' "
                             "ORDER BY rowid LIMIT 1").fetchone()
            if row is not None:
                db.execute("UPDATE executions SET status='processing', updated_at=? WHERE id=?", (now(), row["id"]))
            return row

    def finish(self, job, outcome):
        with self.connect(write=True) as db:
            if outcome is None:
                error = {"code": "inference_failed", "message": "The drawing could not be evaluated. Please try again.",
                         "details": None}
                db.execute("UPDATE executions SET status='failed', image=NULL, strokes=NULL, error=?, updated_at=? "
                           "WHERE id=? AND status='processing'", (json.dumps(error), now(), job["id"]))
                return
            tries = len(self.attempts(db, job["child"], job["challenge"], job["replay"])) + 1
            result = submission_result({
                "submission_id": job["submission_id"], "outcome": outcome, "tries": tries,
                "promote_continue": outcome != "correct" and tries >= self.promote_after,
            })
            db.execute("UPDATE executions SET status='completed', image=NULL, result=?, updated_at=? "
                       "WHERE id=? AND status='processing'", (json.dumps(result), now(), job["id"]))

    def erase(self, child):
        with self.connect(write=True) as db:
            self.erase_records(db, child)

    @staticmethod
    def erase_records(db, child):
        db.execute("DELETE FROM completions WHERE child=?", (child,))
        db.execute("DELETE FROM executions WHERE child=?", (child,))

    def expire_inactive(self, retention_days):
        cutoff = (datetime.now(UTC) - timedelta(days=retention_days)).isoformat()
        with self.connect(write=True) as db:
            children = db.execute("""
                SELECT child FROM executions GROUP BY child
                HAVING MAX(updated_at) < ?
                   AND SUM(status IN ('accepted', 'processing')) = 0
            """, (cutoff,)).fetchall()
            for row in children:
                self.erase_records(db, row["child"])


def now():
    return datetime.now(UTC).isoformat()


def submission_result(output):
    return {"kind": "activity_summary", "summary": None, "progress": [], "output": output}
