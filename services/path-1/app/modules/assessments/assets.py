"""Shared integrity check for quiz and rubric files."""
import hashlib
import json
from app.core.config import SERVICE_ROOT

CONFIG = SERVICE_ROOT / "config"


def load_assessment_asset(folder, filename):
    relative = f"{folder}/{filename}"
    expected = json.loads((CONFIG / "assessment_hashes.json").read_bytes())
    raw = (CONFIG / relative).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected[f"config/{relative}"]:
        raise ValueError("Assessment asset integrity error")
    return json.loads(raw)
