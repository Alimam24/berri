"""Path 1, steps 1-3: fixed initial assessment, evaluation, starting level."""
from .. import content, db
from ..ai import factory
from ..ai.evaluation import level_from_scores
from ..errors import ServiceError, not_found
from .children import get_child

MAX_ANSWER = 1000


def _skill_or_error(skill_id: str) -> dict:
    skill = content.skill(skill_id)
    if not skill:
        raise not_found("Skill")
    return skill


def _load(conn, assessment_id: int):
    row = conn.execute("SELECT * FROM assessments WHERE id = ?", (assessment_id,)).fetchone()
    if not row:
        raise not_found("Assessment")
    answers = conn.execute(
        "SELECT * FROM answers WHERE assessment_id = ?", (assessment_id,)
    ).fetchall()
    return row, {a["question_id"]: a for a in answers}


def list_skills() -> list:
    return [
        {
            "id": s["id"],
            "name": s["name"],
            "description": s["parent_description"],
            "available": bool(s.get("content_complete")),
            "question_count": len(s["questions"]),
        }
        for s in content.skills().values()
    ]


def start_or_resume(child_id: int, skill_id: str) -> dict:
    get_child(child_id)
    skill = _skill_or_error(skill_id)
    if not skill.get("content_complete"):
        raise ServiceError(409, "This skill is coming soon.", "skill_not_ready")
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id FROM assessments WHERE child_id = ? AND skill_id = ? AND status = 'in_progress' "
            "ORDER BY id DESC LIMIT 1",
            (child_id, skill_id),
        ).fetchone()
        if row:
            assessment_id = row["id"]
        else:
            cur = conn.execute(
                "INSERT INTO assessments (child_id, skill_id, created_at) VALUES (?, ?, ?)",
                (child_id, skill_id, db.now()),
            )
            assessment_id = cur.lastrowid
    return child_view(assessment_id)


def child_view(assessment_id: int) -> dict:
    """What the child sees: scenarios and questions only (no sources, no scores)."""
    with db.connect() as conn:
        row, answers = _load(conn, assessment_id)
        child = conn.execute("SELECT name FROM children WHERE id = ?", (row["child_id"],)).fetchone()
    skill = _skill_or_error(row["skill_id"])
    return {
        "id": row["id"],
        "child_id": row["child_id"],
        "child_name": child["name"],
        "skill": {"id": skill["id"], "name": skill["name"]},
        "status": row["status"],
        "questions": [
            {"id": q["id"], "title": q["title"], "scenario": q["scenario"], "question": q["question"]}
            for q in skill["questions"]
        ],
        "answers": {qid: a["text"] for qid, a in answers.items()},
    }


def save_answer(assessment_id: int, question_id: str, text: str) -> dict:
    text = (text or "").strip()
    if len(text) > MAX_ANSWER:
        raise ServiceError(422, f"Answers can be up to {MAX_ANSWER} characters.", "answer_too_long")
    with db.connect() as conn:
        row, _ = _load(conn, assessment_id)
        if row["status"] != "in_progress":
            raise ServiceError(409, "This quiz was already sent.", "already_submitted")
        skill = _skill_or_error(row["skill_id"])
        if question_id not in {q["id"] for q in skill["questions"]}:
            raise not_found("Question")
        conn.execute(
            "INSERT INTO answers (assessment_id, question_id, text, status, updated_at) VALUES (?, ?, ?, 'saved', ?) "
            "ON CONFLICT(assessment_id, question_id) DO UPDATE SET text = excluded.text, "
            "status = 'saved', score = NULL, note = NULL, updated_at = excluded.updated_at",
            (assessment_id, question_id, text, db.now()),
        )
    return {"ok": True}


def submit(assessment_id: int) -> dict:
    with db.connect() as conn:
        row, answers = _load(conn, assessment_id)
        if row["status"] != "in_progress":
            raise ServiceError(409, "This quiz was already sent.", "already_submitted")
        skill = _skill_or_error(row["skill_id"])
        missing = [q["id"] for q in skill["questions"] if not (answers.get(q["id"]) and answers[q["id"]]["text"])]
        if missing:
            raise ServiceError(422, "Some questions are not answered yet.", "answers_missing")
        conn.execute(
            "UPDATE assessments SET status = 'submitted', submitted_at = ? WHERE id = ?",
            (db.now(), assessment_id),
        )
    return evaluate(assessment_id)


def evaluate(assessment_id: int) -> dict:
    """Scores every answer with the team's rubric. Safe to run again (e.g. after a rubric is added)."""
    with db.connect() as conn:
        row, answers = _load(conn, assessment_id)
    if row["status"] != "submitted":
        raise ServiceError(409, "Send the quiz before evaluating it.", "not_submitted")
    skill = _skill_or_error(row["skill_id"])
    rubric = content.rubric(skill["id"])
    evaluator = factory.answer_evaluator()

    results = {}
    for q in skill["questions"]:
        text = answers[q["id"]]["text"] if q["id"] in answers else ""
        results[q["id"]] = evaluator.evaluate(skill, q, text, rubric)

    with db.connect() as conn:
        for qid, r in results.items():
            conn.execute(
                "UPDATE answers SET status = ?, score = ?, note = ? WHERE assessment_id = ? AND question_id = ?",
                (r["status"], r["score"], r["note"], assessment_id, qid),
            )
        all_scored = all(r["status"] == "scored" for r in results.values())
        if all_scored and rubric is not None:
            level = level_from_scores([r["score"] for r in results.values()], rubric)
            conn.execute("DELETE FROM skill_levels WHERE source = 'assessment' AND source_id = ?", (assessment_id,))
            conn.execute(
                "INSERT INTO skill_levels (child_id, skill_id, level, source, source_id, created_at) "
                "VALUES (?, ?, ?, 'assessment', ?, ?)",
                (row["child_id"], skill["id"], level, assessment_id, db.now()),
            )
    return report(assessment_id)


def report(assessment_id: int) -> dict:
    """Parent / research view: answers, statuses, scores, sources."""
    with db.connect() as conn:
        row, answers = _load(conn, assessment_id)
        child = conn.execute("SELECT name FROM children WHERE id = ?", (row["child_id"],)).fetchone()
        level = conn.execute(
            "SELECT level FROM skill_levels WHERE source = 'assessment' AND source_id = ? ORDER BY id DESC LIMIT 1",
            (assessment_id,),
        ).fetchone()
    skill = _skill_or_error(row["skill_id"])
    components = {c["id"]: c["name"] for c in skill["components"]}
    items = []
    for q in skill["questions"]:
        a = answers.get(q["id"])
        items.append({
            "id": q["id"],
            "title": q["title"],
            "component": components.get(q["component"], q["component"]),
            "scenario": q["scenario"],
            "question": q["question"],
            "source": q["source"],
            "answer": a["text"] if a else "",
            "status": a["status"] if a else "unanswered",
            "score": a["score"] if a else None,
            "note": a["note"] if a else None,
        })
    return {
        "id": row["id"],
        "child_name": child["name"],
        "skill": {"id": skill["id"], "name": skill["name"]},
        "status": row["status"],
        "submitted_at": row["submitted_at"],
        "has_rubric": content.rubric(skill["id"]) is not None,
        "provider": factory.provider_names()["text"],
        "level": level["level"] if level else None,
        "items": items,
    }


def list_for_child(child_id: int) -> list:
    get_child(child_id)
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM assessments WHERE child_id = ? ORDER BY id DESC", (child_id,)
        ).fetchall()
    return [
        {"id": r["id"], "skill_id": r["skill_id"], "status": r["status"],
         "created_at": r["created_at"], "submitted_at": r["submitted_at"]}
        for r in rows
    ]


def latest_level(child_id: int, skill_id: str):
    with db.connect() as conn:
        row = conn.execute(
            "SELECT level FROM skill_levels WHERE child_id = ? AND skill_id = ? ORDER BY id DESC LIMIT 1",
            (child_id, skill_id),
        ).fetchone()
    return row["level"] if row else None
