"""Explicit offline stages. All new artifacts live below storage/rag/<run>."""
import argparse
from hashlib import sha256
import json
import re
import time

from config.paths import PROJECT_ROOT, PROCESSED_DATA_DIR
from rag.retrieval.dense_retriever import fingerprint, retrieve, validate_five
from rag import require
from rag.reranking.cohere_reranker import (
    validate_case, MODEL as RERANK_MODEL, TOP_K, build_query as educational,
)

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


SOURCES = {"SK1": ("SK1_chunks.json", "gte_base"),
           "SK2": ("SK2_chunks.json", "sk2_gte_base")}
MODEL = "thenlper/gte-base"


def prepare(skill, directory=PROCESSED_DATA_DIR):
    filename, collection = SOURCES[skill]
    chunks = json.loads((directory / filename).read_text(encoding="utf-8-sig"))
    if not chunks or any(c["metadata"]["skill_id"] != skill for c in chunks):
        raise ValueError(f"Invalid source for {skill}")
    if len({c["chunk_id"] for c in chunks}) != len(chunks):
        raise ValueError("Duplicate chunk IDs")
    return collection, chunks


QUERY_FILES = {s: f"{s}_queries.json" for s in SOURCES}
LEVELS = ("True Beginner", "Beginner", "Intermediate", "Advanced")
SETTINGS = dict(model=MODEL, normalized=True, dimensions=768, distance="cosine",
                query_template="concise_construct_v1", retrieval="Dense", top_k=5)
SPLIT = dict(size=500, overlap=50, limit=512, tokenizer="BAAI/bge-base-en-v1.5",
             other_checks=["intfloat/e5-base-v2", MODEL])


def write(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)


def folder(name, create=False):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
        raise ValueError("Expected a single run name")
    path = PROJECT_ROOT / "storage" / "rag" / name
    if create:
        # On Windows, resolving a missing run while its parents appear can retain
        # the extended path prefix. Verify each shared parent before descending.
        for parent in (path.parent.parent, path.parent):
            parent.mkdir(exist_ok=True)
            require(parent.resolve(strict=True) == parent, "Unsafe run directory")
    require(path.resolve() == path, "Unsafe run directory")
    if create:
        path.mkdir(exist_ok=False)
    else:
        if not path.is_dir():
            raise FileNotFoundError(path)
        for item in path.rglob("*"):
            require(item.resolve() == item, "Linked artifact")
    return path


def papers():
    raw = PROJECT_ROOT / "data/rag/raw"
    return {p.relative_to(raw).as_posix(): digest(p) for skill in SOURCES
            for p in sorted((raw / skill).rglob("*.pdf"))}


def chunks(name, builder=None):
    if builder is None:
        from rag.ingestion.chunker import build
        builder = build
    root = folder(name, create=True)
    sources = papers()
    require(bool(sources), "Missing raw corpus")
    for skill in SOURCES:
        builder(skill, PROJECT_ROOT / "data/rag/raw", root)
    require(sources == papers(), "PDFs changed during preparation")
    write(root / "corpus.json", dict(pdfs=sources, split=SPLIT, chunks={
        skill: digest(root / file) for skill, (file, _) in SOURCES.items()}))


def corpus(root, skill):
    manifest = read(root / "corpus.json")
    path = root / SOURCES[skill][0]
    require(manifest["split"] == SPLIT and digest(path) == manifest["chunks"][skill],
            "Invalid corpus provenance")
    collection, rows = prepare(skill, root)
    return collection, {c["chunk_id"]: c for c in rows}


def engines():
    from rag.embeddings.embedder import Embedder
    from rag.vector_store.chroma_store import ChromaVectorStore
    return Embedder, ChromaVectorStore


def index(name, factories=None):
    root = folder(name)
    target = root / "index"
    target.mkdir()
    embed, store = factories or engines()
    model = embed(model_name=MODEL)
    hashes = {}
    for skill in SOURCES:
        collection, docs = corpus(root, skill)
        db = store(collection_name=collection, db_path=target)
        require(db.count() == 0, "Collection is not empty")
        vectors = model.embed_documents([d["text"] for d in docs.values()])
        require(len(vectors) == len(docs) and all(len(v) == 768 for v in vectors), "Wrong GTE shape")
        db.add(vectors, list(docs.values()))
        require(db.count() == len(docs), "Wrong count")
        hashes[collection] = fingerprint(db, docs)
    write(root / "index.json", dict(settings=SETTINGS, corpus=digest(root / "corpus.json"), vectors=hashes))


def inputs(root, skill):
    collection, docs = corpus(root, skill)
    manifest = read(root / "index.json")
    require(manifest["settings"] == SETTINGS and manifest["corpus"] == digest(root / "corpus.json"),
            "Wrong index manifest")
    path = PROJECT_ROOT / "data/rag/queries" / QUERY_FILES[skill]
    data = read(path)
    qs = data["queries"] if skill == "SK1" else data
    start = 1 if skill == "SK1" else 13
    require([q["test_scenario_id"] for q in qs] == [f"TC{i:02}" for i in range(start, start+12)]
            and all(q["skill_id"] == skill for q in qs)
            and {(q["component_id"], q["difficulty_level"]) for q in qs} ==
            {(c, level) for c in ("C1","C2","C3") for level in LEVELS}, "Invalid query coverage")
    header = dict(skill_id=skill, collection=collection, settings=SETTINGS, query_sha256=digest(path),
                  index_sha256=digest(root / "index.json"), vectors=manifest["vectors"][collection])
    return header, docs, qs


def dense(name, factories=None):
    root = folder(name)
    target = root / "index"
    require(target.is_dir() and (root / "index.json").is_file(), "Missing built index")
    output = root / "dense"
    output.mkdir()
    embed, store = factories or engines()
    model = embed(model_name=MODEL)
    for skill in SOURCES:
        header, docs, qs = inputs(root, skill)
        data = retrieve(model, store, target, header, docs, qs)
        write(output / (skill + ".json"), data)
    write(root / "dense.json", {s:digest(output / (s+".json")) for s in SOURCES})


def load_five(root, skill):
    path = root / "dense" / (skill+".json")
    require(digest(path) == read(root / "dense.json")[skill], "Changed Top-5")
    data = read(path)
    validate_five(data, inputs(root, skill))
    return data


def rerank(name, reranker, pause=time.sleep):
    root = folder(name)
    sources = {s:load_five(root, s) for s in SOURCES}
    output = root / "contexts"
    output.mkdir()
    first = True
    for skill, source in sources.items():
        cases = []
        for case in source["test_cases"]:
            query = educational(case["query"])
            five = case["retrieved_chunks"]
            if not first:
                pause(7)
            first = False
            three = reranker.rerank(query, five, TOP_K)
            result = dict(case, original_chunk_ids=[c["chunk_id"] for c in five], original_top_k=5,
                          top_k=TOP_K, rerank_query=query, reranker_model=RERANK_MODEL, retrieved_chunks=three)
            validate_case(case, result)
            cases.append(result)
        write(output / (skill+".json"), dict(source, test_cases=cases, top_k=3, original_top_k=5,
              candidate_file_sha256=digest(root/"dense"/(skill+".json")),
              reranker_model=RERANK_MODEL, reranking_query_version="educational-v1"))
    write(root / "contexts.json", {s:digest(output / (s+".json")) for s in SOURCES})


def verify(name):
    root = folder(name)
    for skill in SOURCES:
        five = load_five(root, skill)
        path = root / "contexts" / (skill+".json")
        require(digest(path) == read(root/"contexts.json")[skill], "Changed Top-3")
        out = read(path)
        require(out["source"] == five["source"] and out["top_k"] == 3 and out["original_top_k"] == 5
                and out["candidate_file_sha256"] == digest(root/"dense"/(skill+".json"))
                and out["reranker_model"] == RERANK_MODEL == "rerank-v4.0-fast"
                and out["reranking_query_version"] == "educational-v1", "Wrong Top-3 metadata")
        for src, dest in zip(five["test_cases"],out["test_cases"],strict=True):
            validate_case(src,dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("chunks","index","dense","verify"))
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    {"chunks":chunks,"index":index,"dense":dense,"verify":verify}[args.stage](args.run)
    print(args.stage, args.run, "OK")


if __name__ == "__main__":
    main()
