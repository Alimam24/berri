from concurrent.futures import ThreadPoolExecutor
from time import sleep
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.modules.assessments.scoring import Result
from app.main import create_app
from app.schemas import ExecutionRequest
from app.worker import Worker
from app.database.sqlite import Database
from app.modules.executions.service import ExecutionService
from app.modules.queries.service import QueryService


def uid():
    return str(uuid4())


def command(child, action, **data):
    return dict(child_id=child, session_id=uid(), request_id=uid(), metadata={},
                input=dict(action=action, **data))


class Fake:
    def __init__(self):
        self.calls = []
        self.generated = 0
        self.fail = False

    def grade(self, quiz, number, *args):
        self.calls.append(number)
        return Result("API_ERROR") if self.fail else Result("SCORED", 1)

    def generate(self, state, offset):
        self.generated += 1
        if self.fail:
            raise RuntimeError()
        return SimpleNamespace(activity=state.pending, story="A shared task.", question="How?",
                               rubric_version="fixture")


class Client:
    def __init__(self, http):
        self.http = http
        self.child = uid()

    def send(self, action, expected=200, **values):
        r = self.http.post("/v1/executions", json=command(self.child, action, **values))
        assert r.status_code == expected, r.text
        return r.json()

    def read(self, query, **params):
        body = dict(child_id=self.child, request_id=uid(), query=query, params=params)
        return self.http.post("/v1/queries", json=body).raise_for_status().json()["result"]

    def wait(self, job):
        for _ in range(160):
            result = self.http.get("/v1/executions/" + job["execution_id"]).json()
            if result["status"] != "processing":
                return result
            sleep(.05)
        pytest.fail("worker did not finish")

    def quiz(self, skill):
        quiz = self.send("start_assessment", skill_id=skill)["result"]["output"]
        aid = quiz["id"]
        self.send("submit_assessment", 409, assessment_id=aid)
        for i, q in enumerate(quiz["questions"]):
            fields = dict(assessment_id=aid, question_id=q["id"])
            self.send("save_answer", 422, text=" ", **fields)
            self.send("save_answer", text="test" if i else "", skipped=i == 0, **fields)
            self.send("save_answer", 409, text="change", **fields)
            view = self.read("assessment", assessment_id=aid)
            assert view["skipped_questions"] == [quiz["questions"][0]["id"]]
            assert view["current_question_index"] == (i+1 if i < 5 else None)
        return self.send("submit_assessment", 202, assessment_id=aid)


@pytest.fixture
def pilot(monkeypatch, tmp_path):
    monkeypatch.setenv("BERRI_SERVICE_TOKEN", "test-token")
    monkeypatch.setenv("PATH1_DATABASE", str(tmp_path / "test.sqlite3"))
    provider = Fake()
    with TestClient(create_app(providers=provider),
                    headers={"Authorization": "Bearer test-token"}) as http:
        yield Client(http), provider


def test_full_path(pilot):
    c, ai = pilot
    assert all(not skill["assessed"] for skill in c.read("report")["skills"])
    c.send("new_story", 409, skill_id="SK1")
    for skill in ("SK1", "SK2"):
        result = c.wait(c.quiz(skill))["result"]
        assert [p["score"] for p in result["progress"]] == [5, 50, 50]
        assert ai.calls[-5:] == [1, 2, 3, 4, 5]
    report = c.read("report")
    assert report == c.read("overview")
    assert all(s["components"] == {"C1": 5, "C2": 50, "C3": 50} for s in report["skills"])
    assert "overall" not in str(report) and "level" not in str(report)
    story = c.wait(c.send("new_story", 202, skill_id="SK1"))["result"]["output"]
    assert {"scenes", "mood", "title", "characters", "current_scene"}.isdisjoint(story)
    sid = story["id"]
    assert c.read("stories")[0]["id"] == sid
    c.send("story_progress", story_id=sid)
    assert c.read("story", story_id=sid)["status"] == "reading"
    assert c.send("new_story", skill_id="SK1")["result"]["output"]["id"] == sid
    assert ai.generated == 1
    other = Client(c.http)
    other.send("story_progress", 404, story_id=sid)
    ai.fail = True
    job = c.send("story_answer", 202, story_id=sid, text="Help")
    assert c.read("story", story_id=sid)["evaluation_status"] == "pending"
    assert c.send("new_story", skill_id="SK1")["result"]["output"]["id"] == sid
    assert c.read("report") == report
    ai.fail = False
    result = c.wait(job)["result"]
    assert len(result["progress"]) == 1
    assert result["progress"][0]["score"] == 9.5
    assert result["output"]["status"] == "answered"
    c.send("story_answer", 409, story_id=sid, text="Help")
    assert c.http.delete("/v1/children/" + c.child).status_code == 204
    assert not c.read("stories")
    assert c.http.get("/v1/executions/" + job["execution_id"]).status_code == 404


def test_restart_after_failed_fourth(tmp_path):
    path = tmp_path / "work.sqlite3"
    w = ExecutionService(Database(path))
    child = uid()
    ai = Fake()
    worker = Worker(w.database, ai)

    def send(action, **fields):
        return w.start(ExecutionRequest(**command(child, action, **fields)))

    q = send("start_assessment", skill_id="SK1")["result"]["output"]
    for row in q["questions"]:
        send("save_answer", assessment_id=q["id"], text="test", question_id=row["id"])
    req = ExecutionRequest(**command(child, "submit_assessment", assessment_id=q["id"]))
    with ThreadPoolExecutor(2) as pool:
        a, b = list(pool.map(w.start, [req, req]))
    assert a == b
    for _ in range(3):
        worker.step()
    ai.fail = True
    worker.step()
    assert ai.calls == [0, 1, 2, 3]
    w = ExecutionService(Database(path))
    worker = Worker(w.database, ai)
    ai.fail = False
    with w.database.transaction() as db:
        db.execute("UPDATE executions SET due=0")
    for _ in range(3):
        worker.step()
    assert ai.calls == [0, 1, 2, 3, 3, 4, 5]
    assert w.start(req)["status"] == "completed"
    ai.fail = True
    job = send("new_story", skill_id="SK1")
    worker.step()
    with w.database.transaction() as db:
        db.execute("UPDATE executions SET due=0")
    worker.step()
    assert w.poll(job["execution_id"])["status"] == "failed"
    assert ai.generated == 2
    ai.fail = False
    job = send("new_story", skill_id="SK1")
    worker.step()
    assert w.poll(job["execution_id"])["status"] == "completed"


def test_audio_bounds_and_ownership(pilot):
    c, ai = pilot
    quiz = c.send("start_assessment", skill_id="SK1")["result"]["output"]
    params = dict(child_id=c.child, assessment_id=quiz["id"], question_id=quiz["questions"][0]["id"])
    assert c.http.post("/v1/listen", params={**params, "child_id": uid(), "part": "story"}).status_code == 404
    def post(data):
        return c.http.post("/v1/transcribe", params=params, headers={"Content-Type": "audio/wav"}, content=data)
    assert post(b"a" * 1048577).status_code == 413
    assert post(b"not audio").status_code == 415
    assert c.read("assessment", assessment_id=quiz["id"])["current_question_index"] == 0
    assert ai.calls == []


def test_real_jev_adapter_over_mock_http(monkeypatch, tmp_path):
    import httpx
    from app.integrations import jev
    from app.integrations.providers import Providers
    from app.modules.assessments.scoring import rubric, rubric_version
    from app.modules.assessments.initial_quiz import load_quiz
    calls = []

    def request(client, key, body):
        assert key == "fixture"
        calls.append(body)
        return httpx.Response(200, request=httpx.Request("POST", "https://example.invalid"),
                              json={"answers": {"assessment_score": {"type": "choice", "choice": "score_2"}}})

    monkeypatch.setattr(jev, "request", request)
    provider = Providers({"JEV_API_KEY": "fixture"})
    quiz = {"skill": "SK1", "questions_data": [{"id": q["question_id"]} for q in load_quiz("SK1")]}
    assert provider.grade(quiz, 0, "test").score == 2
    story = dict(story="Two kids", question="Why?", rubric=rubric_version(rubric("SK1", "C1"), "C1"))
    assert provider.grade(quiz, None, "test", story, "C1").score == 2
    assert len(calls) == 2 and "Two kids" in calls[1]["state"]
    assert Providers({}).grade(quiz, 0, "answer").status == "CONFIG_ERROR"


def test_delete_during_generation(tmp_path):
    w = ExecutionService(Database(tmp_path / "delete.sqlite3"))
    child = uid()
    ai = Fake()
    worker = Worker(w.database, ai)

    def send(action, **fields):
        return w.start(ExecutionRequest(**command(child, action, **fields)))

    quiz = send("start_assessment", skill_id="SK2")["result"]["output"]
    for row in quiz["questions"]:
        send("save_answer", assessment_id=quiz["id"], text="", skipped=True, question_id=row["id"])
    send("submit_assessment", assessment_id=quiz["id"])
    for _ in range(6):
        worker.step()
    assert not ai.calls
    send("new_story", skill_id="SK2")
    original = ai.generate

    def delete_then_return(state, offset):
        w.database.erase(child)
        return original(state, offset)

    ai.generate = delete_then_return
    worker.step()
    with w.database.transaction(False) as db:
        for table in ("quizzes", "stories", "executions"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0


def test_persistent_journey_to_completion(tmp_path):
    from app.core.errors import PathFailure
    from app.schemas import QueryRequest
    from tests.helpers.adaptive_journey import journey

    scores = iter(score for _, score, _ in journey())
    ai = Fake()
    ai.grade = lambda *args: Result("SCORED", next(scores))
    child = uid()
    path = tmp_path / "journey.sqlite3"

    def execute(action, **fields):
        # Reopen the database between operations, including story creation and evaluation.
        service = ExecutionService(Database(path))
        worker = Worker(service.database, ai)
        request = ExecutionRequest(**command(child, action, **fields))
        job = service.start(request)
        for _ in range(6):
            if job["status"] == "completed":
                break
            assert worker.step()
            job = service.poll(job["execution_id"])
        assert job["status"] == "completed"
        assert service.start(request) == job
        return job["result"]

    quiz = execute("start_assessment", skill_id="SK2")["output"]
    for row in quiz["questions"]:
        execute("save_answer", assessment_id=quiz["id"], text="test", question_id=row["id"])
    execute("submit_assessment", assessment_id=quiz["id"])
    for _ in range(44):
        story = execute("new_story", skill_id="SK2")["output"]
        result = execute("story_answer", story_id=story["id"], text="test")
    assert result["summary"]["complete"] is True
    with pytest.raises(PathFailure, match="Skill complete"):
        execute("new_story", skill_id="SK2")
    report = QueryService(Database(path)).read(QueryRequest(child_id=child, request_id=uid(), query="report", params={}))
    first, second = report["result"]["skills"]
    assert set(first["components"].values()) == {None}
    assert second["complete"] and len(second["components"]) == 3
    assert "overall" not in str(report)
