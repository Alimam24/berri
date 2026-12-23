"""Quiz lifecycle and presentation within the caller's transaction."""
import json

from app.core.errors import PathFailure, require
from app.database.sqlite import owned
from app.modules.progress import adaptive
from app.modules.progress.service import skill_ref

from .initial_quiz import load_quiz


def start(db, child, action, profile):
    row = start_quiz(db, child, action.skill_id)
    return row["id"], None, quiz_view(row, profile)


def start_quiz(db, child, skill):
    row = db.execute("SELECT * FROM quizzes WHERE child=? AND skill=?", (child, skill)).fetchone()
    if not row:
        try:
            questions = [dict(id=q["question_id"], story=q["story"], question=q["assessment_question"])
                         for q in load_quiz(skill)]
            checkpoint = adaptive.snapshot(adaptive.start(child, skill))
        except (OSError, KeyError, ValueError, TypeError) as exc:
            raise PathFailure(503, "ASSETS_UNAVAILABLE", "Quiz content unavailable.") from exc
        number = db.execute("INSERT INTO quizzes(child,skill,questions,checkpoint) VALUES(?,?,?,?)",
                            (child, skill, json.dumps(questions), json.dumps(checkpoint))).lastrowid
        row = owned(db, "quizzes", child, number)
    return row


def quiz_view(row, profile):
    questions = json.loads(row["questions"])
    confirmed = json.loads(row["answers"])
    pairs = [(q["id"], text) for q, text in zip(questions, confirmed)]
    name = profile.get("display_name")
    return dict(id=row["id"], child_id=row["child"], child_name=name if isinstance(name, str) else "",
                skill=skill_ref(row["skill"]), status=row["status"], questions=questions,
                answers={k: v for k, v in pairs if v is not None},
                skipped_questions=[k for k, v in pairs if v is None],
                current_question_index=len(pairs) if len(pairs) < len(questions) else None)


def save_answer(db, child, action):
    quiz = owned(db, "quizzes", child, action.assessment_id)
    questions = json.loads(quiz["questions"])
    answers = json.loads(quiz["answers"])
    index = next((i for i, q in enumerate(questions) if q["id"] == action.question_id), -1)
    require(index >= 0, "Unknown question.")
    value = None if action.skipped else action.text
    if index < len(answers):
        require(answers[index] == value, "Answer already confirmed.")
        return quiz["id"], None, {"ok": True}
    require(quiz["status"] == "in_progress" and index == len(answers), "Unexpected question.")
    answers.append(value)
    db.execute("UPDATE quizzes SET answers=? WHERE id=?", (json.dumps(answers), quiz["id"]))
    return quiz["id"], None, {"ok": True}


def submit(db, child, action):
    quiz = owned(db, "quizzes", child, action.assessment_id)
    require(len(json.loads(quiz["answers"])) == 6, "Confirm or skip all six questions.")
    require(quiz["status"] != "submitted", "Already submitted.")
    db.execute("UPDATE quizzes SET status='evaluating' WHERE id=?", (quiz["id"],))
    return quiz["id"], None, None
