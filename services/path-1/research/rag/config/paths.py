from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAG_DIR = DATA_DIR / "rag"
RAW_DATA_DIR = RAG_DIR / "raw"
PROCESSED_DATA_DIR = RAG_DIR / "processed"
