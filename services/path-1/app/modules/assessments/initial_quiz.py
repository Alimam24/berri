"""Read verified initial questions. Adaptive state owns the sequence."""
from typing import TYPE_CHECKING

from .assets import load_assessment_asset

if TYPE_CHECKING:
    from app.modules.progress.adaptive import State

_FILES = {"SK1": "SK1_quiz.json", "SK2": "SK2_quiz.json"}
_FIELDS = {"question_id", "component_id", "story", "assessment_question"}


def load_quiz(skill_id: str) -> list[dict]:
    if not isinstance(skill_id, str) or skill_id not in _FILES:
        raise ValueError("Unknown skill")
    rows = load_assessment_asset("initial_quiz", _FILES[skill_id])
    if not isinstance(rows, list) or len(rows) != 6:
        raise ValueError("Expected six initial questions")
    for index, row in enumerate(rows):
        component = f"C{index // 2 + 1}"
        expected = f"{skill_id}-{component}-Q{index % 2 + 1}"
        if (not isinstance(row, dict) or row.keys() != _FIELDS
                or row["question_id"] != expected or row["component_id"] != component
                or not all(isinstance(row[k], str) and row[k].strip()
                           for k in ("story", "assessment_question"))):
            raise ValueError(f"Invalid initial question at {expected}")
    return rows


def get_quiz_question(skill_id: str, question_id: str) -> dict:
    for row in load_quiz(skill_id):
        if row["question_id"] == question_id:
            return row
    raise ValueError("Unknown question for this skill")


def get_current_quiz_question(state: "State") -> dict:
    """Return only the display fields for a trusted pending quiz activity."""
    if not state.in_quiz or state.step < 0:
        raise ValueError("No pending quiz question")
    activity = state.pending
    rows = load_quiz(state.skill)
    if activity is None or activity.skill != state.skill or len(rows) != len(state.questions):
        raise ValueError("Invalid quiz activity")
    row = rows[state.step]
    if (row["question_id"], row["component_id"]) != (activity.question_id, activity.component):
        raise ValueError("Question binding mismatch")
    return {
        "activity_type": "initial_quiz",
        "question_number": state.step + 1,
        "total_questions": len(rows),
        "story": row["story"],
        "question": row["assessment_question"],
    }
