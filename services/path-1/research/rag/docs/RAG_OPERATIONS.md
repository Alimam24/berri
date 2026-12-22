# RAG operations | Path 1

## Runtime and transfer

Use Python 3.11 from the project root. requirements/runtime.in covers service dependencies.
Keep the reviewed application, config, the full generation/ tree (including examples and pools), rag/__init__.py,
rag/context_loader.py, scripts/runtime_assets.py and docs/assets.json. Preserve byte encoding and line endings.
The ignored data/ tree needs separate transfer. From an intact release run

    python -m scripts.runtime_assets --export release01

Copy storage/bundles/release01/data/ to a fresh release as data/ using a trusted channel.
Only data/rag/results/{SK1,SK2}/cohere_reranked_top3_chunks.json is exported.
Run python -m scripts.runtime_assets on the destination. Expect 24 verified cases.
Keep credentials, environments and learner storage private. For development restore the full approved
data/ tree and docs/rag/ summaries from a consistent closed snapshot, then run all checks below.

rag.context_loader verifies both files and selects ordered triples by skill, component and assigned level.
Missing or corrupt assets block initialization. Restore the trusted release. No live fallback.
StoryGenerator still binds four examples, scenarios and characters to the activity. Budget validation needs
the local Qwen GGUF and manifest via OLLAMA_MODELS or the default model directory.
G13 references remain in data/results/generated_outputs/official for testing only.

Use the [isolated test commands](../README.md#isolated-tests) for routine runs.
The pytest lines below show the underlying checks.

## Verification

    python -B -m pytest -p no:cacheprovider -q
    python -B -m pytest -p no:cacheprovider -q tests/rag
    python -B -m pip check
    python -B -m scripts.validate_path1_contract
    openapi-spec-validator docs/path-1.openapi.yaml
    python -B -m scripts.verify_rag_results
    python -B -m scripts.runtime_assets

requirements/test.in includes runtime and offline profiles. The standalone OpenAPI validator is optional.
docs/assets.json protects fixed papers, chunks, queries, Chroma files, summaries, Top-5 and Top-3 files,
G13 references, prompts, teaching configuration, examples and pools. Code changes need no rehash.
Keep config/assessment_hashes.json separate. Trust the manifest only from a reviewed release.
scripts.verify_rag_results maps historical keys to current paths, checks EXP-05 against both Top-5
files and checks their ordered Top-3 selections. Ground truth survives only as historical metadata.
No metrics or retrieval are recomputed. The six historical collections under data/rag/chroma_db are
preserved as a frozen archive. Never open them with a writable client.

## Future authorized preparation only

Use requirements/offline.in and provision approved tokenizer/model caches first.
Provide unique data/rag/raw/{SK1,SK2}/{C1,C2,C3}/*.pdf and data/rag/queries/{SK1,SK2}_queries.json
with ordered TC01–12 and TC13–24 records. Use a fresh private single-segment run name.

    python -m rag.pipeline chunks --run future01
    python -m rag.pipeline index --run future01
    python -m rag.pipeline dense --run future01

rag.ingestion loads, parses and cleans PDFs. BGE sets 500/50 boundaries and BGE, E5 and GTE
tokenizers enforce 512. rag.embeddings uses only normalized thenlper/gte-base (768 dimensions).
rag.vector_store writes cosine collections gte_base and sk2_gte_base under storage/rag/future01/index.
rag.retrieval builds concise_construct_v1 and filters by skill and component for Dense Top-5.
Review transfer and cost separately before authorizing Cohere with a securely supplied COHERE_API_KEY.

    python -m scripts.run_reranking --run future01 --approve-cohere
    python -m rag.pipeline verify --run future01

rag.reranking uses educational-v1 with rerank-v4.0-fast. Each stage checks its inputs and writes
a completion manifest last. Keep partial runs for review and use a new name after interruption.
dense/ and contexts/ contain SK1.json and SK2.json. No automatic release. Review provenance,
ranks and reference compatibility separately before approving new contexts or changing trusted hashes.
Only mock provider and synthetic corpus tests were run. Linux packaging and live rebuild remain unverified.
