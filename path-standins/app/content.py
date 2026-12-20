"""Loads the fixed content files in path-standins/data (skills, rubrics, challenges, sample stories)."""
import json
from functools import lru_cache

from . import config


def _read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@lru_cache
def skills() -> dict:
    """All skills, keyed by id, sorted by 'order'."""
    found = [_read(p) for p in sorted((config.DATA_DIR / "skills").glob("*.json"))]
    found.sort(key=lambda s: s.get("order", 99))
    return {s["id"]: s for s in found}


def skill(skill_id: str):
    return skills().get(skill_id)


def rubric(skill_id: str):
    """The team's rubric for a skill, or None if it has not been added yet."""
    path = config.DATA_DIR / "rubrics" / f"{skill_id}.json"
    return _read(path) if path.exists() else None


@lru_cache
def challenges() -> list:
    return _read(config.DATA_DIR / "challenges.json")["challenges"]


def challenge(challenge_id: str):
    return next((c for c in challenges() if c["id"] == challenge_id), None)


@lru_cache
def sample_stories() -> list:
    return _read(config.DATA_DIR / "stories" / "sample_stories.json")["stories"]


def clear_cache():
    skills.cache_clear()
    challenges.cache_clear()
    sample_stories.cache_clear()
