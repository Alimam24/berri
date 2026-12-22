"""Validate the pending activity and resolve verified quiz or stored story text.
ActivityStore guards shared evaluation against duplicates. The caller owns
ChEv updates and selection of the next activity through Adaptive Learning."""
from app.modules.stories.activities import ActivityStore
from app.modules.progress.adaptive import State

from . import scoring


def evaluate_pending(state: State, activity_id: str, answer=None, *, submitted=False,
                     store: ActivityStore, client, key) -> scoring.Result:
    if submitted is not True:
        return scoring.Result("NOT_SUBMITTED")
    a = state.pending
    if a is None or a.activity_id != activity_id or not isinstance(answer, str):
        return scoring.Result("INVALID_INPUT")
    try:
        if state.in_quiz:
            row, spec = scoring.context(a.skill, a.question_id)
            if row["component_id"] != a.component:
                raise ValueError("Wrong question")
        else:
            saved = store.read(a)
            spec = scoring.rubric(a.skill, a.component)
            if (saved is None or saved.activity != a
                    or saved.rubric_version != scoring.rubric_version(spec, a.component)
                    or not all(isinstance(t, str) and t.strip() for t in (saved.story, saved.question))):
                raise ValueError("Invalid activity context")
            row = dict(component_id=a.component, story=saved.story, assessment_question=saved.question)
        return store.score_once(a, answer, lambda: scoring._evaluate(
            row, spec, answer, client, key))
    except (OSError, KeyError, TypeError, ValueError):
        return scoring.Result("INVALID_INPUT")
