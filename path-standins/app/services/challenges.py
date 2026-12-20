"""Path 2: drawing challenges. The system assigns challenges in order; the child never chooses."""
import json

from .. import config, content, db
from ..ai import factory
from ..ai.drawing import PICTURE_H, PICTURE_W, is_nearly_blank
from ..errors import ServiceError, not_found
from .children import get_child

MAX_STROKES = 600
MAX_POINTS = 30000
MARGIN = 60  # strokes may go a little outside the picture


def _completed(conn, child_id: int) -> dict:
    rows = conn.execute("SELECT * FROM challenge_completions WHERE child_id = ?", (child_id,)).fetchall()
    return {r["challenge_id"]: r for r in rows}


def _tries(conn, child_id: int, challenge_id: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM drawing_submissions WHERE child_id = ? AND challenge_id = ?",
        (child_id, challenge_id),
    ).fetchone()[0]


def _public(ch: dict) -> dict:
    return {"id": ch["id"], "scene": ch["scene"], "title": ch["title"], "instruction": ch["instruction"]}


def current(child_id: int) -> dict:
    """The challenge the system has assigned to this child right now."""
    get_child(child_id)
    all_challenges = content.challenges()
    with db.connect() as conn:
        done = _completed(conn, child_id)
        for number, ch in enumerate(all_challenges, 1):
            if ch["id"] not in done:
                return {
                    "finished": False,
                    "challenge": _public(ch),
                    "number": number,
                    "total": len(all_challenges),
                    "tries": _tries(conn, child_id, ch["id"]),
                }
    return {"finished": True, "challenge": None, "number": len(all_challenges), "total": len(all_challenges), "tries": 0}


def _require_current(child_id: int, challenge_id: str) -> dict:
    if not content.challenge(challenge_id):
        raise not_found("Challenge")
    now = current(child_id)
    if now["finished"] or now["challenge"]["id"] != challenge_id:
        raise ServiceError(409, "This is not the challenge assigned right now.", "not_assigned")
    return now


def clean_strokes(strokes) -> list:
    """Checks the drawing data and keeps numbers in a safe range."""
    if not isinstance(strokes, list) or len(strokes) > MAX_STROKES:
        raise ServiceError(422, "The drawing could not be read.", "bad_strokes")
    cleaned, total = [], 0
    for stroke in strokes:
        if not isinstance(stroke, list):
            raise ServiceError(422, "The drawing could not be read.", "bad_strokes")
        pts = []
        for p in stroke:
            if not (isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p)):
                raise ServiceError(422, "The drawing could not be read.", "bad_strokes")
            x = min(max(float(p[0]), -MARGIN), PICTURE_W + MARGIN)
            y = min(max(float(p[1]), -MARGIN), PICTURE_H + MARGIN)
            pts.append([round(x, 1), round(y, 1)])
        total += len(pts)
        if pts:
            cleaned.append(pts)
    if total > MAX_POINTS:
        raise ServiceError(422, "The drawing is too big to send.", "too_many_points")
    return cleaned


def submit(child_id: int, challenge_id: str, strokes) -> dict:
    _require_current(child_id, challenge_id)
    strokes = clean_strokes(strokes)
    if is_nearly_blank(strokes):
        # Not saved and not counted as a try.
        raise ServiceError(422, "Draw your idea first!", "blank_drawing")
    outcome = factory.drawing_evaluator().evaluate(content.challenge(challenge_id), strokes)
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO drawing_submissions (child_id, challenge_id, strokes, outcome, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (child_id, challenge_id, json.dumps(strokes), outcome, db.now()),
        )
        tries = _tries(conn, child_id, challenge_id)
    return {
        "submission_id": cur.lastrowid,
        "outcome": outcome,  # the app chooses the encouraging screen; the label itself is never shown
        "tries": tries,
        "promote_continue": outcome != "correct" and tries >= config.PROMOTE_CONTINUE_AFTER_TRIES,
    }


def complete(child_id: int, challenge_id: str) -> dict:
    """'Continue' on the feedback screen: finishes the challenge (solved or with effort)."""
    _require_current(child_id, challenge_id)
    with db.connect() as conn:
        subs = conn.execute(
            "SELECT id, outcome, strokes FROM drawing_submissions WHERE child_id = ? AND challenge_id = ? ORDER BY id",
            (child_id, challenge_id),
        ).fetchall()
        if not subs:
            raise ServiceError(409, "Send a drawing first.", "no_submission")
        kind = "solved" if any(s["outcome"] == "correct" for s in subs) else "effort"
        last = subs[-1]
        conn.execute(
            "INSERT INTO challenge_completions (child_id, challenge_id, kind, submission_id, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (child_id, challenge_id, kind, last["id"], db.now()),
        )
    return {"kind": kind, "strokes": json.loads(last["strokes"]), "next": current(child_id)}


def progress(child_id: int) -> dict:
    get_child(child_id)
    with db.connect() as conn:
        done = _completed(conn, child_id)
        drawings = {}
        for cid, row in done.items():
            sub = conn.execute("SELECT strokes FROM drawing_submissions WHERE id = ?", (row["submission_id"],)).fetchone()
            drawings[cid] = json.loads(sub["strokes"]) if sub else []
    items, up_next_given = [], False
    for ch in content.challenges():
        if ch["id"] in done:
            items.append({**_public(ch), "status": "done", "strokes": drawings[ch["id"]]})
        elif not up_next_given:
            up_next_given = True
            items.append({**_public(ch), "status": "up_next", "strokes": None})
        else:
            # Coming-up challenges stay hidden behind "?"
            items.append({"id": ch["id"], "status": "coming_up"})
    return {"done": len(done), "total": len(items), "items": items}
