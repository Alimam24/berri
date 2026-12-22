import shutil
import subprocess
import sys

import pytest

from app import story_generation as story
from scripts import runtime_assets as assets


@pytest.fixture
def staged(tmp_path, monkeypatch):
    (tmp_path/"rag").mkdir()
    for file in ("__init__.py", "context_loader.py"):
        shutil.copyfile(story.ROOT/"rag"/file, tmp_path/"rag"/file)
    for name in ("app", "config", "generation"):
        shutil.copytree(story.ROOT/name, tmp_path/name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in ("docs/assets.json", *assets.CONTEXTS):
        target = tmp_path/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(story.ROOT/name, target)
    monkeypatch.setattr(story, "ROOT", tmp_path)
    monkeypatch.setattr(assets, "ROOT", tmp_path)
    return tmp_path


@pytest.mark.parametrize("context", assets.CONTEXTS)
def test_unavailable_context(staged, context):
    path = staged/context
    path.rename(path.with_suffix(".backup"))
    with pytest.raises(FileNotFoundError):
        story.StoryGenerator(None)
    path.write_bytes(b'{"test_cases":[]}')
    with pytest.raises(ValueError, match="Unverified generation asset"):
        story.StoryGenerator(None)


def test_portable_runtime(staged):
    bundle = assets.export("release")
    with pytest.raises(FileExistsError):
        assets.export("release")
    assert {p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file()} == set(assets.CONTEXTS)
    (staged/"data").rename(staged/"original")
    shutil.copytree(bundle/"data", staged/"data")
    subprocess.run([sys.executable, "-I", "-B", "-c", """
import sys, os
from unittest.mock import Mock
from types import SimpleNamespace as NS
class Guard:
    def find_spec(self, name, *args):
        if name.startswith("rag.") and name != "rag.context_loader":
            raise AssertionError(name)
        if name.split('.')[0] in {'src','scripts','chromadb','cohere','sentence_transformers','bm25s','transformers','ollama','langsmith'}:
            raise AssertionError(name)
sys.meta_path.insert(0, Guard())
sys.path.insert(0, os.getcwd())
from app import adaptive
from app.story_generation import StoryGenerator, ROOT
assert str(ROOT) == os.getcwd()
client = Mock()
client.chat.return_value = NS(message=NS(content='{"story":"New story.","question":"Next?"}'),
    done=True, done_reason='stop', prompt_eval_count=4500, eval_count=100)
gen = StoryGenerator(client, check_budget=Mock())
assert len(gen.cases)==24
for skill in ('SK1','SK2'):
    state = adaptive.start('demo',skill)
    for _ in range(6):
        state = adaptive.apply(state, state.pending, adaptive.Result('SCORED',1))
    assert gen.generate(state).story=='New story.'
assert client.chat.call_count == 2
"""], cwd=staged, check=True, timeout=45)
