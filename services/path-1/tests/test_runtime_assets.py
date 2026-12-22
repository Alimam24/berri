import json
from hashlib import sha256

from app.core.config import SERVICE_ROOT
from app.modules.stories.generation.service import StoryGenerator
from app.modules.stories.generation.context_loader import CONTEXTS


def test_runtime_assets_and_contexts():
    assets = json.loads((SERVICE_ROOT / "docs/assets.json").read_bytes())
    assert {k for k in assets if k.startswith("data/")} == set(CONTEXTS.values())
    for path, digest in assets.items():
        assert path.startswith(("generation/", "data/rag/results/"))
        assert sha256((SERVICE_ROOT / path).read_bytes()).hexdigest() == digest
    gen = StoryGenerator(None)
    assert len(gen.cases) == 24
    for context, examples, _ in gen.cases.values():
        assert len(context["retrieved_chunks"]) == 3
        assert len(examples) == 4
