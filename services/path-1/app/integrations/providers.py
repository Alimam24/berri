"""Explicit provider boundary. Never substitute simulated grades or stories."""
import httpx

from app.core.config import ollama_settings
from app.modules.assessments import scoring
from app.modules.stories.activities import MemoryActivityStore
from app.modules.stories.generation.service import StoryGenerator


class Providers:
    def __init__(self, config):
        self.key = config.get("JEV_API_KEY")
        self.settings = ollama_settings(config)

    def grade(self, quiz, number, answer, story=None, component=None):
        with httpx.Client(timeout=30, trust_env=False) as client:
            if story is None:
                question = quiz["questions_data"][number]
                return scoring.evaluate(quiz["skill"], question["id"], answer,
                                        submitted=True, client=client, key=self.key)
            spec = scoring.rubric(quiz["skill"], component)
            if scoring.rubric_version(spec, component) != story["rubric"]:
                return scoring.Result("INVALID_INPUT")
            context = dict(component_id=component, story=story["story"],
                           assessment_question=story["question"])
            return scoring._evaluate(context, spec, answer, client, self.key)

    def generate(self, state, offset):
        class Rotation(MemoryActivityStore):
            def reserve(self, activity, choose):
                return super().reserve(activity, lambda _: choose(offset))

        from ollama import Client
        client = Client(host=self.settings.url, timeout=self.settings.timeout, trust_env=False)
        try:
            return StoryGenerator(client, store=Rotation()).generate(state)
        finally:
            client.close()
