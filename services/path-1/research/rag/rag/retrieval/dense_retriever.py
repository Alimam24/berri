from hashlib import sha256
import struct
import math
from .query_builder import build_query
from rag import require


def fingerprint(db, docs):
    require(db.collection.configuration["hnsw"]["space"] == "cosine", "Expected cosine")
    saved = db.collection.get(include=["documents", "metadatas", "embeddings"])
    require(len(saved["ids"]) == len(docs) and set(saved["ids"]) == set(docs), "Wrong collection")
    h = sha256()
    for cid, text, meta, vector in sorted(zip(*(saved[k] for k in
            ("ids", "documents", "metadatas", "embeddings")), strict=True)):
        doc = docs[cid]
        require(text == doc["text"] and meta == {k:v for k,v in doc["metadata"].items() if v is not None},
                "Stored content mismatch")
        require(len(vector) == 768 and abs(math.hypot(*vector)-1) <= .001, "Invalid GTE vector")
        h.update(cid.encode())
        h.update(struct.pack("<768f", *vector))
    return h.hexdigest()


def validate_five(data, inputs_for_skill):
    header, docs, qs = inputs_for_skill
    require(data["source"] == header and data["top_k"] == 5, "Dense provenance mismatch")
    for q, case in zip(qs, data["test_cases"], strict=True):
        require(case["query"] == q and case["dense_query"] == build_query(q)
                and case["test_case_id"] == q["test_scenario_id"] and case["top_k"] == 5
                and case["retrieval_method"] == "GTE-base + Dense", "Wrong dense query")
        five = case["retrieved_chunks"]
        require(len(five) == len({c["chunk_id"] for c in five}) == 5, "Expected five distinct hits")
        scores = case["dense_scores"]
        require(len(scores) == 5 and all(math.isfinite(x) for x in scores)
                and scores == sorted(scores, reverse=True), "Invalid dense order")
        for rank, hit in enumerate(five, 1):
            require(hit == dict(docs[hit["chunk_id"]], rank=rank) and hit["text"].strip()
                    and q["component_id"] in hit["metadata"]["component_ids"], "Wrong passage")


def retrieve(model, store, target, header, docs, qs):
    skill = header["skill_id"]
    expected = {"SK1": "gte_base", "SK2": "sk2_gte_base"}[skill]
    require(header["collection"] == expected, "Wrong skill collection")
    db = store(collection_name=header["collection"], db_path=target)
    require(fingerprint(db, docs) == header["vectors"], "Index changed")
    cases = []
    for q in qs:
        text = build_query(q)
        vector = model.embed_query(text)
        require(len(vector) == 768 and abs(math.hypot(*vector)-1) <= .001, "Invalid query vector")
        hits = db.search(vector, skill, q["component_id"], top_k=5)
        five = [dict(docs[h["chunk_id"]], rank=n) for n,h in enumerate(hits,1)]
        cases.append(dict(test_case_id=q["test_scenario_id"], query=q, dense_query=text,
                          retrieval_method="GTE-base + Dense", top_k=5, retrieved_chunks=five,
                          dense_scores=[h["score"] for h in hits]))
    data = dict(source=header, top_k=5, test_cases=cases)
    validate_five(data, (header, docs, qs))
    return data
