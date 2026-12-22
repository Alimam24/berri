"""End-to-end internal boundary tests. No network, live inference, retrieval or keys."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from app.modules.progress import adaptive as a
from app.modules.stories.activities import MemoryActivityStore
from app.integrations import jev
from app.modules.assessments import scoring as service
from app.modules.assessments.pending import evaluate_pending
from app.core.config import ollama_settings
from app.core.config import SERVICE_ROOT
from app.modules.stories.generation.service import StoryGenerator


def pending(skill="SK1", component="C1", level="True Beginner"):
    state = a.start("synthetic-child", skill)
    pair = [(0, 1), (1, 0), (1, 2), (2, 0)][a.LEVELS.index(level)]
    for code in ("C1", "C2", "C3"):
        for n in pair if code == component else (2, 2):
            state = a.apply(state, state.pending, service.Result("SCORED", n))
    assert state.pending.component == component and state.pending.assigned == level
    return state


def generator(store, story="A story.", question="A question?"):
    client = Mock()
    client.chat.return_value = SimpleNamespace(
        done=True, done_reason="stop", prompt_eval_count=123, eval_count=11,
        message=SimpleNamespace(content=json.dumps(dict(story=story, question=question))))
    return StoryGenerator(client, check_budget=Mock(), store=store)


@pytest.fixture
def store():
    return MemoryActivityStore()


@pytest.fixture
def api():
    calls = []

    def respond(request):
        calls.append(json.loads(request.content))
        return httpx.Response(200, json={"answers": {"assessment_score": {
            "type": "choice", "choice": "score_1"}}})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        yield client, calls


def grade(s, store, api, answer="Sample", submitted=True, activity_id=None):
    return evaluate_pending(s, activity_id or s.pending.activity_id, answer,
                            submitted=submitted, store=store, client=api[0], key="mock")


@pytest.mark.parametrize("index", range(1, 25))
def test_saved_g13_context_and_exact_jev_body(index, store, api):
    folder = "EXP-G13-A" if index <= 12 else "EXP-G13-B"
    ref = json.loads((SERVICE_ROOT / "tests/fixtures" /
                      folder / f"TC{index:02}.json").read_bytes())
    skill, code = ref["skill_id"], ref["component_id"]
    state = pending(skill, code, ref["difficulty_level"])
    gen = generator(store, ref["story"], ref["question"])
    first = gen.generate(state)
    restored = a.resume(a.snapshot(state), state.learner, skill,
                        expected_run=state.run, expected_step=state.step)
    other_gen = generator(store)
    assert other_gen.generate(restored) == first
    other_gen.client.chat.assert_not_called()
    assert grade(restored, store, api) == service.Result("SCORED", 1)
    assert grade(restored, store, api, "different").status == "INVALID_INPUT"
    assert grade(restored, store, api).score == 1
    row = dict(component_id=code, story=ref["story"], assessment_question=ref["question"],
               child_answer="Sample")
    _, spec = service.context(skill, f"{skill}-{code}-Q1")
    assert api[1] == [jev.build_request(jev.build_content(row, spec))]
    assert set(json.loads(api[1][0]["state"])) == {"story", "assessment_question", "child_answer"}


@pytest.mark.parametrize("skill", ["SK1", "SK2"])
def test_quiz_identical_and_stale_answers_rejected(skill, store, api):
    state = a.start("example", skill)
    for row in service.quiz(skill):
        current = state.pending
        result = grade(state, store, api)
        question, spec = service.context(skill, row["question_id"])
        assert api[1][-1] == jev.build_request(jev.build_content(
            dict(**question, child_answer="Sample"), spec))
        state = a.apply(state, current, result)
        assert grade(state, store, api, activity_id=current.activity_id).status == "INVALID_INPUT"
    assert len(api[1]) == 6 and not state.in_quiz


@pytest.mark.parametrize("damage", ["missing", "learner", "id", "skill", "text", "version", "component"])
def test_invalid_context_cannot_score_even_blank(damage, store, api):
    s = pending()
    if damage != "missing":
        item = generator(store).generate(s)
        key = item.activity.activity_id
        if damage == "text":
            store._stories[key] = (replace(item, story="replaced"), item.digest())
        elif damage == "version":
            changed = replace(item, rubric_version="other")
            store._stories[key] = (changed, changed.digest())
        elif damage == "learner":
            s = replace(s, learner="another")
        elif damage == "component":
            s = replace(s, active="C2")
        elif damage == "id":
            s = pending()
        else:
            s = replace(s, skill="SK2")
    for value in ("", "Sample"):
        assert grade(s, store, api, value) == service.Result("INVALID_INPUT")
    assert not api[1]


def test_no_grade_on_failure_or_draft(store, api):
    s = pending()
    generator(store).generate(s)
    assert grade(s, store, api, "", submitted=False).status == "NOT_SUBMITTED"
    for status, expected in ((503, "API_ERROR"), (200, "INVALID_RESPONSE")):
        with httpx.Client(transport=httpx.MockTransport(
                lambda _: httpx.Response(status, json={}))) as bad:
            result = grade(s, store, (bad, []))
            assert result == service.Result(expected)
            assert a.apply(s, s.pending, result) is s
    assert grade(s, store, api, "  ") == service.Result("SCORED", 0)
    assert not api[1]


def test_shared_store_concurrency(store, api):
    s = pending()
    gen = generator(store)
    with ThreadPoolExecutor(4) as pool:
        assert len(set(pool.map(lambda _: gen.generate(s), range(8)))) == 1
        results = list(pool.map(lambda _: grade(s, store, api), range(8)))
    assert results == [service.Result("SCORED", 1)] * 8
    assert gen.client.chat.call_count == len(api[1]) == 1
    next_state = a.apply(s, s.pending, results[0])
    assert a.apply(next_state, s.pending, results[1]) is next_state


def test_settings(monkeypatch):
    monkeypatch.setenv("PATH1_OLLAMA_URL", "http://ollama:11434/")
    monkeypatch.setenv("PATH1_OLLAMA_TIMEOUT_SECONDS", "120")
    assert ollama_settings() == ("http://ollama:11434", 120)
    for invalid in ("file:///model", "http://user:pass@host", "http://host?key=test"):
        monkeypatch.setenv("PATH1_OLLAMA_URL", invalid)
        with pytest.raises(ValueError):
            ollama_settings()


@pytest.mark.parametrize("skill", ["SK1", "SK2"])
def test_full_internal_journey_with_saved_questions(skill, store):
    from tests.helpers.adaptive_journey import journey
    state = a.start("synthetic-child", skill)
    gen = generator(store)
    expected_scores = [score for _, score, _ in journey()]
    calls = []

    def respond(request):
        body = json.loads(request.content)
        payload = json.loads(body["state"])
        assert payload["story"] == shown_story
        assert payload["assessment_question"] == shown_question
        score = expected_scores[len(calls)]
        calls.append(body)
        return httpx.Response(200, json={"answers": {"assessment_score": {
            "type": "choice", "choice": f"score_{score}"}}})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        for index, expected in enumerate(expected_scores):
            state = a.resume(json.loads(json.dumps(a.snapshot(state))), state.learner, skill,
                             expected_run=state.run, expected_step=index)
            activity = state.pending
            if state.in_quiz:
                row = service.quiz(skill)[index]
                shown_story, shown_question = row["story"], row["assessment_question"]
            else:
                item = gen.generate(state)
                assert gen.generate(state) == item
                shown_story, shown_question = item.story, item.question
            result = grade(state, store, (client, calls))
            assert result.score == expected
            assert grade(state, store, (client, calls)) == result
            state = a.apply(state, activity, result)
            assert a.apply(state, activity, result) is state
    assert state.complete and state.pending is None
    assert state.step == len(calls) == 50 and gen.client.chat.call_count == 44
