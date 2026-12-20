"""Text model connection (Path 1).

Every text model goes through one small interface: complete(system, prompt) -> str.
To use a real model later, write a class like MockLLM with a real API call inside,
and register it in app/ai/factory.py.
"""
import json
import re


class LLMClient:
    name = "base"

    def complete(self, system: str, prompt: str) -> str:  # pragma: no cover - interface
        raise NotImplementedError


class MockLLM(LLMClient):
    """Pretends to be a model. Scores ONLY by answer length, so results mean nothing.
    It exists to test the pipeline and must never be reported as a real result."""

    name = "mock"

    def complete(self, system: str, prompt: str) -> str:
        match = re.search(r"<child_answer>(.*?)</child_answer>", prompt, re.S)
        scale = re.search(r"SCALE: \[([\d, ]+)\]", prompt)
        allowed = [int(x) for x in scale.group(1).split(",")] if scale else [0, 1, 2]
        words = len((match.group(1) if match else "").split())
        if words < 4:
            score = allowed[0]
        elif words < 12:
            score = allowed[len(allowed) // 2]
        else:
            score = allowed[-1]
        return json.dumps({"score": score, "reason": f"MOCK: scored by length ({words} words)."})
