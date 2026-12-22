"""Internal story generation. Only trusted pending activities enter this module."""
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import json
import random
import sys

from app.core.config import SERVICE_ROOT, generation_debug, ollama_settings
from app.modules.assessments.scoring import rubric, rubric_version
from app.modules.progress.adaptive import Activity, LEVELS, State
from app.modules.stories.activities import ActivityStore, MemoryActivityStore, Selection, Story

from .context_builder import ContextBuilder
from .context_loader import load_contexts
from .input_selector import select_characters, select_scenarios, select_examples
from .model_config import MODEL, OPTIONS, STREAM
from .output_parser import OutputParser
from .prompt_builder import PromptBuilder, format_examples

PROMPTS = "generation/prompts/"


def budget(prompt, model, options):
    from .token_budget import validate_context_budget
    return validate_context_budget(prompt, model, options)


def local_client():
    from ollama import Client
    settings = ollama_settings()
    return Client(host=settings.url, timeout=settings.timeout, trust_env=False)


class GenerationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Plan:
    activity: Activity
    variables: dict
    examples: tuple
    chunks: tuple
    prompt: str


class StoryGenerator:
    def __init__(self, client, *, sampler=None, check_budget=budget, store: ActivityStore | None = None,
                 local_synthetic: bool = False):
        self.local_synthetic = local_synthetic is True
        self.client = client
        self.check_budget = check_budget
        self.sampler = sampler or random
        self.store = store if store is not None else MemoryActivityStore()
        self.cases = {}
        self.templates = {}
        self.configs = {}
        self.builder = PromptBuilder()
        hashes = json.loads((SERVICE_ROOT / "docs/assets.json").read_bytes())

        def read(path):
            data = (SERVICE_ROOT / path).read_bytes()
            if sha256(data).hexdigest() != hashes[path]:
                raise ValueError(f"Unverified generation asset: {path}")
            if path.endswith(".txt"):
                return data.decode("utf-8-sig").replace("\r\n", "\n")
            return json.loads(data)

        self.rules = read(PROMPTS + "Final_Component_Requirements.json")
        self.characters = read("generation/pools/character_pool.json")["characters"]
        self.scenarios = read("generation/pools/scenario_pool.json")["scenarios"]
        if len(set(self.scenarios)) != len(self.scenarios) or len(self.scenarios) != 30:
            raise ValueError("Invalid scenario pool")
        if len(set(self.characters)) != len(self.characters) or len(self.characters) < 20:
            raise ValueError("Invalid character pool")
        contexts = load_contexts(SERVICE_ROOT)
        for i in (1, 2):
            skill = f"SK{i}"
            self.templates[skill] = read(PROMPTS + f"Final_Prompt_for_Skill_{i}.txt")
            self.configs[skill] = read(f"generation/educational_configs/{skill}_educational_config.json")
            if i == 1:
                examples = read("generation/examples/SK1_4shot_examples.json")["examples"]
            else:
                examples = read("generation/examples/SK2_4shot_examples.json")
                for n, ex in enumerate(examples, 1):
                    ex["example_id"] = f"SK2_E{n:02}"
            if len(examples) != 48 or len({e["example_id"] for e in examples}) != 48:
                raise ValueError("Invalid example bank")
            for code, level in product(("C1", "C2", "C3"), LEVELS):
                key = (skill, code, level)
                case = contexts[key]
                selected = select_examples(examples, key)
                chunks = ContextBuilder().build_chunks(case["retrieved_chunks"])
                self.cases[key] = (case, selected, chunks)

    def _assemble(self, activity, names, scenarios):
        skill, code = activity.skill, activity.component
        key = skill, code, activity.assigned
        if key not in self.cases:
            raise ValueError(f"No frozen context for {key}")
        case, examples, chunks = self.cases[key]
        selection = dict(character_1=names[0], character_2=names[1],
                         teaching_scenario=scenarios[0], challenge_scenario=scenarios[1],
                         difficulty_examples=format_examples(examples))
        variables = self.builder.prepare_variables(case, self.configs[skill], chunks, selection)
        rules = self.rules[skill]
        variables["component_requirements"] += "\n\n" + rules[code]
        template = self.templates[skill]
        fields = self.builder.PLACEHOLDER.findall(template)
        if len(fields) != 26 or set(fields) != set(variables) or len(variables) != 26:
            raise ValueError("Invalid final prompt variables")
        prompt = self.builder.render(template, variables)
        if ("{{" in prompt or prompt.count(rules[code]) != 1
                or sum(rule in prompt for rule in rules.values()) != 1):
            raise ValueError("Component rule mismatch")
        return Plan(activity, variables, tuple(e["example_id"] for e in examples),
                    tuple(c["chunk_id"] for c in case["retrieved_chunks"]), prompt)

    def prepare(self, state: State):
        a = state.pending
        if a is None or state.in_quiz:
            raise ValueError("No pending adaptive story")

        def choose(offset):
            return Selection(a, select_characters(self.characters, self.sampler),
                             select_scenarios(self.scenarios, offset))

        selection = self.store.reserve(a, choose)
        return self._assemble(a, selection.names, selection.scenarios)

    def generate(self, state: State) -> Story:
        a = state.pending
        if a is None or state.in_quiz:
            raise ValueError("No pending adaptive story")
        with self.store.guard(a):
            saved = self.store.read(a)
            if saved is not None:
                return saved
            plan = self.prepare(state)
            version = rubric_version(rubric(a.skill, a.component), a.component)
            self.check_budget(plan.prompt, MODEL, OPTIONS.copy())
            if self.local_synthetic and generation_debug():
                try:
                    sys.stdout.write(plan.prompt)
                    sys.stdout.flush()
                except Exception:
                    pass  # Terminal failures must not interrupt generation.
            try:
                response = self.client.chat(model=MODEL, messages=[dict(role="user", content=plan.prompt)],
                                            options=OPTIONS.copy(), stream=STREAM)
            except Exception as exc:
                raise GenerationError("Local Ollama request failed") from exc
            if response.done_reason != "stop" or not response.done:
                raise GenerationError("Incomplete generation")
            parsed = OutputParser().parse(response.message.content)
            if parsed["status"] != "success":
                raise GenerationError(parsed["error"])
            story = Story(a, parsed["story"], parsed["question"],
                          sha256(plan.prompt.encode()).hexdigest(), MODEL,
                          response.prompt_eval_count, response.eval_count, version)
            self.store.publish(story)
            return story
