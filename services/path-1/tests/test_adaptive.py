from dataclasses import replace
from fractions import Fraction as F
import json
from itertools import product
import pytest
from app.modules.progress import adaptive as a
from tests.helpers.adaptive_journey import journey


def answer(s, score):
    return a.apply(s, s.pending, a.Result("SCORED", score))


def play(s, scores):
    for score in scores:
        s = answer(s, score)
    return s


def restore(s):
    return a.resume(json.loads(json.dumps(a.snapshot(s))), s.learner, s.skill)


def advanced():
    return play(a.start("demo", "SK1"), [2]*6)


@pytest.mark.parametrize("skill", ["SK1", "SK2"])
def test_all_quiz_combinations(skill):
    initial = a.start("demo", skill)
    assert all(c.chev is None for c in initial.components)
    for scores in product(range(3), repeat=6):
        s = initial
        for i, score in enumerate(scores):
            assert s.pending.question_id == f"{skill}-C{i//2+1}-Q{i%2+1}"
            assert s.progress() is None and not s.active
            s = answer(s, score)
            if not i % 2:
                assert s.components[i//2].chev == score
        values = [F(9*x+y, 10) for x, y in zip(scores[::2], scores[1::2])]
        assert [c.chev for c in s.components] == values
        assert s.active == "C" + str(values.index(min(values))+1)
        assert all(c.level == a.band(c.chev) and not c.advanced and not c.upward for c in s.components)
        assert s.pending.assigned == a.band(min(values))
        assert list(s.progress()["percentages"].values()) == [v * 50 for v in values]
        assert restore(s) == s


@pytest.mark.parametrize("i", [1, 2, 3])
def test_limits(i):
    x = F(i, 2)
    assert a.band(x) == a.band(x-F(1, 10**40)) == a.LEVELS[i-1]
    assert a.band(x+F(1, 10**40)) == a.LEVELS[i]
    assert a.band(0) == a.LEVELS[0] and a.band(2) == a.ADVANCED
    with pytest.raises(ValueError):
        a.band(3)


def test_order_and_progress():
    s = play(a.start("x", "SK2"), [2, 1, 1, 2, 2, 0])
    assert [c.chev for c in s.components] == [F("1.9"), F("1.1"), F("1.8")]
    assert s.progress()["percentages"] == {"C1": 95, "C2": 55, "C3": 90}
    assert "overall" not in s.progress()
    assert s.active == "C2"
    assert set(advanced().progress()["percentages"].values()) == {100} and not advanced().complete


def test_confirm_exact_example():
    s = play(a.start("x", "SK1"), [0, 0, 2, 2, 2, 2])
    s = replace(s, components=(replace(s.components[0], chev=F(".48")), *s.components[1:]))
    first = answer(s, 2)
    assert first.components[0].chev == F(".632")
    assert first.pending.assigned == "True Beginner" and first.components[0].upward == 1
    # This synthetic .48 was injected without corresponding scored activities.
    with pytest.raises(ValueError):
        restore(first)
    second = answer(first, 1)
    assert second.components[0].chev == F(".6688")
    assert second.pending.assigned == "Beginner" and second.components[0].upward == 0


@pytest.mark.parametrize("i", [1, 2, 3])
def test_crossings(i):
    s = advanced()
    c = a.Component("C1", F(i, 2), a.LEVELS[i-1])
    s = replace(s, components=(c, *s.components[1:]))
    first = answer(s, 2)
    assert first.components[0].upward == 1
    cancelled = play(first, [0] * 4)
    assert cancelled.components[0].upward == 0 and cancelled.pending.assigned == c.level
    promoted = answer(first, 2)
    assert promoted.pending.assigned == a.LEVELS[i]
    assert promoted.components[0].advanced == promoted.components[0].upward == 0
    before = replace(c, chev=F(i, 2)+F(1, 100), level=a.LEVELS[i])
    down = answer(replace(s, components=(before, *s.components[1:])), 0)
    assert down.pending.assigned == c.level and down.components[0].upward == 0


def test_qualification_and_reset():
    s = answer(advanced(), 0)
    assert s.components[0].chev == F("1.8") and s.components[0].advanced == 1
    s = answer(s, 1)
    assert s.components[0].advanced == 2
    s = play(s, [0, 0])
    assert s.components[0].advanced == 0 and s.pending.assigned == "Intermediate"
    s = play(s, [2]*3)
    assert s.pending.assigned == "Advanced" and s.components[0].advanced == 0


def test_lock_and_close():
    s = play(a.start("a", "SK1"), [1, 1, 1, 1, 0, 0])
    s = play(s, [2]*8)
    assert s.component("C3").chev > s.component("C1").chev and s.active == "C3"
    while s.component("C3").advanced < 5:
        s = answer(s, 2)
        assert s.step < 50
    last = s.pending
    s = answer(s, 2)
    closed = s.component("C3")
    assert closed.closed and s.active == "C1"
    assert a.apply(s, last, a.Result("SCORED", 0)) is s
    for _ in range(60):
        if s.complete:
            break
        s = answer(s, 2)
        assert s.component("C3") == closed
    assert s.complete and s.pending is None and s.active is None
    assert answer(s, 0) is s and min(s.progress()["percentages"].values()) < 100


@pytest.mark.parametrize("bad", [
    *[a.Result(status, 0) for status in ("NOT_SUBMITTED", "INVALID_INPUT", "INVALID_RESPONSE",
                                         "API_ERROR", "UNSCORABLE", "CONFIG_ERROR")],
    *[a.Result("SCORED", value) for value in (None, True, 1.0, -1, 3, "2")], None])
def test_invalid_no_change(bad):
    for s in (a.start("x", "SK2"), answer(advanced(), 1),
              play(a.start("x", "SK2"), [0, 2, 2, 2, 2, 2, 2, 2])):
        assert a.apply(s, s.pending, bad) is s
        assert answer(s, 2) == answer(a.apply(s, s.pending, bad), 2)


def test_identity():
    s = advanced()
    for field, value in (("learner", "other"), ("skill", "SK2"), ("component", "C2"),
                         ("assigned", "Beginner"), ("activity_id", "foreign")):
        assert a.apply(s, replace(s.pending, **{field:value}), a.Result("SCORED", 1)) is s
    for who, skill in (("other", "SK1"), ("demo", "SK2")):
        with pytest.raises(ValueError):
            a.resume(a.snapshot(s), who, skill)
    assert a.apply(s, advanced().pending, a.Result("SCORED", 0)) is s


def test_journey_resume():
    completed = []
    for before, score, after in journey():
        assert restore(before) == before and answer(restore(before), score) == after
        assert a.apply(after, before.pending, a.Result("SCORED", score)) is after
        for c in before.components:
            if c.code != before.pending.component:
                assert c == after.component(c.code)
        if after.active != before.active and before.active:
            completed.append(before.active)
    assert completed == ["C1", "C2", "C3"]
    assert restore(after).complete and after.progress()["completed"] == 3


def test_variable_components(monkeypatch):
    monkeypatch.setattr(a, "quiz", lambda _: [
        dict(question_id=str(i), component_id=code)
        for i, code in enumerate(["C2", "C1", "C1", "C2", "C1"])])
    s = play(a.start("demo", "future"), [2]*5)
    assert s.active == "C1" and s.progress()["total"] == 2
    assert play(s, [2]*12).complete


@pytest.mark.parametrize("skill", ["SK1", "SK2"])
@pytest.mark.parametrize("corruption", ["close", "wrong_active", "duplicate", "reordered",
                                        "bool", "score", "step", "late_close", "tie", "partial"])
def test_resume_rejects_impossible_checkpoint(skill, corruption):
    scores = [2]*6 if corruption != "wrong_active" else [0, 1, 2, 1, 2, 1]
    if corruption == "partial":
        scores = scores[:3]
    if corruption == "late_close":
        scores += [2]*5
    s = play(a.start("demo", skill), scores)
    d = a.snapshot(s)
    if corruption in ("close", "late_close", "partial"):
        d["components"][0]["advanced"] = 6
        if corruption != "partial":
            d["active"] = "C2"
    elif corruption in ("wrong_active", "tie"):
        d["active"] = "C3"
    elif corruption == "duplicate":
        d["attempts"][1] = d["attempts"][0]
    elif corruption == "reordered":
        d["attempts"].reverse()
    elif corruption == "bool":
        d["components"][1]["upward"] = False
    elif corruption == "score":
        d["attempts"][0][1] = 0
    else:
        d["step"] += 1
    with pytest.raises(ValueError):
        a.resume(d, "demo", skill)


def test_resume_revision_and_active_lock():
    s = play(a.start("demo", "SK1"), [1, 1, 1, 1, 0, 0] + [2]*8)
    assert restore(s).active == "C3" and s.component("C3").chev > s.component("C1").chev
    for args in ({"expected_step": s.step+1}, {"expected_run": advanced().run}):
        with pytest.raises(ValueError):
            a.resume(a.snapshot(s), "demo", "SK1", **args)
