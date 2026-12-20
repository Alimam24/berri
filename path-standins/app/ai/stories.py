"""Path 1 story generation. Only a mock generator for now (sample stories).

A real generator (RAG + LLM) must return the same shape and pass validate_story().
"""
from .. import content

MAX_WORDS_PER_SCENE = 30
MOODS = {"neutral", "worried", "idea", "happy"}


def validate_story(story: dict) -> list:
    """Returns a list of problems. Empty list = story follows the design rules."""
    problems = []
    for key in ("title", "characters", "scenes", "question"):
        if not story.get(key):
            problems.append(f"missing {key}")
    scenes = story.get("scenes") or []
    if not 3 <= len(scenes) <= 4:
        problems.append("needs 3 or 4 scenes")
    total = 0
    for i, scene in enumerate(scenes, 1):
        words = len(scene.get("text", "").split())
        total += words
        if words > MAX_WORDS_PER_SCENE:
            problems.append(f"scene {i} has {words} words (max {MAX_WORDS_PER_SCENE})")
        if scene.get("mood") not in MOODS:
            problems.append(f"scene {i} has an unknown mood")
    if scenes and not 60 <= total <= 110:
        problems.append(f"story has {total} words (aim for 70-100)")
    return problems


class StoryGenerator:
    name = "base"

    def generate(self, skill: dict, level, child_name: str, used_template_ids: list) -> dict:  # pragma: no cover
        raise NotImplementedError


class MockStoryGenerator(StoryGenerator):
    """Picks a sample story for the skill, preferring one the child has not read."""

    name = "mock"

    def generate(self, skill, level, child_name, used_template_ids):
        options = [s for s in content.sample_stories() if s["skill_id"] == skill["id"]]
        if not options:
            raise ValueError(f"no sample story for {skill['id']}")
        fresh = [s for s in options if s["id"] not in used_template_ids]
        chosen = (fresh or options)[0]
        story = {k: chosen[k] for k in ("title", "characters", "scenes", "question")}
        story["template_id"] = chosen["id"]
        return story
