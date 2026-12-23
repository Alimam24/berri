from dataclasses import replace
from hashlib import sha256
import json
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from app.modules.progress import adaptive
from app.core.config import SERVICE_ROOT
from app.modules.stories.generation.service import StoryGenerator, GenerationError
from app.modules.stories.generation.model_config import MODEL, OPTIONS


def ready(skill="SK1", learner="demo", grades=(0, 2, 1, 2, 2, 1)):
    state = adaptive.start(learner, skill)
    for grade in grades:
        state = advance(state, grade)
    return state


def advance(s, value):
    return adaptive.apply(s, s.pending, adaptive.Result("SCORED", value))


def response(raw='{"story":"New example.","question":"What next?"}', reason="stop"):
    return SimpleNamespace(message=SimpleNamespace(content=raw), done=True, done_reason=reason,
                           prompt_eval_count=4500, eval_count=100)


@pytest.fixture
def gen():
    client = Mock()
    client.chat.return_value = response()
    return StoryGenerator(client, check_budget=Mock())


@pytest.mark.parametrize("index", range(1, 25))
def test_reference_and_dynamic(gen, index):
    group = "A" if index <= 12 else "B"
    path = SERVICE_ROOT / f"tests/fixtures/EXP-G13-{group}/TC{index:02}.json"
    ref = json.loads(path.read_bytes())
    a = adaptive.Activity("id", "demo", ref["skill_id"], ref["component_id"], None, ref["difficulty_level"])
    plan = gen._assemble(a, (ref["character_1"], ref["character_2"]),
                         (ref["selected_teaching_scenario"], ref["selected_challenge_scenario"]))
    assert plan.variables == ref["prompt_variables"] and len(plan.variables) == 26
    assert list(plan.examples) == ref["reference_example_ids"]
    assert list(plan.chunks) == ref["retrieved_chunk_ids"]
    component = gen.configs[a.skill]["components"][a.component]
    for key in ("learning_objective", "assessment_objective"):
        assert component[key] == plan.variables[key] == ref["prompt_variables"][key]
    assert component["rubric_decision_rules"] and "rubric_decision_rules" not in plan.variables
    assert all(isinstance(v, str) and v.strip() for v in plan.variables.values())
    assert "{{" not in plan.prompt
    for code, rule in gen.rules[a.skill].items():
        assert plan.prompt.count(rule) == int(code == a.component)
    assert plan.prompt == ref["final_prompt"]
    assert sha256(plan.prompt.encode()).hexdigest() == ref["prompt_sha256"]
    assert MODEL == ref["model"] and OPTIONS == ref["settings"]
    s = ready(a.skill)
    c = replace(s.component(a.component), level=a.assigned,
                chev=adaptive.Fraction(adaptive.LEVELS.index(a.assigned)+1, 2))
    s = replace(s, active=a.component, components=tuple(c if x.code==c.code else x for x in s.components))
    live = gen.prepare(s)
    for key in plan.variables.keys() - {"character_1", "character_2", "teaching_scenario", "challenge_scenario"}:
        assert live.variables[key] == plan.variables[key]
    result = gen.generate(s)
    assert result.story == "New example." and result.question == "What next?"
    assert result.activity == s.pending
    gen.client.chat.assert_called_once_with(model=MODEL, options=OPTIONS, stream=False,
                                            messages=[dict(role="user",content=live.prompt)])
    gen.check_budget.assert_called_once_with(live.prompt, MODEL, OPTIONS)


def test_adaptive_and_retries(gen):
    s = advance(advance(ready("SK2"), 2), 2)
    assert adaptive.band(s.component("C1").chev) == "Beginner"
    p = gen.prepare(s)
    assert p.variables["difficulty_level"] == "True Beginner"
    assert p.variables["character_1"] != p.variables["character_2"]
    first = gen.generate(s)
    assert gen.generate(adaptive.resume(adaptive.snapshot(s), "demo", "SK2")) is first
    assert gen.client.chat.call_count == 1
    s = advance(s, 2)
    assert gen.prepare(s).variables["difficulty_level"] == "Beginner"
    gen.client.chat.return_value = response('{"story":"Second.","question":"Why?"}')
    assert gen.generate(s).story == "Second."
    assert gen.client.chat.call_count == 2


def test_rotation(gen):
    s = ready()
    used = []
    for _ in range(16):
        v = gen.prepare(s).variables
        used.extend([v["teaching_scenario"], v["challenge_scenario"]])
        s = advance(s, 0)
    assert used == gen.scenarios + gen.scenarios[:2]
    assert gen.prepare(ready(learner="other")).variables["teaching_scenario"] == used[0]
    assert gen.prepare(ready("SK2")).variables["teaching_scenario"] == used[2]


@pytest.mark.parametrize("raw", ["", "[]", "bad", "{}", '{"story":"s","question":" "}',
                                  '{"story":2,"question":"q"}','{"story":"s","question":"q","extra":0}'])
def test_invalid_output(gen, raw):
    gen.client.chat.return_value = response(raw)
    s = ready()
    with pytest.raises(GenerationError):
        gen.generate(s)
    assert gen.store.read(s.pending) is None
    assert gen.client.chat.call_count == 1


def test_truncated_and_transport(gen):
    s = ready()
    gen.client.chat.side_effect = [TimeoutError(), response(reason="length"), response()]
    for _ in range(2):
        with pytest.raises(GenerationError):
            gen.generate(s)
    assert gen.generate(s).question == "What next?"
    assert len({c.kwargs["messages"][0]["content"] for c in gen.client.chat.call_args_list}) == 1


def test_invalid_states(gen):
    s = ready(grades=(2,)*6)
    for _ in range(18):
        s = advance(s, 2)
    for state in (s, adaptive.start("demo","SK1")):
        with pytest.raises(ValueError):
            gen.generate(state)
    gen.cases.clear()
    with pytest.raises(ValueError):
        gen.generate(ready())
    gen.client.chat.assert_not_called()


def test_budget_block(gen):
    gen.check_budget.side_effect = ValueError("Too long")
    with pytest.raises(ValueError):
        gen.generate(ready())
    gen.client.chat.assert_not_called()


def test_promotion_drop_and_switch(gen):
    from tests.helpers.adaptive_journey import journey
    seen = []
    for state, _, _after in journey():
        if not state.in_quiz:
            item = gen.generate(state)
            seen.append((item.activity.component, item.activity.assigned))
    assert len(seen) == gen.client.chat.call_count == 44
    assert seen[16:18] == [("C1", "Advanced"), ("C1", "Intermediate")]
    assert seen[25] == ("C2", "Intermediate") and seen[38] == ("C3", "Advanced")


def test_three_chunks():
    from app.modules.stories.generation.context_builder import ContextBuilder
    builder = ContextBuilder()
    rows = [dict(rank=i, chunk_id=str(i), text=f"text {i}") for i in range(1, 4)]
    assert builder.build(rows) == "\n\n".join(builder.build_chunks(rows, 3))
    for bad in (rows[:2], rows + rows[:1], rows[::-1], rows[:2]+[dict(rows[2], chunk_id="1")],
                rows[:2]+[dict(rows[2], text=" ")]):
        with pytest.raises(ValueError):
            builder.build(bad)


@pytest.mark.parametrize("field", ["learning_objective", "assessment_objective"])
def test_objective_source(gen, field):
    state = ready()
    a = state.pending
    case = gen.cases[a.skill, a.component, a.assigned][0]
    component = gen.configs[a.skill]["components"][a.component]
    case["query"][field] = "RAG-only marker"
    component[field] = "Educational marker"
    plan = gen.prepare(state)
    assert plan.variables[field] == "Educational marker" and "RAG-only marker" not in plan.prompt
    for value in ("  ", None, 42):
        component[field] = value
        with pytest.raises(ValueError, match=field):
            gen.prepare(state)
    del component[field]
    with pytest.raises(ValueError, match=field):
        gen.prepare(state)


def test_preview_all_cases(gen, monkeypatch, capsys, tmp_path):
    import random
    from scripts.preview_prompt import main
    monkeypatch.setenv("OLLAMA_MODELS", str(tmp_path))
    monkeypatch.setattr(random, "sample", lambda pool, n: pool[:n])
    monkeypatch.setattr(StoryGenerator, "generate", lambda *_: pytest.fail("inference"))
    for skill, code, level in gen.cases:
        main(["--skill", skill, "--component", code, "--level", level])
        output = capsys.readouterr().out
        a = adaptive.Activity("preview", "synthetic", skill, code, None, level)
        plan = gen._assemble(a, gen.characters[:2], gen.scenarios[:2])
        header, prompt = output.split("FINAL PROMPT\n", 1)
        assert prompt == plan.prompt + "\nEND OF PROMPT\n"
        assert "Prompt Tokens: unavailable" in header and "Prompt Variables: 26" in header
        assert all(x in header for x in [MODEL, skill, code, level, *gen.characters[:2],
                                         *gen.scenarios[:2], *plan.examples, *plan.chunks])
    assert not list(tmp_path.iterdir())


def test_preview_validation(monkeypatch, capsys):
    from scripts.preview_prompt import main
    from app.modules.stories.generation import token_budget
    args = ["--skill", "SK2", "--component", "C1", "--level", "Advanced"]
    for i in (1, 3, 5):
        with pytest.raises(SystemExit) as error:
            main(args[:i] + ["invalid"] + args[i+1:])
        assert error.value.code == 2
    monkeypatch.setattr(token_budget, "count_ollama_chat_tokens", lambda *_: 101)
    main(args)
    assert "Prompt Tokens: 101\n" in capsys.readouterr().out
    monkeypatch.setattr(token_budget, "count_ollama_chat_tokens", lambda *_: 7681)
    with pytest.raises(ValueError, match="exceeded"):
        main(args)


def test_exact_debug_message(monkeypatch, capsys):
    state = ready(learner="private-test-id")
    baseline = None
    for setting, allowed in [(None, True), ("false", True), ("true", False), ("true", True)]:
        monkeypatch.delenv("GENERATION_DEBUG", raising=False)
        if setting:
            monkeypatch.setenv("GENERATION_DEBUG", setting)
        client, sampler = Mock(), Mock()
        sampler.sample.side_effect = lambda pool, n: pool[:n]
        gen = StoryGenerator(client, sampler=sampler, check_budget=Mock(), local_synthetic=allowed)
        gen.prepare = Mock(wraps=gen.prepare)
        def chat(**kwargs):
            text = kwargs["messages"][0]["content"]
            shown = capsys.readouterr().out
            assert shown == (text if allowed and setting == "true" else "")
            assert "private-test-id" not in shown
            return response()
        client.chat.side_effect = chat
        story = gen.generate(state)
        assert gen.generate(state) is story
        gen.prepare.assert_called_once_with(state)
        sampler.sample.assert_called_once()
        client.chat.assert_called_once()
        request = client.chat.call_args.kwargs
        assert request["options"] == OPTIONS and request["stream"] is False
        assert story.activity == state.pending
        if baseline is None:
            baseline = request, story
        assert (request, story) == baseline
        assert not capsys.readouterr().out


def test_debug_terminal_error(gen, monkeypatch):
    import sys
    gen.local_synthetic = True
    monkeypatch.setenv("GENERATION_DEBUG", "true")
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", Mock(write=Mock(side_effect=OSError())))
        assert gen.generate(ready()).story == "New example."
    gen.client.chat.assert_called_once()
