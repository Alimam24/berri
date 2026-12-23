"""SQLite schema, transactions and activity ownership."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3

from app.core.errors import PathFailure


def owned(db, table, child, number):
    if type(number) is not int or not 0 < number < 2**63:
        raise PathFailure(422, "INVALID_INPUT", "Invalid activity number.")
    row = db.execute(f"SELECT * FROM {table} WHERE child=? AND id=?", (child, number)).fetchone()
    if not row:
        raise PathFailure(404, "NOT_FOUND", "Activity not found.")
    return row


class Database:
    def __init__(self, filename):
        self.path = Path(filename)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS quizzes(
                id INTEGER PRIMARY KEY AUTOINCREMENT, child TEXT, skill TEXT,
                status TEXT DEFAULT 'in_progress', questions TEXT, answers TEXT DEFAULT '[]',
                scores TEXT DEFAULT '[]', checkpoint TEXT, UNIQUE(child,skill));
            CREATE TABLE IF NOT EXISTS stories(
                id INTEGER PRIMARY KEY AUTOINCREMENT, child TEXT, quiz INTEGER REFERENCES quizzes ON DELETE CASCADE,
                skill TEXT, activity TEXT UNIQUE, story TEXT, question TEXT, rubric TEXT,
                created TEXT, status TEXT DEFAULT 'new', answer TEXT);
            CREATE UNIQUE INDEX IF NOT EXISTS one_open_story ON stories(quiz) WHERE status!='answered';
            CREATE TABLE IF NOT EXISTS executions(
                id TEXT PRIMARY KEY, request TEXT UNIQUE, child TEXT, digest TEXT,
                action TEXT, quiz INTEGER REFERENCES quizzes ON DELETE CASCADE,
                story INTEGER, outcome TEXT, failures INTEGER DEFAULT 0, due REAL DEFAULT 0);
            CREATE UNIQUE INDEX IF NOT EXISTS one_job ON executions(quiz) WHERE outcome IS NULL;
            """)

    @contextmanager
    def transaction(self, write=True):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        finally:
            db.close()

    def erase(self, child):
        with self.transaction() as db:
            db.execute("DELETE FROM quizzes WHERE child=?", (str(child),))
