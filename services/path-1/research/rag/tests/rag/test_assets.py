import hashlib
import json
from pathlib import Path
from itertools import product
from rag.pipeline import prepare, MODEL

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8-sig"))


def test_assets():
    for path, digest in read("docs/assets.json").items():
        with (ROOT / path).open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == digest, path


def test_sources_only():
    assert MODEL == "thenlper/gte-base"
    for skill, name, size in [("SK1", "gte_base", 343), ("SK2", "sk2_gte_base", 307)]:
        collection, chunks = prepare(skill)
        assert (collection, len(chunks)) == (name, size)


def test_frozen_contexts():
    keys, ids = [], []
    for group, ref in [("SK1", "A"), ("SK2", "B")]:
        directory = Path("data/rag/results") / group
        for case in read(directory / "cohere_reranked_top3_chunks.json")["test_cases"]:
            q = case["query"]
            keys.append((q["skill_id"], q["component_id"], q["difficulty_level"]))
            chunks = case["retrieved_chunks"]
            assert len({c["chunk_id"] for c in chunks}) == len(chunks) == 3
            ids.extend(c["chunk_id"] for c in chunks)
            base = Path("data/results/generated_outputs/official/EXP-G13-" + ref)
            official = read(base / (case["test_case_id"] + ".json"))
            assert [(c["chunk_id"], c["text"]) for c in chunks] == [
                (c["chunk_id"], c["text"]) for c in official["retrieved_chunks"]]
    levels = ["True Beginner", "Beginner", "Intermediate", "Advanced"]
    assert set(keys) == set(product(["SK1", "SK2"], ["C1", "C2", "C3"], levels))
    assert (len(keys), len(ids), len(set(ids))) == (24, 72, 21)

def test_complete_manifest():
    def unique(pairs):
        assert len(dict(pairs)) == len(pairs)
        return dict(pairs)
    manifest = json.loads((ROOT / "docs/assets.json").read_bytes(), object_pairs_hook=unique)
    expected = set("""generation/pools/character_pool.json generation/pools/scenario_pool.json generation/examples/SK1_4shot_examples.json
generation/examples/SK2_4shot_examples.json generation/educational_configs/SK2_educational_config.json
generation/educational_configs/SK1_educational_config.json generation/prompts/Final_Component_Requirements.json""".split())
    for i in (1, 2):
        s = f"SK{i}"
        expected.update([f"generation/prompts/Final_Prompt_for_Skill_{i}.txt",
                         f"data/rag/processed/{s}_chunks.json", f"data/rag/queries/{s}_queries.json",
                         f"docs/rag/{s}_gte_dense_summary.json", f"data/rag/results/{s}/retrieved_top5_chunks.json",
                         f"data/rag/results/{s}/cohere_reranked_top3_chunks.json"])
    for n in range(1,25):
        group = "A" if n <= 12 else "B"
        expected.add(f"data/results/generated_outputs/official/EXP-G13-{group}/TC{n:02}.json")
    for folder, pattern, count in (("raw","*.pdf",18), ("chroma_db","*",25)):
        files = [p for p in (ROOT/"data/rag"/folder).rglob(pattern) if p.is_file()]
        assert len(files) == count
        expected.update(p.relative_to(ROOT).as_posix() for p in files)
    assert set(manifest) == expected
    assert all(not k.endswith(".py") and (ROOT/k).resolve() == ROOT/k for k in manifest)
