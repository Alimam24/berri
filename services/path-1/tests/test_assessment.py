from hashlib import sha256
import json
from pathlib import Path

import httpx
import pytest

from app.modules.assessments import assets
from app.modules.assessments import scoring as s

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ["SK1", "SK2"]
IDS = [f"{skill}-C{c}-Q{q}" for skill in SKILLS for c in (1, 2, 3) for q in (1, 2)]
RULES = {k: json.loads((assets.CONFIG / "assessment" / f"{k}_assessment_specification.json").read_bytes()) for k in SKILLS}


def reply(choice):
    return {"answers": {"assessment_score": {"type": "choice", "choice": choice}}}


def mock(qid, text, handler, *, submitted=True, skill=None, key="mock"):
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        return s.evaluate(skill or qid[:3], qid, text, submitted=submitted,
                          client=client, key=key)


def forbidden(request):
    pytest.fail("Unexpected HTTP request")


@pytest.mark.parametrize("skill", SKILLS)
def test_handoff(skill):
    md = (ROOT / "tests/fixtures/quiz_reference.md").read_text(encoding="utf-8")
    rows = s.quiz(skill)
    assert [r["question_id"] for r in rows] == [i for i in IDS if i.startswith(skill)]
    for n, row in enumerate(rows, 1):
        block = md.split("##### " + row["question_id"] + " ", 1)[1].split("\n#", 1)[0]
        header, body = block.split("\n", 1)
        assert header.endswith(f"Question {n}")
        text = row["story"] + " " + row["assessment_question"]
        if skill == "SK1":
            heading, body = body.strip().split("\n\n", 1)
            assert heading.startswith("**Story: ") and heading.endswith("**")
            assert heading[9:-2].strip()
            text = f"{row['story']}\n\n**Question:**\n\n{row['assessment_question']}"
        assert body.strip() == text


@pytest.mark.parametrize("qid", IDS)
@pytest.mark.parametrize("score", [0, 1, 2])
def test_request_and_response(qid, score):
    skill, component, _ = qid.split("-")
    spec = RULES[skill]
    rubric = spec["components"][component]
    row = next(r for r in s.quiz(skill) if r["question_id"] == qid)
    calls = []

    def handler(req):
        calls.append(req)
        assert req.method == "POST" and str(req.url) == "https://api.typesafe.ai/v1/systemone"
        assert req.headers["authorization"] == "Bearer mock"
        body = json.loads(req.content)
        assert body["model"] == "jev-1.14.0"
        assert json.loads(body["state"]) == dict(story=row["story"],
            assessment_question=row["assessment_question"], child_answer="Sample")
        question = body["questions"]["assessment_score"]
        assert question["type"] == "choice"
        expected = {k: spec[k] for k in ("skill", "age", "evaluator_task", "general_rules")}
        expected["special_cases"] = {**spec["special_cases"], s.BLANK: RULES["SK2"]["special_cases"][s.BLANK]}
        expected["selected_component"] = component + " \u2014 " + rubric["name"]
        for k in ("assessment_objective", "observable_indicator", "decision_rules", "important"):
            if k in rubric:
                expected[k] = rubric[k]
        assert json.loads(question["instructions"]) == expected
        assert question["criteria"] == {"score_" + k: v["title"] + "\n" + v["definition"]
                                        for k, v in rubric["scoring_levels"].items()}
        return httpx.Response(200, json=reply(f"score_{score}"))

    assert mock(qid, "Sample", handler) == s.Result("SCORED", score)
    assert len(calls) == 1


@pytest.mark.parametrize("skill", SKILLS)
@pytest.mark.parametrize("text,submitted,status,score", [
    ("", True, "SCORED", 0), (" \n\t", True, "SCORED", 0),
    ("", False, "NOT_SUBMITTED", None), (None, False, "NOT_SUBMITTED", None),
    (None, True, "INVALID_INPUT", None), (b"audio", True, "INVALID_INPUT", None),
    ("draft", False, "NOT_SUBMITTED", None)])
def test_no_call(skill, text, submitted, status, score):
    assert mock(skill+"-C1-Q1", text, forbidden, submitted=submitted, key="") == s.Result(status, score)


@pytest.mark.parametrize("qid", ["SK2-C1-Q1", "SK1-C4-Q1", "SK1-C1-Q3", None])
def test_invalid_context_before_blank(qid):
    assert mock(qid, "", forbidden, skill="SK1") == s.Result("INVALID_INPUT")


@pytest.mark.parametrize("field", ["story", "assessment_question", "component_id"])
def test_corrupt_question(monkeypatch, field):
    rows = s.quiz("SK1")
    rows[0][field] = " "
    monkeypatch.setattr("app.modules.assessments.initial_quiz.load_assessment_asset", lambda *_: rows)
    assert mock("SK1-C1-Q1", "", forbidden) == s.Result("INVALID_INPUT")


@pytest.mark.parametrize("skill", SKILLS)
@pytest.mark.parametrize("failure", ["timeout", "503", "429", "bad_json", "missing", "bad_type", "bad_choice", "null"])
def test_failures(skill, failure):
    def handler(req):
        if failure == "timeout":
            raise httpx.ReadTimeout("mock")
        if failure.isdigit():
            return httpx.Response(int(failure))
        if failure == "bad_json":
            return httpx.Response(200, content=b"{")
        data = reply("score_3")
        if failure == "bad_type":
            data = reply("score_0")
            data["answers"]["assessment_score"]["type"] = "text"
        if failure == "missing":
            data = {}
        if failure == "null":
            data["answers"]["assessment_score"] = None
        return httpx.Response(200, json=data)
    status = "API_ERROR" if failure in ("503", "429", "timeout") else "INVALID_RESPONSE"
    assert mock(skill+"-C2-Q1", "test", handler) == s.Result(status)


@pytest.mark.parametrize("skill", SKILLS)
@pytest.mark.parametrize("text,score", [("I don't know.", 0), ("I like pizza.", 0),
                                        ("Maybe.", 1), ("She should do her part.", 2)])
def test_nonempty_goes_to_provider(skill, text, score):
    def handler(req):
        assert json.loads(json.loads(req.content)["state"])["child_answer"] == text
        return httpx.Response(200, json=reply(f"score_{score}"))
    assert mock(skill+"-C2-Q1", text, handler) == s.Result("SCORED", score)


def test_missing_key():
    assert mock("SK1-C1-Q1", "test", forbidden, key="") == s.Result("CONFIG_ERROR")


@pytest.mark.parametrize("skill", SKILLS)
def test_examples(skill):
    # Canonical JSON digests of the original complete C3-Q1 example requests.
    text, expected = {
        "SK1": ("I see why you like football. I prefer basketball because I enjoy shooting hoops.",
                "54eb028637fe136423bf7fbc95da2992900471aebee43d4c858777a68f0b7d58"),
        "SK2": ("I could ask which part is hard and show them how to do that step.",
                "972c6c4e7adc09424c8149dce7bf7a86d191383d5db2744413921f6ddaeebf2d"),
    }[skill]

    def handler(req):
        canonical = json.dumps(json.loads(req.content), sort_keys=True).encode()
        assert sha256(canonical).hexdigest() == expected
        return httpx.Response(200, json=reply("score_2"))
    assert mock(skill+"-C3-Q1", text, handler).score == 2


@pytest.mark.parametrize("skill", SKILLS)
@pytest.mark.parametrize("damage", ["missing", "changed"])
def test_invalid_spec_before_scoring(tmp_path, monkeypatch, skill, damage):
    source = assets.CONFIG
    monkeypatch.setattr(assets, "CONFIG", tmp_path)
    for name in ("assessment_hashes.json", f"initial_quiz/{skill}_quiz.json"):
        target = tmp_path / name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes((source / name).read_bytes())
    target = tmp_path / "assessment" / f"{skill}_assessment_specification.json"
    target.parent.mkdir()
    target.write_bytes((source / target.relative_to(tmp_path)).read_bytes())
    qid = f"{skill}-C1-Q1"
    assert mock(qid, "", forbidden) == s.Result("SCORED", 0)
    if damage == "missing":
        target.unlink()
    else:
        target.write_bytes(target.read_bytes() + b" ")
    for answer in ("", "Sample"):
        assert mock(qid, answer, forbidden) == s.Result("INVALID_INPUT")
