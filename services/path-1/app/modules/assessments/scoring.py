"""Load verified skill and component rules and prepare the shared evaluation context.
Handle special cases and failures and return Result without changing learner state."""
from dataclasses import dataclass
import hashlib
import json

import httpx

from app.integrations import jev

from .assets import load_assessment_asset as load
from .initial_quiz import get_quiz_question, load_quiz

FILES = {skill: f"{skill}_assessment_specification.json" for skill in ("SK1", "SK2")}
BLANK = "Case 1 \u2014 Blank Answers"
BLANK_RULE = 'Assign Score 0 for a submitted blank or whitespace-only answer to a valid question. Handle before API inference. An unsubmitted response is not a submitted blank. Missing or corrupt context is INVALID_INPUT / operational UNSCORABLE without a numeric score or learner-state update. Provider failure (API_ERROR) and invalid evaluator responses (INVALID_RESPONSE) must not be scored or update the learner state.'


@dataclass(frozen=True)
class Result:
    status: str
    score: int | None = None


def quiz(skill):
    return load_quiz(skill)


def context(skill, question_id):
    row = get_quiz_question(skill, question_id)
    return row, rubric(skill, row["component_id"])


def rubric(skill, component):
    spec = load("assessment", FILES[skill])
    jev.select_rubric(spec, component)
    # Apply the shared submitted-blank rule in memory only, preserving the SK1 file.
    if skill == "SK1":
        spec["special_cases"][BLANK] = BLANK_RULE
    return spec


def rubric_version(spec, component):
    """Pin the effective evaluation rules, including the shared blank policy."""
    rules = {**spec, "components": {component: jev.select_rubric(spec, component)}}
    return hashlib.sha256(json.dumps(rules, sort_keys=True).encode()).hexdigest()


def evaluate(skill, question_id, answer=None, *, submitted=False, client, key):
    """Call only with server-resolved identifiers and confirmed text input."""
    if submitted is not True:
        return Result("NOT_SUBMITTED")
    if not isinstance(answer, str):
        return Result("INVALID_INPUT")
    try:
        row, spec = context(skill, question_id)
    except (OSError, KeyError, TypeError, ValueError):
        return Result("INVALID_INPUT")
    return _evaluate(row, spec, answer, client, key)


def _evaluate(row, spec, answer, client, key):
    """Only for confirmed answers and server-validated assessment context."""
    if not answer.strip():
        return Result("SCORED", 0)
    try:
        content = jev.build_content({**row, "child_answer": answer}, spec)
        body = jev.build_request(content)
    except (OSError, KeyError, TypeError, ValueError):
        return Result("INVALID_INPUT")
    if not isinstance(key, str) or not key.strip():
        return Result("CONFIG_ERROR")
    try:
        response = jev.request(client, key, body)
        response.raise_for_status()
    except httpx.HTTPError:
        return Result("API_ERROR")
    try:
        parsed = jev.parse_response(response.json())
    except (AttributeError, KeyError, TypeError, ValueError):
        return Result("INVALID_RESPONSE")
    return Result("SCORED", parsed["predicted_score"])
