"""Private activity records. The test store is shared explicitly, never a module singleton."""
from contextlib import AbstractContextManager
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from threading import RLock
from typing import Callable, Protocol

from app.modules.progress.adaptive import Activity
from app.modules.assessments.scoring import Result


@dataclass(frozen=True)
class Story:
    activity: Activity
    story: str
    question: str
    prompt_hash: str
    model: str
    prompt_tokens: int | None
    output_tokens: int | None
    rubric_version: str

    def digest(self):
        return sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class Selection:
    activity: Activity
    names: tuple[str, str]
    scenarios: tuple[str, str]


class ActivityStore(Protocol):
    def guard(self, activity: Activity) -> AbstractContextManager: ...
    def reserve(self, activity: Activity, choose: Callable[[int], Selection]) -> Selection: ...
    def read(self, activity: Activity) -> Story | None: ...
    def publish(self, story: Story) -> None: ...
    def score_once(self, activity: Activity, answer: str, evaluate: Callable[[], Result]) -> Result: ...


class MemoryActivityStore:
    """Single process only. Share one instance across generation and evaluation."""

    def __init__(self):
        self._lock = RLock()
        self._guards = {}
        self._history = {}
        self._stories = {}
        self._scores = {}

    def guard(self, activity):
        with self._lock:
            return self._guards.setdefault(activity.activity_id, RLock())

    def reserve(self, activity, choose):
        with self._lock:
            history = self._history.setdefault(activity.learner, {})
            if activity.activity_id not in history:
                history[activity.activity_id] = choose(len(history))
            selection = history[activity.activity_id]
            if selection.activity != activity:
                raise ValueError("Activity binding changed")
            return selection

    def read(self, activity):
        with self._lock:
            row = self._stories.get(activity.activity_id)
            if row is None:
                return None
            story, digest = row
            if (not isinstance(story, Story) or story.activity != activity
                    or story.digest() != digest or not all(isinstance(t, str) and t.strip()
                    for t in (story.story, story.question, story.rubric_version))):
                raise ValueError("Invalid stored story")
            return story

    def publish(self, story):
        with self._lock:
            a = story.activity
            selection = self._history.get(a.learner, {}).get(a.activity_id)
            if not selection or selection.activity != a or self.read(a) is not None:
                raise ValueError("Unreserved or previously published activity")
            self._stories[a.activity_id] = (story, story.digest())

    def score_once(self, activity, answer, evaluate):
        with self.guard(activity):
            token = sha256(answer.encode()).digest()
            with self._lock:
                prior = self._scores.get(activity.activity_id)
            if prior is not None:
                if prior[:2] != (activity, token):
                    return Result("INVALID_INPUT")
                return prior[2]
            result = evaluate()
            if result.status == "SCORED":
                with self._lock:
                    self._scores[activity.activity_id] = (activity, token, result)
            return result
