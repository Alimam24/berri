"""Path 1 adaptive learning v1.1.

Apply a valid evaluation result to the current state and activity. Place each
component after its quiz questions, then assign story levels and manage component
selection and completion. The caller saves the returned state and dispatches the
next activity. This module makes no provider or database calls.
"""
from dataclasses import dataclass, replace
from fractions import Fraction
import json
from uuid import UUID, uuid4

from app.modules.assessments.scoring import Result, quiz

LEVELS = ("True Beginner", "Beginner", "Intermediate", "Advanced")
ADVANCED = LEVELS[-1]


def band(value: Fraction) -> str:
    """Map exact ChEv to a candidate level. Each upper bound is inclusive."""
    if not 0 <= value <= 2:
        raise ValueError("ChEv outside [0,2]")
    return LEVELS[sum(value > limit for limit in (Fraction(1, 2), 1, Fraction(3, 2)))]


@dataclass(frozen=True)
class Component:
    """Track ChEv, assigned level and both counters for one component."""
    code: str
    chev: Fraction | None = None
    level: str | None = None
    upward: int = 0
    advanced: int = 0

    @property
    def closed(self):
        return self.advanced == 6


@dataclass(frozen=True)
class Activity:
    """Bind a learner and component to a quiz question or an assigned story level."""
    activity_id: str
    learner: str
    skill: str
    component: str
    question_id: str | None
    assigned: str | None


@dataclass(frozen=True)
class State:
    """Immutable skill run with ordered results and a derived pending activity."""
    learner: str
    skill: str
    run: str
    questions: tuple[tuple[str, str], ...]
    components: tuple[Component, ...]
    step: int = 0
    active: str | None = None
    attempts: tuple[tuple[str, int], ...] = ()

    @property
    def in_quiz(self):
        return self.step < len(self.questions)

    @property
    def complete(self):
        return all(c.closed for c in self.components)

    def component(self, code):
        return next(c for c in self.components if c.code == code)

    @property
    def pending(self) -> Activity | None:
        if self.complete:
            return None
        if self.in_quiz:
            question, code = self.questions[self.step]
            assigned = None
        else:
            question, code = None, self.active
            assigned = self.component(code).level
        return Activity(f"{self.run}:{self.step}", self.learner, self.skill,
                        code, question, assigned)

    def progress(self):
        """Return display percentages and separate completion counts after the quiz."""
        if self.in_quiz:
            return None
        percentages = {c.code: c.chev * 50 for c in self.components}
        return dict(percentages=percentages,
                    completed=sum(c.closed for c in self.components),
                    total=len(percentages), complete=self.complete)


def start(learner: str, skill: str) -> State:
    """Create a fresh run from the verified quiz order with no initial scores."""
    if not learner or not learner.strip():
        raise ValueError("Missing learner")
    questions = tuple((q["question_id"], q["component_id"]) for q in quiz(skill))
    codes = sorted({c for _, c in questions}, key=lambda c: int(c[1:]))
    if not codes or len(set(q for q, _ in questions)) != len(questions):
        raise ValueError("Invalid quiz configuration")
    return State(learner, skill, uuid4().hex, questions, tuple(Component(c) for c in codes))


def _weakest(components):
    """Choose the lowest ChEv among open components, or None when all are closed."""
    # Stable minimum in numeric component order resolves equal ChEv.
    selected = min((c for c in components if not c.closed), key=lambda c: c.chev, default=None)
    return selected.code if selected else None


def _story(c, value, assigned):
    """Resolve the next assignment from the updated band and the level just played."""
    candidate = band(value)
    rising = LEVELS.index(candidate) > LEVELS.index(assigned)
    # Keep the assignment on the first rise. A second consecutive rise confirms it.
    if rising and not c.upward:
        return Component(c.code, value, assigned, upward=1)
    # This includes immediate demotion, confirmed promotion and cancelled rises.
    # Only stories assigned Advanced that remain Advanced count, even on a valid zero.
    # A promotion from a lower assignment starts the count at zero.
    count = c.advanced + 1 if candidate == assigned == ADVANCED else 0
    return Component(c.code, value, candidate, advanced=count)


def apply(state: State, activity: Activity, result: Result) -> State:
    """Apply one result to the latest trusted state. Stale or invalid events are no-ops."""
    if (activity is None or activity != state.pending or not isinstance(result, Result)
            or result.status != "SCORED" or type(result.score) is not int
            or result.score not in (0, 1, 2)):
        return state
    c = state.component(activity.component)
    if c.closed:
        return state
    # The first score seeds ChEv. Even the second quiz score carries only 10%.
    value = Fraction(result.score) if c.chev is None else (9 * c.chev + result.score) / 10
    if state.in_quiz:
        # Direct placement on the last question. Quiz answers never count as stories.
        last = not any(code == c.code for _, code in state.questions[state.step + 1:])
        updated = Component(c.code, value, band(value) if last else None)
    else:
        updated = _story(c, value, activity.assigned)
    components = tuple(updated if old == c else old for old in state.components)
    active = state.active
    if state.step + 1 == len(state.questions) or updated.closed:
        active = _weakest(components)
    return replace(state, components=components, step=state.step + 1, active=active,
                   attempts=state.attempts + ((activity.activity_id, result.score),))


def snapshot(state: State) -> dict:
    """Encode a trusted v2 checkpoint with ordered attempts and exact fractions."""
    return dict(version=2, attempts=[list(item) for item in state.attempts],
                learner=state.learner, skill=state.skill, run=state.run,
                questions=[list(q) for q in state.questions], step=state.step, active=state.active,
                components=[dict(code=c.code, level=c.level, upward=c.upward, advanced=c.advanced,
                                 chev=None if c.chev is None else
                                 [hex(c.chev.numerator), hex(c.chev.denominator)])
                            for c in state.components])


def resume(data: dict, learner: str, skill: str, *, expected_run: str | None = None,
           expected_step: int | None = None) -> State:
    """Replay trusted scores in order and verify the entire checkpoint against the result."""
    if not isinstance(data, dict) or data.get("version") != 2:
        raise ValueError("Expected v2 checkpoint with ordered results")
    run, step, attempts = data.get("run"), data.get("step"), data.get("attempts")
    if (not isinstance(run, str) or len(run) != 32 or UUID(hex=run).hex != run
            or (expected_run is not None and run != expected_run)
            or (expected_step is not None and step != expected_step)
            or type(step) is not int or not isinstance(attempts, list)
            or len(attempts) != step or data.get("learner") != learner
            or data.get("skill") != skill):
        raise ValueError("Incompatible checkpoint")
    state = replace(start(learner, skill), run=run)
    for entry in attempts:
        pending = state.pending
        if (pending is None or not isinstance(entry, list) or len(entry) != 2
                or entry[0] != pending.activity_id or type(entry[1]) is not int
                or entry[1] not in (0, 1, 2)):
            raise ValueError("Invalid activity sequence")
        state = apply(state, pending, Result("SCORED", entry[1]))
    # JSON comparison distinguishes booleans from integers and checks exact fractions.
    try:
        stored = json.dumps(data, sort_keys=True, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError("Invalid checkpoint format") from exc
    if stored != json.dumps(snapshot(state), sort_keys=True):
        raise ValueError("Checkpoint does not match scored activities")
    return state
