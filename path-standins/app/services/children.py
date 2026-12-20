"""Child profiles. Only a first name or nickname is stored."""
from .. import content, db
from ..errors import ServiceError, not_found

MAX_NAME = 30


def _row(r) -> dict:
    return {"id": r["id"], "name": r["name"], "created_at": r["created_at"]}


def create_child(name: str) -> dict:
    name = " ".join((name or "").split())
    if not name:
        raise ServiceError(422, "Please write a name or nickname.", "name_missing")
    if len(name) > MAX_NAME:
        raise ServiceError(422, f"Names can be up to {MAX_NAME} letters.", "name_too_long")
    with db.connect() as conn:
        cur = conn.execute("INSERT INTO children (name, created_at) VALUES (?, ?)", (name, db.now()))
        row = conn.execute("SELECT * FROM children WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _row(row)


def list_children() -> list:
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM children ORDER BY id").fetchall()
    return [_row(r) for r in rows]


def get_child(child_id: int) -> dict:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM children WHERE id = ?", (child_id,)).fetchone()
    if not row:
        raise not_found("Child")
    return _row(row)


def delete_child(child_id: int) -> None:
    get_child(child_id)
    with db.connect() as conn:
        conn.execute("DELETE FROM children WHERE id = ?", (child_id,))


def overview(child_id: int) -> dict:
    """Everything the child profile screen needs, in one call."""
    child = get_child(child_id)
    with db.connect() as conn:
        assessments = conn.execute(
            "SELECT * FROM assessments WHERE child_id = ? ORDER BY id DESC", (child_id,)
        ).fetchall()
        levels = conn.execute(
            "SELECT * FROM skill_levels WHERE child_id = ? ORDER BY id DESC", (child_id,)
        ).fetchall()
        stories = conn.execute(
            "SELECT skill_id, status FROM stories WHERE child_id = ?", (child_id,)
        ).fetchall()
        done = conn.execute(
            "SELECT COUNT(*) FROM challenge_completions WHERE child_id = ?", (child_id,)
        ).fetchone()[0]

    skills = []
    for skill in content.skills().values():
        latest = next((a for a in assessments if a["skill_id"] == skill["id"]), None)
        level = next((lv for lv in levels if lv["skill_id"] == skill["id"]), None)
        skills.append({
            "id": skill["id"],
            "name": skill["name"],
            "available": bool(skill.get("content_complete")),
            "assessment": None if not latest else {"id": latest["id"], "status": latest["status"]},
            "level": None if not level else level["level"],
            "stories_read": sum(1 for s in stories if s["skill_id"] == skill["id"] and s["status"] == "answered"),
        })
    return {
        "child": child,
        "skills": skills,
        "problem_solving": {"done": done, "total": len(content.challenges())},
    }
