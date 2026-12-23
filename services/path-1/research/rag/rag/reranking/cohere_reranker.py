"""Rerank saved scientific chunks with Cohere; no new retrieval."""
import os

from rag import require
from rag.retrieval.query_builder import build_query as dense_query

MODEL = 'rerank-v4.0-fast'
TOP_K = 3


class Reranker:
    def __init__(self, model=MODEL, client=None, *, approved=False):
        if model != MODEL:
            raise ValueError('Unsupported reranker')
        self.model = model
        if client is None:
            if not approved:
                raise PermissionError("Explicit Cohere approval required")
            import cohere
            from dotenv import load_dotenv
            load_dotenv()
            key = os.getenv('COHERE_API_KEY')
            if not key:
                raise ValueError('COHERE_API_KEY is not set')
            client = cohere.ClientV2(api_key=key)
        self.client = client

    def rerank(self, query, candidates, top_k=3):
        if top_k != 3 or len(candidates) != 5:
            raise ValueError('Invalid top_k for candidate list')
        response = self.client.rerank(
            model=self.model, query=query,
            documents=[chunk['text'] for chunk in candidates], top_n=top_k,
        )
        results = []
        seen = set()
        for rank, item in enumerate(response.results, 1):
            i = item.index
            if type(i) is not int or not 0 <= i < len(candidates) or i in seen:
                raise ValueError('Invalid or repeated Cohere result index')
            seen.add(i)
            chunk = candidates[i].copy()
            chunk['original_rank'] = chunk['rank']
            chunk['rank'] = rank
            chunk['rerank_score'] = float(item.relevance_score)
            results.append(chunk)
        if len(results) != top_k:
            raise ValueError('Cohere returned an unexpected number of chunks')
        return results


def build_query(q):
    return '\n'.join([
        q['query'],
        f"Skill: {q['skill_name']}",
        f"Component: {q['component_name']}",
        f"Learning Objective: {q['learning_objective']}",
        f"Assessment Objective: {q['assessment_objective']}",
        f"Difficulty Level: {q['difficulty_level']}",
    ])


def validate_case(case, output):
    require(output["test_case_id"] == case["test_case_id"] and output["query"] == case["query"]
            and output["rerank_query"] == build_query(case["query"])
            and output["dense_query"] == case["dense_query"] == dense_query(case["query"])
            and output["original_top_k"] == 5 and output["top_k"] == TOP_K
            and output["reranker_model"] == MODEL == "rerank-v4.0-fast", "Rerank input mismatch")
    five = case["retrieved_chunks"]
    three = output["retrieved_chunks"]
    require(output["original_chunk_ids"] == [x["chunk_id"] for x in five], "Candidate order")
    require(len(three) == len({x["chunk_id"] for x in three}) == TOP_K == 3, "Rerank length")
    for rank, doc in enumerate(three, 1):
        pos = doc["original_rank"]
        require(1 <= pos <= 5 and doc == dict(five[pos-1], rank=rank, original_rank=pos,
                                              rerank_score=doc["rerank_score"])
                and 0 <= doc["rerank_score"] <= 1, "Invalid selected passage")
    scores = [x["rerank_score"] for x in three]
    require(scores == sorted(scores, reverse=True), "Reranking order")


