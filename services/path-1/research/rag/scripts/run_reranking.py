"""Shared educational-v1 query and explicit, offline-only Cohere entry."""
import argparse

from rag.reranking.cohere_reranker import Reranker


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    parser.add_argument("--approve-cohere", required=True, action="store_true")
    args = parser.parse_args()
    from rag.pipeline import rerank, verify
    rerank(args.run, Reranker(approved=args.approve_cohere))
    verify(args.run)


if __name__ == "__main__":
    main()
