"""Skill catalog, checkpoint views, and progress reporting."""
import json

from . import adaptive

SKILLS = {"SK1": "Respecting Others' Opinions", "SK2": "Cooperation"}
CODES = ("C1", "C2", "C3")


def skill_ref(skill):
    return {"id": skill, "name": SKILLS[skill]}


def available_skills():
    return [dict(**skill_ref(skill), available=True) for skill in SKILLS]


def state_for(quiz):
    return adaptive.resume(json.loads(quiz["checkpoint"]), quiz["child"], quiz["skill"])


def percentages(state):
    progress = state.progress()
    return {c: float(progress["percentages"][c]) if progress else None for c in CODES}


def report(db, child):
    rows = {r["skill"]: r for r in db.execute("SELECT * FROM quizzes WHERE child=?", (child,))}
    skills = []
    for skill in SKILLS:
        row = rows.get(skill)
        state = state_for(row) if row else None
        assessment = dict(id=row["id"], status=row["status"]) if row else None
        skills.append(dict(**skill_ref(skill), available=True, assessment=assessment,
                           assessed=bool(state and not state.in_quiz), complete=bool(state and state.complete),
                           components=percentages(state) if state else dict.fromkeys(CODES)))
    return {"skills": skills}


def milestone(state, component=None):
    scores = percentages(state)
    return dict(
        kind="activity_summary" if component else "assessment_summary",
        summary={"skill_id": state.skill, "complete": state.complete},
        progress=[
            dict(objective=f"skill.{state.skill.lower()}_{code.lower()}", score=score,
                 details={"source": "path_1", "scoring_version": "chev-v1.1"})
            for code, score in scores.items() if not component or code == component
        ],
    )
