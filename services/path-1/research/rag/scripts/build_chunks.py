"""Compatibility CLI for isolated RAG preparation."""
import argparse
from rag.pipeline import chunks

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    chunks(parser.parse_args().run)
