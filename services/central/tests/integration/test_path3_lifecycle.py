"""Exercise Central with the real Path APIs and deterministic assessment-provider fixtures."""

import asyncio
import importlib.util
import os
import subprocess
import sys
import time
from contextlib import AsyncExitStack
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select

from app.database.base import Base
from app.database.models import ActivityCompletion, ActivityFeedback, Challenge, RecommendationItem, RecommendationRequest
from app.main import create_app
from app.modules.recommendations import persistence
from tests.conftest import Api, make_settings

SERVICES = Path(__file__).resolve().parents[3]
REGISTRY = SERVICES / "central/contracts/skill-registry.json"
STROKES = [[[150, 100], [170, 220]]]

PATH1_FIXTURE = """
import socket
import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, '')
from app.main import create_app
from app.modules.assessments.scoring import Result

class GradeFixture:
    def grade(self, quiz, number, *args):
        return Result("SCORED", 1)

sock = socket.socket()
sock.bind(("127.0.0.1", 0))
Path(sys.argv[1]).write_text(str(sock.getsockname()[1]))
uvicorn.Server(uvicorn.Config(create_app(providers=GradeFixture()), log_level="warning")).run(sockets=[sock])
"""


def load_service(name, folder, monkeypatch):
    with monkeypatch.context() as imports:
        imports.syspath_prepend(str(SERVICES / folder))
        spec = importlib.util.spec_from_file_location(name, SERVICES / folder / "app.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


@pytest.fixture
def path1(tmp_path):
    port_file = tmp_path / "path1-port"
    with (tmp_path / "path1.log").open("w+") as log:
        process = subprocess.Popen(
            [sys.executable, "-B", "-c", PATH1_FIXTURE, str(port_file)],
            cwd=SERVICES / "path-1", stdout=log, stderr=log,
            env={**os.environ, "BERRI_SERVICE_TOKEN": "path-1-token", "PATH1_DATABASE": str(tmp_path / "path1.db")},
        )
        try:
            for _ in range(160):
                if process.poll() is not None:
                    break
                if port_file.exists() and (port := port_file.read_text()):
                    url = "http://127.0.0.1:" + port
                    try:
                        if httpx.get(url + "/health", timeout=1).is_success:
                            yield url
                            return
                    except httpx.TransportError:
                        pass
                time.sleep(0.05)
            log.seek(0)
            pytest.fail("Path 1 fixture did not start: " + log.read())
        finally:
            process.terminate()
            process.wait(timeout=10)


async def exercise(parent, child, challenge_catalog):
    async def execute(sid, action, **payload):
        response = await parent.post(f"/api/v1/sessions/{sid}/executions", json={
            "request_id": str(uuid4()), "input": {"action": action, **payload},
        })
        result = response.raise_for_status().json()
        for _ in range(120):
            if result["status"] in ("failed", "completed"):
                break
            await asyncio.sleep(.05)
            result = (await parent.get("/api/v1/executions/" + result["id"])).raise_for_status().json()
        assert result["status"] == "completed", result
        return result["output"]

    sid = (await parent.start_session(child, "path_1"))["id"]
    for skill in ("SK1", "SK2"):
        assessment = await execute(sid, "start_assessment", skill_id=skill)
        for question in assessment["questions"]:
            await execute(sid, "save_answer", assessment_id=assessment["id"], question_id=question["id"],
                          text="I would ask what they think and then work with them on a solution.")
        await execute(sid, "submit_assessment", assessment_id=assessment["id"])
    for challenge in challenge_catalog:
        sid = (await parent.start_session(child, "path_2", challenge["central_id"]))["id"]
        drawing = await execute(sid, "submit_drawing", challenge_id=challenge["id"], strokes=STROKES)
        assert drawing["outcome"] == "partially_correct"
        await execute(sid, "complete_challenge", challenge_id=challenge["id"])


async def test_real_paths_and_central_lifecycle(tmp_path, monkeypatch, path1):
    monkeypatch.setenv("BERRI_ENVIRONMENT", "test")
    monkeypatch.setenv("BERRI_PATH2_DB", str(tmp_path / "path2.db"))
    monkeypatch.setenv("BERRI_PATH2_SKILL_OBJECTIVE", "skill.problem_solving")
    monkeypatch.setenv("BERRI_PATH2_SKILL_REGISTRY_FILE", str(REGISTRY))
    monkeypatch.setenv("SKILL_REGISTRY_FILE", str(REGISTRY))
    monkeypatch.setenv("RECOMMENDER_TARGET_SCORE", "80")
    path2 = load_service("path2_under_test", "path-2", monkeypatch)
    path3 = load_service("path3_under_test", "path-3", monkeypatch)
    challenges = path2.read_catalog()

    class DrawingFixture:
        def classify(self, image, *_):
            assert image.width > 0
            return "Partially Correct"

    monkeypatch.setenv("BERRI_SERVICE_TOKEN", "path-2-token")
    async with AsyncExitStack() as stack:
        p2 = path2.create_app(DrawingFixture)
        await stack.enter_async_context(p2.router.lifespan_context(p2))
        monkeypatch.setenv("BERRI_SERVICE_TOKEN", "path-3-token")
        p3 = path3.create_app()
        await stack.enter_async_context(p3.router.lifespan_context(p3))
        settings = make_settings(
            tmp_path, path_1_base_url=path1, path_3_base_url="http://path-3.test",
            path_3_service_token="path-3-token", skill_registry_file=str(REGISTRY), path_max_retries=0,
        )
        central = create_app(settings, path_transports={
            "path_2": httpx.ASGITransport(app=p2), "path_3": httpx.ASGITransport(app=p3),
        })
        await stack.enter_async_context(central.router.lifespan_context(central))
        async with central.state.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with central.state.sessionmaker() as db:
            db.add_all([Challenge(id=c["central_id"], path="path_2", title=c["title"],
                                  sort_order=c["sort_order"], path_metadata={"challenge_id": c["id"]})
                        for c in challenges])
            await db.commit()
        client = await stack.enter_async_context(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=central), base_url="http://central.test",
        ))
        api = Api(client, central)
        parent, other = await api.register(), await api.register()
        child = (await parent.add_child())["id"]
        root = f"/api/v1/children/{child}"
        url = root + "/recommendation-requests"

        async def batch(key=None, **fields):
            return await parent.post(url, json={"client_request_id": str(key or uuid4()), **fields})

        assert (await batch()).json()["result"]["status"] == "insufficient_assessment_data"
        await exercise(parent, child, challenges)
        measured = (await parent.get(root + "/progress")).json()["skill_profile"]["skills"]
        assert len(measured) == 7 and all(s["status"] == "assessed" and s["scoring_version"] for s in measured)
        assert {s["source_path"] for s in measured} == {"path_1", "path_2"}
        assert next(s for s in measured if s["skill_id"] == "problem_solving")["score"] == 50
        assert (await batch()).json()["result"]["status"] == "missing_age"
        assert (await parent.patch(root, json={"age_years": "10"})).status_code == 422
        assert (await parent.patch(root, json={"age_years": 10})).status_code == 200

        key = uuid4()
        simultaneous = await asyncio.gather(batch(key), batch(key))
        assert {r.status_code for r in simultaneous} <= {200, 202}
        first = (await batch(key)).raise_for_status().json()
        assert {r.json()["request_id"] for r in simultaneous} == {first["request_id"]}
        assert (await batch(key, top_k=6)).status_code == 409
        assert (await other.get(url)).status_code == 404
        detail = url + "/" + first["request_id"]
        assert (await other.get(detail)).status_code == 404
        assert (await parent.get(detail)).json() == first
        items = first["result"]["recommendations"]
        assert len(items) == 5 and [a["rank"] for a in items] == list(range(1, 6))
        assert first["result"]["status"] == "ok"
        before_completion = (await batch()).raise_for_status().json()
        item = items[0]
        assert item["details"]["parent_instructions"] and item["details"]["safety_notes"]
        feedback_url = root + "/recommendations/" + item["recommendation_id"] + "/completion-feedback"
        body = {"submission_id": str(uuid4()), "completed": True,
                "feedback": {"usefulness_rating": 5, "child_engagement_rating": 4, "comments": "Stayed engaged."}}
        assert (await other.post(feedback_url, json=body)).status_code == 404
        assert (await parent.post(feedback_url, json={**body, "feedback": None})).status_code == 422
        assert (await parent.post(feedback_url, json={
            **body, "feedback": {**body["feedback"], "usefulness_rating": True},
        })).status_code == 422
        assert not (await parent.post(feedback_url, json={**body, "completed": False, "feedback": None})).json()["completed"]
        submissions = await asyncio.gather(*(parent.post(feedback_url, json=body) for _ in range(2)))
        assert sorted(r.status_code for r in submissions) == [200, 201]
        accepted = next(r for r in submissions if r.status_code == 201)
        assert submissions[0].json() == submissions[1].json()
        assert (await parent.post(feedback_url, json={**body, "submission_id": str(uuid4())})).status_code == 409

        replay_item = before_completion["result"]["recommendations"][0]
        assert replay_item["activity_id"] == item["activity_id"]
        replay_url = root + "/recommendations/" + replay_item["recommendation_id"] + "/completion-feedback"
        assert (await parent.post(replay_url, json={**body, "submission_id": str(uuid4())})).json()["error"]["code"] == (
            "ACTIVITY_COOLDOWN_ACTIVE"
        )
        fresh = (await batch()).raise_for_status().json()
        assert item["activity_id"] not in {a["activity_id"] for a in fresh["result"]["recommendations"]}
        assert (await parent.get(detail)).json()["result"]["recommendations"][0]["completed_at"]
        expiry = datetime.fromisoformat(accepted.json()["completed_at"]) + timedelta(days=7)
        monkeypatch.setattr(persistence, "utcnow", lambda: expiry - timedelta(microseconds=1))
        assert item["activity_id"] not in {
            a["activity_id"] for a in (await batch()).json()["result"]["recommendations"]
        }
        monkeypatch.setattr(persistence, "utcnow", lambda: expiry)
        assert (await batch()).json()["result"]["recommendations"][0]["activity_id"] == item["activity_id"]
        path = central.state.paths.get("path_3")
        monkeypatch.setattr(path, "configured", False)
        failed_key = uuid4()
        assert (await batch(failed_key)).status_code == 503
        monkeypatch.setattr(path, "configured", True)
        assert (await batch(failed_key)).status_code == 503
        assert any(row["state"] == "failed" and row["result"] is None for row in (await parent.get(url)).json())
        assert (await parent.delete(root)).status_code == 204
        assert (await parent.get(detail)).status_code == 404
        async with central.state.sessionmaker() as db:
            for table in (RecommendationRequest, RecommendationItem, ActivityCompletion, ActivityFeedback):
                assert await db.scalar(select(func.count()).select_from(table)) == 0
