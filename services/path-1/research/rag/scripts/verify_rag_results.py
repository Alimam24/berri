"""Verify frozen SK1/SK2 RAG results, queries, ranks and source hashes offline."""
from pathlib import Path

from rag.pipeline import read, digest
from rag import require
from rag.reranking.cohere_reranker import validate_case, MODEL, TOP_K

ROOT = Path(__file__).resolve().parents[1]
HISTORICAL = {
    "data/processed/chunks.json": "data/rag/processed/SK1_chunks.json",
    "data/rag_evaluation_queries.json": "data/rag/queries/SK1_queries.json",
    "data/results/exp_05_gte_dense.json": "docs/rag/SK1_gte_dense_summary.json",
    "data/processed/sk2_chunks.json": "data/rag/processed/SK2_chunks.json",
    "data/sk2_rag_evaluation_query_records.json": "data/rag/queries/SK2_queries.json",
    "data/results/exp_05_gte_dense_sk2.json": "docs/rag/SK2_gte_dense_summary.json"
}
EXPERIMENTS = {"EXP-G11": "SK1", "EXP-G12": "SK2"}


def candidates(experiment):
    skill = EXPERIMENTS[experiment]
    keys = [k for k, path in HISTORICAL.items() if skill in path]
    paths = {ROOT / HISTORICAL[k]: k for k in keys}
    source, chunks, questions = [next(p for p in paths if p.parent.name == name)
                                 for name in ("rag", "processed", "queries")]
    result = read(source)
    require(result["skill_id"] == EXPERIMENTS[experiment] and result["experiment_id"] == "EXP-05"
            and result["embedding_model"] == "thenlper/gte-base"
            and result["retrieval_configuration"]["query_template"] == "concise_construct_v1"
            and result["retrieval_configuration"]["retrieval_method"] == "Dense", "Unexpected retrieval")
    for path in (chunks, questions):
        require(digest(path) == result["input_sha256"][paths[path]], str(path))
    docs = {x["chunk_id"]: x for x in read(chunks)}
    data = read(questions)
    qs = data["queries"] if skill == "SK1" else data
    start = 1 if skill == "SK1" else 13
    require(len(qs) == 12, "Expected 12 queries")
    cases = []
    for i, (q, ranking) in enumerate(zip(qs, result["queries"], strict=True), start):
        sid = f"TC{i:02}"
        ids = ranking["retrieved_ids"]
        require(q["test_scenario_id"] == ranking["test_scenario_id"] == sid
                and len(set(ids)) == len(ids) == 5 and q["skill_id"] == result["skill_id"]
                and q["component_id"] == ranking["component_id"]
                and q["difficulty_level"] == ranking["difficulty_level"], sid)
        five = []
        for rank, cid in enumerate(ids, 1):
            doc = docs[cid]
            meta = doc["metadata"]
            require(meta["skill_id"] == q["skill_id"] and q["component_id"] in meta["component_ids"]
                    and doc["text"].strip(), cid)
            five.append(dict(doc, rank=rank))
        cases.append(dict(test_case_id=sid, query=q, dense_query=ranking["query_text"],
                          retrieval_method="GTE-base + Dense", top_k=5, retrieved_chunks=five))
    return dict(experiment_id=experiment, skill_id=result["skill_id"], source_experiment_id="EXP-05",
                query_template="concise_construct_v1", top_k=5, test_cases=cases,
                source_sha256={paths[p]:digest(p) for p in (source, chunks, questions)})


def verify_frozen():
    """Verify the two authoritative transfers locally. Never contact Cohere."""
    manifest = read(ROOT / "docs/assets.json")
    for current in HISTORICAL.values():
        require(digest(ROOT / current) == manifest[current], current)
    for exp in EXPERIMENTS:
        folder = ROOT / "data/rag/results" / EXPERIMENTS[exp]
        before = folder / "retrieved_top5_chunks.json"
        after = folder / "cohere_reranked_top3_chunks.json"
        for path in (before, after):
            require(digest(path) == manifest[path.relative_to(ROOT).as_posix()], "Context digest")
        source = candidates(exp)
        require(source == read(before), "Dense source mismatch")
        result = read(after)
        require(result == dict(source, original_top_k=5, top_k=TOP_K, reranker_model=MODEL,
                               reranking_query_version="educational-v1", test_cases=result["test_cases"],
                               candidate_file_sha256=digest(before)), "Transfer metadata mismatch")
        for case, selected in zip(source["test_cases"], result["test_cases"], strict=True):
            validate_case(case, selected)


if __name__ == "__main__":
    verify_frozen()
    print("G11/G12 verified without retrieval or reranking")
