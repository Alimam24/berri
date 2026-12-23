"""Initial quiz content, read-only display and internal integration."""
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import subprocess
import sys

import httpx
import pytest

from app.modules.assessments import assets
from app.modules.assessments import initial_quiz as quiz
from app.modules.progress import adaptive
from app.modules.stories.activities import MemoryActivityStore
from app.modules.assessments import scoring as service
from app.modules.assessments.pending import evaluate_pending


@pytest.mark.parametrize("skill,scores,active,level", [
    ("SK1", [1, 1, 2, 2, 2, 2], "C1", "Beginner"),
    ("SK2", [2, 2, 2, 1, 2, 2], "C2", "Advanced"),
])
def test_read_resume_and_finish(skill, scores, active, level):
    learner = "synthetic-" + skill
    state = adaptive.start(learner, skill)
    rows = quiz.load_quiz(skill)
    assert len(rows) == 6
    for index, row in enumerate(rows):
        assert set(row) == {"question_id", "component_id", "story", "assessment_question"}
        component = f"C{index//2+1}"
        qid = f"{skill}-{component}-Q{index%2+1}"
        assert row["component_id"] == component and row["question_id"] == qid
        assert quiz.get_quiz_question(skill, qid) == row == service.context(skill, qid)[0]
        before = adaptive.snapshot(state)
        if index == 3:
            state = adaptive.resume(before, learner, skill)
        assert state.pending.question_id == qid
        for _ in range(2):
            assert quiz.get_current_quiz_question(state) == {
                "activity_type": "initial_quiz", "question_number": index+1, "total_questions": 6,
                "story": row["story"], "question": row["assessment_question"],
            }
            assert adaptive.snapshot(state) == before
        state = adaptive.apply(state, state.pending, service.Result("SCORED", scores[index]))
    assert not state.in_quiz and state.pending.question_id is None
    assert state.active == active and state.pending.assigned == level
    assert [c.chev for c in state.components] == [
        Fraction(9*x+y, 10) for x, y in zip(scores[::2], scores[1::2])]
    with pytest.raises(ValueError):
        quiz.get_current_quiz_question(state)


@pytest.mark.parametrize("skill,qid", [
    ("../SK1", "SK1-C1-Q1"), ("SK3", "SK3-C1-Q1"), ("SK1", "SK2-C1-Q1"),
    ("SK2", "SK2-C1-Q3"), ("SK2", "../invalid.json"),
])
def test_invalid_lookup(skill, qid):
    with pytest.raises(ValueError):
        quiz.get_quiz_question(skill, qid)


@pytest.mark.parametrize("pair", [
    ("SK2-C1-Q1", "C1"), ("SK1-C1-Q1", "C2"), ("SK1-C1-Q2", "C1"),
])
def test_wrong_pending_binding(pair):
    state = adaptive.start("demo", "SK1")
    with pytest.raises(ValueError):
        quiz.get_current_quiz_question(replace(state, questions=(pair,) + state.questions[1:]))


def test_missing_or_corrupt_quiz(tmp_path, monkeypatch):
    state = adaptive.start("demo", "SK2")
    (tmp_path/"assessment_hashes.json").write_bytes((assets.CONFIG/"assessment_hashes.json").read_bytes())
    monkeypatch.setattr(assets, "CONFIG", tmp_path)
    with pytest.raises(FileNotFoundError):
        quiz.get_current_quiz_question(state)
    (tmp_path/"initial_quiz").mkdir()
    (tmp_path/"initial_quiz/SK2_quiz.json").write_bytes(b"[]")
    with pytest.raises(ValueError, match="integrity"):
        quiz.get_current_quiz_question(state)
    assert service.evaluate("SK2", "SK2-C1-Q1", "", submitted=True, client=None,
                            key="mock").status == "INVALID_INPUT"


def test_quiz_score_once():
    state = adaptive.start("demo", "SK1")
    calls = []

    def reply(request):
        calls.append(request)
        return httpx.Response(200, json={"answers": {"assessment_score": {
            "type": "choice", "choice": "score_1"}}})

    store = MemoryActivityStore()
    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        for _ in range(2):
            result = evaluate_pending(state, state.pending.activity_id, "sample", submitted=True,
                                      store=store, client=client, key="mock")
            assert result == service.Result("SCORED", 1)
    assert len(calls) == 1


def test_standalone_quiz():
    subprocess.run([sys.executable, "-I", "-B", "-c", """
import sys, os
sys.path.insert(0, os.getcwd())
def deny(event, args):
    if event in {"socket.connect", "socket.getaddrinfo"}:
        raise AssertionError(event)
sys.addaudithook(deny)
from app.modules.assessments.initial_quiz import get_current_quiz_question
from app.modules.progress.adaptive import start
for skill in ("SK1", "SK2"):
    assert get_current_quiz_question(start("demo", skill))["question_number"] == 1
assert not {"fastapi", "ollama", "chromadb", "cohere", "sentence_transformers",
            "rag", "generation", "app.modules.stories.generation",
            "psycopg", "whisper", "pyttsx3"} & sys.modules.keys()
"""], cwd=Path(__file__).resolve().parents[1], check=True, timeout=30)
