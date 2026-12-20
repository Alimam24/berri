"""SQLite database: one file, created automatically on first start."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS children (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

-- Path 1: fixed initial assessment
CREATE TABLE IF NOT EXISTS assessments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    child_id      INTEGER NOT NULL REFERENCES children(id) ON DELETE CASCADE,
    skill_id      TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'in_progress',   -- in_progress | submitted
    created_at    TEXT NOT NULL,
    submitted_at  TEXT
);

CREATE TABLE IF NOT EXISTS answers (
    assessment_id  INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
    question_id    TEXT NOT NULL,
    text           TEXT NOT NULL DEFAULT '',
    status         TEXT NOT NULL DEFAULT 'saved',  -- saved | pending_rubric | scored | error
    score          INTEGER,
    note           TEXT,
    updated_at     TEXT NOT NULL,
    PRIMARY KEY (assessment_id, question_id)
);

CREATE TABLE IF NOT EXISTS skill_levels (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    child_id    INTEGER NOT NULL REFERENCES children(id) ON DELETE CASCADE,
    skill_id    TEXT NOT NULL,
    level       TEXT NOT NULL,          -- beginning | developing | secure
    source      TEXT NOT NULL,          -- assessment | story
    source_id   INTEGER,
    created_at  TEXT NOT NULL
);

-- Path 1: generated stories
CREATE TABLE IF NOT EXISTS stories (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    child_id       INTEGER NOT NULL REFERENCES children(id) ON DELETE CASCADE,
    skill_id       TEXT NOT NULL,
    template_id    TEXT,
    level          TEXT,
    content        TEXT NOT NULL,       -- JSON: title, characters, scenes, question
    status         TEXT NOT NULL DEFAULT 'new',   -- new | reading | answered
    current_scene  INTEGER NOT NULL DEFAULT 0,
    answer         TEXT,
    answer_status  TEXT,                -- pending_rubric | scored | error
    answer_score   INTEGER,
    created_at     TEXT NOT NULL,
    answered_at    TEXT
);

-- Path 2: drawing challenges
CREATE TABLE IF NOT EXISTS drawing_submissions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    child_id      INTEGER NOT NULL REFERENCES children(id) ON DELETE CASCADE,
    challenge_id  TEXT NOT NULL,
    strokes       TEXT NOT NULL,        -- JSON list of strokes, picture coordinates
    outcome       TEXT NOT NULL,        -- correct | partially_correct | ineffective | incorrect (never shown to the child)
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS challenge_completions (
    child_id       INTEGER NOT NULL REFERENCES children(id) ON DELETE CASCADE,
    challenge_id   TEXT NOT NULL,
    kind           TEXT NOT NULL,       -- solved | effort
    submission_id  INTEGER REFERENCES drawing_submissions(id),
    created_at     TEXT NOT NULL,
    PRIMARY KEY (child_id, challenge_id)
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_db() -> None:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)



@contextmanager
def connect():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
