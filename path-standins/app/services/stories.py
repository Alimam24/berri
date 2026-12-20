"""Path 1, steps 4-5: personalised stories and the child's answer to the story question."""
import json

from .. import content, db
from ..ai import factory
from ..ai.stories import validate_story
from ..errors import ServiceError, not_found
from .assessments import latest_level
from .children import get_child

MAX_ANSWER = 1000


def _view(row) -> dict:
    story = json.loads(row["content"])
    return {
        "id": row["id"],
        "child_id": row["child_id"],
        "skill": {"id": row["skill_id"], "name": content.skill(row["skill_id"])["name"]},
        "title": story["title"],
        "characters": story["characters"],
        "scenes": story["scenes"],
        "question": story["question"],
        "status": row["status"],
        "current_scene": row["current_scene"],
        "answer": row["answer"],
        "created_at": row["created_at"],
    }


def _get_row(story_id: int):
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM stories WHERE id = ?", (story_id,)).fetchone()
    if not row:
        raise not_found("Story")
    return row


def get_story(story_id: int) -> dict:
    return _view(_get_row(story_id))


def list_for_child(child_id: int) -> list:
    get_child(child_id)
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM stories WHERE child_id = ? ORDER BY id DESC", (child_id,)).fetchall()
    return [
        {"id": r["id"], "skill_id": r["skill_id"], "title": json.loads(r["content"])["title"],
         "status": r["status"], "current_scene": r["current_scene"],
         "scene_count": len(json.loads(r["content"])["scenes"])}
        for r in rows
    ]


def create_or_resume(child_id: int, skill_id: str) -> dict:
    child = get_child(child_id)
    skill = content.skill(skill_id)
    if not skill:
        raise not_found("Skill")
    with db.connect() as conn:
        done_quiz = conn.execute(
            "SELECT 1 FROM assessments WHERE child_id = ? AND skill_id = ? AND status = 'submitted' LIMIT 1",
            (child_id, skill_id),
        ).fetchone()
        unfinished = conn.execute(
            "SELECT * FROM stories WHERE child_id = ? AND skill_id = ? AND status != 'answered' "
            "ORDER BY id DESC LIMIT 1",
            (child_id, skill_id),
        ).fetchone()
        used = [r["template_id"] for r in conn.execute(
            "SELECT template_id FROM stories WHERE child_id = ? AND skill_id = ?", (child_id, skill_id)
        ).fetchall()]
    if not done_quiz:
        raise ServiceError(409, "Finish this skill's quiz before reading stories.", "assessment_needed")
    if unfinished:
        return _view(unfinished)

    level = latest_level(child_id, skill_id)  # None while the rubric is missing
    story = factory.story_generator().generate(skill, level, child["name"], used)
    problems = validate_story(story)
    if problems:
        raise ServiceError(502, "The story could not be made. Please try again.", "story_invalid")
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO stories (child_id, skill_id, template_id, level, content, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (child_id, skill_id, story.get("template_id"), level,
             json.dumps({k: story[k] for k in ("title", "characters", "scenes", "question")}, ensure_ascii=False),
             db.now()),
        )
        story_id = cur.lastrowid
    return get_story(story_id)


def set_progress(story_id: int, current_scene: int) -> dict:
    row = _get_row(story_id)
    scene_count = len(json.loads(row["content"])["scenes"])
    # scene_count itself means "on the question screen"
    current_scene = max(0, min(int(current_scene), scene_count))
    if row["status"] != "answered":
        with db.connect() as conn:
            conn.execute(
                "UPDATE stories SET current_scene = ?, status = 'reading' WHERE id = ?", (current_scene, story_id)
            )
    return get_story(story_id)


def answer(story_id: int, text: str) -> dict:
    text = (text or "").strip()
    if not text:
        raise ServiceError(422, "Ready when you are!", "answer_empty")
    if len(text) > MAX_ANSWER:
        raise ServiceError(422, f"Answers can be up to {MAX_ANSWER} characters.", "answer_too_long")
    row = _get_row(story_id)
    story = json.loads(row["content"])
    skill = content.skill(row["skill_id"])
    question = {
        "id": "story",
        "scenario": " ".join(s["text"] for s in story["scenes"]),
        "question": story["question"],
    }
    # Step 5 (story evaluation and adaptation) uses the same evaluator and the team's rubric.
    # Level adaptation from stories is not decided yet, so no level is changed here.
    result = factory.answer_evaluator().evaluate(skill, question, text, content.rubric(skill["id"]))
    with db.connect() as conn:
        conn.execute(
            "UPDATE stories SET answer = ?, answer_status = ?, answer_score = ?, status = 'answered', "
            "current_scene = ?, answered_at = ? WHERE id = ?",
            (text, result["status"], result["score"], len(story["scenes"]), db.now(), story_id),
        )
    return get_story(story_id)
