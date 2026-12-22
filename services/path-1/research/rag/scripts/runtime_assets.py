"""Verify a local runtime or export its ignored inputs without any model calls."""
import argparse
from hashlib import sha256
import json
import re

from app.story_generation import StoryGenerator, ROOT

from rag.context_loader import CONTEXTS as PATHS

CONTEXTS = tuple(PATHS.values())


def export(name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name):
        raise ValueError("Expected a single bundle name")
    dest = ROOT / "storage/bundles" / name
    if dest.resolve() != dest:
        raise ValueError("Linked bundle directory")
    StoryGenerator(None)
    dest.mkdir(parents=True, exist_ok=False)
    hashes = json.loads((ROOT / "docs/assets.json").read_bytes())
    for relative in CONTEXTS:
        data = (ROOT / relative).read_bytes()
        if sha256(data).hexdigest() != hashes[relative]:
            raise ValueError(relative)
        target = dest / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as output:
            output.write(data)
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export")
    args = parser.parse_args()
    if args.export:
        print(export(args.export))
    else:
        print(len(StoryGenerator(None).cases), "verified generation cases")
