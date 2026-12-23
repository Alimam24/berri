"""Read the released triples without importing offline preparation."""
from hashlib import sha256
from itertools import product
import json

CONTEXTS = {s: f"data/rag/results/{s}/cohere_reranked_top3_chunks.json" for s in ("SK1", "SK2")}
LEVELS = ("True Beginner", "Beginner", "Intermediate", "Advanced")


def load_contexts(root):
    manifest = json.loads((root / "docs/assets.json").read_bytes())
    cases = {}
    for skill, path in CONTEXTS.items():
        data = (root / path).read_bytes()
        if sha256(data).hexdigest() != manifest.get(path):
            raise ValueError(f"Unverified generation asset: {path}")
        payload = json.loads(data)
        if payload["top_k"] != 3 or len(payload["test_cases"]) != 12:
            raise ValueError("Incomplete context file")
        for case in payload["test_cases"]:
            q = case["query"]
            key = (q["skill_id"], q["component_id"], q["difficulty_level"])
            hits = case["retrieved_chunks"]
            if (key in cases or key[0] != skill or case["top_k"] != 3
                    or [c["rank"] for c in hits] != [1, 2, 3]
                    or len({c["chunk_id"] for c in hits}) != 3
                    or any(not c["text"].strip() or c["metadata"]["skill_id"] != skill
                           or key[1] not in c["metadata"]["component_ids"] for c in hits)):
                raise ValueError(f"Invalid context for {key}")
            cases[key] = case
    if set(cases) != set(product(CONTEXTS, ("C1", "C2", "C3"), LEVELS)):
        raise ValueError("Incomplete context coverage")
    return cases
