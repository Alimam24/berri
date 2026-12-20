"""Chooses the AI providers from settings. Add real providers here later.

Example for a real text model:
    class MyModel(LLMClient):
        name = "mymodel"
        def complete(self, system, prompt):
            ...call the API and return the reply text...
    then add it to TEXT_MODELS below and set BERRI_TEXT_PROVIDER=mymodel.
"""
from .. import config
from .drawing import MockDrawingEvaluator
from .evaluation import AnswerEvaluator
from .llm import MockLLM
from .stories import MockStoryGenerator

TEXT_MODELS = {"mock": MockLLM}
STORY_GENERATORS = {"mock": MockStoryGenerator}
DRAWING_EVALUATORS = {"mock": MockDrawingEvaluator}


def _pick(registry, name, kind):
    if name not in registry:
        raise RuntimeError(f"Unknown {kind} provider '{name}'. Known: {', '.join(registry)}")
    return registry[name]()


def answer_evaluator() -> AnswerEvaluator:
    return AnswerEvaluator(_pick(TEXT_MODELS, config.TEXT_PROVIDER, "text"))


def story_generator():
    return _pick(STORY_GENERATORS, config.STORY_PROVIDER, "story")


def drawing_evaluator():
    return _pick(DRAWING_EVALUATORS, config.DRAWING_PROVIDER, "drawing")


def provider_names() -> dict:
    return {"text": config.TEXT_PROVIDER, "story": config.STORY_PROVIDER, "drawing": config.DRAWING_PROVIDER}
