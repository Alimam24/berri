from types import SimpleNamespace as NS
from unittest.mock import Mock
import sys

import pytest
from rag import pipeline as rag
from scripts.verify_rag_results import verify_frozen
from rag.reranking.cohere_reranker import Reranker


def test_frozen_chain():
    verify_frozen()


@pytest.mark.parametrize("name", ["../data", "abc/def", "C:\\data", ".", ""])
def test_no_external_outputs(name):
    with pytest.raises(ValueError):
        rag.folder(name, True)


def test_pipeline(tmp_path, monkeypatch):
    import pymupdf
    from transformers import AutoTokenizer
    tokenizer = Mock(return_value=NS(encode=lambda text, **kw: text.split()))
    monkeypatch.setattr(AutoTokenizer, "from_pretrained", tokenizer)
    monkeypatch.setattr(rag, "PROJECT_ROOT", tmp_path)
    n = 0
    for skill, filename in rag.QUERY_FILES.items():
        records = []
        for component in ("C1", "C2", "C3"):
            path = tmp_path / "data/rag/raw" / skill / component
            path.mkdir(parents=True)
            for i in range(5):
                with pymupdf.open() as pdf:
                    pdf.new_page().insert_text((72,120), f"The children share ideas and listen carefully in group {skill} {component} number {i}.")
                    pdf.save(path / f"{i}.pdf")
            for level in rag.LEVELS:
                n += 1
                records.append(dict(test_scenario_id=f"TC{n:02}", skill_id=skill, skill_name=skill,
                    component_id=component, component_name=component, difficulty_level=level,
                    learning_objective="listen", assessment_objective="share",
                    query="Target Age Group: 7\n\nRetrieval Objective: group work"))
        (tmp_path/"data/rag/queries").mkdir(exist_ok=True)
        rag.write(tmp_path / "data/rag/queries" / filename, {"queries":records} if skill=="SK1" else records)

    rag.chunks("demo")
    assert [c.args[0] for c in tokenizer.call_args_list] == [
        "BAAI/bge-base-en-v1.5", "intfloat/e5-base-v2", "thenlper/gte-base"] * 2
    root = rag.folder("demo")
    with pytest.raises(FileExistsError):
        rag.chunks("demo")
    with pytest.raises(ValueError, match="Missing built"):
        rag.dense("demo")
    collections = {}
    models = []
    searches = []
    unit = [1.] + [0.] * 767

    class Encoder:
        def __init__(self, model_name):
            models.append(model_name)

        def embed_documents(self, texts):
            return [unit] * len(texts)

        def embed_query(self, text):
            assert "Retrieval Objective:" not in text and "(" in text
            return unit

    class Store:
        configuration = {"hnsw":{"space":"cosine"}}

        def __init__(self, collection_name, db_path):
            assert db_path == root / "index"
            self.collection = self
            self.rows = collections.setdefault(collection_name, {})

        def count(self):
            return len(self.rows)

        def add(self, vectors, docs):
            for v, d in zip(vectors, docs, strict=True):
                self.rows[d["chunk_id"]] = (d["text"], {k:x for k,x in d["metadata"].items() if x is not None}, v)

        def get(self, include):
            return dict(ids=list(self.rows), **dict(zip(include, zip(*self.rows.values()), strict=True)))

        def search(self, vector, skill, component, top_k):
            assert top_k == 5 and vector == unit
            searches.append((skill, component))
            return [dict(chunk_id=k, score=1-i/100) for i,(k,(_,m,_)) in enumerate(self.rows.items())
                    if component in m["component_ids"] and m["skill_id"] == skill][:top_k]

    engines = Encoder, Store
    rag.index("demo", engines)
    with pytest.raises(FileExistsError):
        rag.index("demo", engines)
    assert set(collections) == {"gte_base", "sk2_gte_base"}
    rag.dense("demo", engines)
    assert models == ["thenlper/gte-base"] * 2 and len(searches) == 24
    client = Mock()
    client.rerank.return_value = NS(results=[NS(index=i, relevance_score=s)
                                            for i,s in [(4,.9),(1,.8),(3,.7)]])
    rag.rerank("demo", Reranker(client=client), pause=lambda _:None)
    rag.verify("demo")
    from rag.context_loader import load_contexts, CONTEXTS
    release = tmp_path / "release"
    (release/"docs").mkdir(parents=True)
    for skill, relative in CONTEXTS.items():
        target = release/relative
        target.parent.mkdir(parents=True)
        target.write_bytes((root/"contexts"/(skill+".json")).read_bytes())
    rag.write(release/"docs/assets.json", {p:rag.digest(release/p) for p in CONTEXTS.values()})
    loaded = load_contexts(release)
    assert len(loaded) == 24
    for case in loaded.values():
        assert [x["original_rank"] for x in case["retrieved_chunks"]] == [5,2,4]
    assert client.rerank.call_count == 24
    for i,skill in enumerate(rag.SOURCES):
        five = rag.load_five(root, skill)["test_cases"]
        path = root / "contexts" / (skill+".json")
        for j, result in enumerate(rag.read(path)["test_cases"]):
            args = client.rerank.call_args_list[i*12+j].kwargs
            assert args == dict(model="rerank-v4.0-fast", top_n=3,
                documents=[c["text"] for c in five[j]["retrieved_chunks"]],
                query=rag.educational(five[j]["query"]))
            assert [c["original_rank"] for c in result["retrieved_chunks"]] == [5,2,4]
    with pytest.raises(FileExistsError):
        rag.rerank("demo", Reranker(client=client))
    path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="Changed Top-3"):
        rag.verify("demo")
    (root/"dense/SK1.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="Changed Top-5"):
        rag.rerank("demo", Reranker(client=client))
    assert client.rerank.call_count == 24

def test_provider_adapters(tmp_path, monkeypatch):
    import runpy
    factory = Mock()
    encoder = Mock()
    monkeypatch.setitem(sys.modules, "sentence_transformers", NS(SentenceTransformer=encoder))
    monkeypatch.setitem(sys.modules, "chromadb", NS(PersistentClient=factory))
    cls = runpy.run_module("rag.embeddings.embedder")["Embedder"]
    model = cls(model_name=rag.MODEL)
    model.embed_query("query")
    model.embed_documents(["passage"])
    encoder.assert_called_once_with("thenlper/gte-base")
    assert [c.kwargs["normalize_embeddings"] for c in encoder.return_value.encode.call_args_list] == [True, True]
    store = runpy.run_module("rag.vector_store.chroma_store")["ChromaVectorStore"]
    monkeypatch.setitem(store.__init__.__globals__, "PROJECT_ROOT", tmp_path)
    index = tmp_path / "storage/rag/demo/index"
    index.mkdir(parents=True)
    for name, path in [("bge_base",index), ("gte_base",tmp_path/"data/rag/chroma_db")]:
        with pytest.raises(ValueError):
            store(collection_name=name, db_path=path)
    db = store(collection_name="sk2_gte_base", db_path=index)
    factory.assert_called_once_with(path=str(index))
    factory.return_value.get_or_create_collection.assert_called_once_with(
        name="sk2_gte_base", embedding_function=None, configuration={"hnsw":{"space":"cosine"}})
    db.collection.query.return_value = {key:[[]] for key in ("ids","distances","documents","metadatas")}
    assert db.search([1.], "SK2", "C2", top_k=5) == []
    params = db.collection.query.call_args.kwargs
    assert params["n_results"] == 5
    assert params["where"] == {"$and":[{"skill_id":"SK2"},{"component_ids":{"$contains":"C2"}}]}


def test_corrupted_index_and_provider():
    collection = Mock(configuration={"hnsw":{"space":"cosine"}})
    docs = {"x":dict(text="text",metadata={"skill_id":"SK1"})}
    collection.get.return_value = dict(ids=["x"], documents=["text"],
        metadatas=[{"skill_id":"SK1"}], embeddings=[[0.]*768])
    with pytest.raises(ValueError, match="vector"):
        rag.fingerprint(NS(collection=collection), docs)
    collection.configuration["hnsw"]["space"] = "l2"
    with pytest.raises(ValueError, match="cosine"):
        rag.fingerprint(NS(collection=collection), docs)
    client = Mock()
    client.rerank.return_value = NS(results=[NS(index=0,relevance_score=.5)]*3)
    with pytest.raises(ValueError, match="repeated"):
        Reranker(client=client).rerank("test", [dict(text="text",rank=i) for i in range(1,6)])


def test_budget_boundary(monkeypatch):
    from generation import token_budget
    from generation.model_config import MODEL, OPTIONS
    monkeypatch.setattr(token_budget, "count_ollama_chat_tokens", lambda *_: 7680)
    assert token_budget.validate_context_budget("prompt", MODEL, OPTIONS)["remaining_tokens"] == 0
    monkeypatch.setattr(token_budget, "count_ollama_chat_tokens", lambda *_: 7681)
    with pytest.raises(ValueError, match="exceeded"):
        token_budget.validate_context_budget("prompt", MODEL, OPTIONS)

def test_run_resolution_has_stable_parents(tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.setattr(rag, "PROJECT_ROOT", tmp_path)
    run = tmp_path / "storage/rag/second"
    resolve = Path.resolve
    observed = []

    def observe(path, *args, **kwargs):
        if path == run:
            observed.append(path.parent.is_dir())
        return resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", observe)
    assert rag.folder("second", create=True) == run
    assert observed and all(observed)
    with pytest.raises(FileExistsError):
        rag.folder("second", create=True)
    assert rag.folder("second") == run


@pytest.mark.parametrize("relative", ["storage", "storage/rag", "storage/rag/first",
                                      "storage/rag/first/artifact"])
def test_redirected_run_rejected(tmp_path, monkeypatch, relative):
    project = tmp_path / "project"
    target = tmp_path / "outside"
    target.mkdir()
    link = project / relative
    link.parent.mkdir(parents=True)
    monkeypatch.setattr(rag, "PROJECT_ROOT", project)
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)
    try:
        if link.name != "artifact":
            with pytest.raises(ValueError, match="Unsafe run directory"):
                rag.folder("first", create=True)
        with pytest.raises(ValueError, match="Unsafe run directory|Linked artifact"):
            rag.folder("first")
        assert not list(target.iterdir())
    finally:
        if sys.platform == "win32":
            link.rmdir()
        else:
            link.unlink()


def test_concurrent_reservations(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    monkeypatch.setattr(rag, "PROJECT_ROOT", tmp_path)

    def reserve(name):
        try:
            return rag.folder(name, create=True)
        except FileExistsError:
            return None

    with ThreadPoolExecutor(max_workers=3) as pool:
        a, b, other = pool.map(reserve, ["first", "first", "second"])
    assert (a is None) != (b is None)
    assert (a or b) == rag.folder("first") != other == rag.folder("second")
    with pytest.raises(ValueError, match="Missing built"):
        rag.dense("second")
    rag.write(other/"SK1_chunks.json", [dict(metadata=dict(skill_id="SK2"), chunk_id="foreign")])
    with pytest.raises(ValueError, match="Invalid source"):
        rag.prepare("SK1", other)


def test_optimized_queries():
    from copy import deepcopy
    from rag.retrieval.query_builder import build_query, CONSTRUCTS
    from scripts.verify_rag_results import candidates, EXPERIMENTS
    for exp in EXPERIMENTS:
        for case in candidates(exp)["test_cases"]:
            q = case["query"]
            original = deepcopy(q)
            text = build_query(q)
            assert q == original and text == case["dense_query"]
            assert CONSTRUCTS[q["skill_id"]][q["component_id"]] in text
            for key in ("learning_objective","assessment_objective","difficulty_level"):
                assert q[key] in text
            assert "Retrieval Objective:" not in text and "Target Age Group:" in text


def test_requires_approval():
    with pytest.raises(PermissionError):
        Reranker()
