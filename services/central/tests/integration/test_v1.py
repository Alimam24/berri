import asyncio
import json
import uuid

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.core.exceptions import PathServiceUnavailable
from app.core.security import utcnow
from app.database.models import Challenge, Deletion, Event, ProgressRecord
from app.schemas.execution import (
    PathExecutionResponse,
    PathQueryResponse,
    ProgressUpdate,
)
from app.worker import tick


@pytest.mark.parametrize("value", [-1, 101, True, "12", float("inf"), float("nan")])
def test_scores(value):
    with pytest.raises(ValidationError):
        ProgressUpdate(objective="skill.test", score=value, details={"source": "test", "scoring_version": "v1"})


@pytest.mark.parametrize(
    "status,result", [("failed", None), ("completed", None), ("processing", {}), ("accepted", {})]
)
def test_conditional(status, result):
    with pytest.raises(ValidationError):
        PathExecutionResponse(request_id=uuid.uuid4(), execution_id="x", status=status, result=result)


async def test_profile_and_reconciliation(make_api, tmp_path, monkeypatch):
    file = tmp_path / "registry.json"
    file.write_text(
        json.dumps(
            {
                "version": "test",
                "skills": [
                    dict(id=k, catalogue_id=k, display_name=k, source_objectives=["skill." + k])
                    for k in ("alpha", "beta")
                ],
            }
        )
    )
    api = await make_api(skill_registry_file=str(file))
    state = api.app.state
    parent = await api.register()
    child = (await parent.add_child())["id"]
    url = f"/api/v1/children/{child}"
    rec = url + "/recommendations"
    assert (await api.get(rec)).status_code == 401
    assert (await (await api.admin()).get(rec)).status_code == 404
    assert (await parent.get(rec + "?target=99")).status_code == 422
    assert (await parent.get(rec + "?top_k=21")).status_code == 422
    assert (await parent.get(rec)).json()["status"] == "insufficient_assessment_data"
    sid = (await parent.start_session(child, "path_1"))["id"]
    post = f"/api/v1/sessions/{sid}/executions"
    trace = []

    async def execute(req, cid):
        trace.append(cid)
        return PathExecutionResponse(
            request_id=req.request_id, execution_id=str(req.request_id), status="accepted"
        )

    score = 0

    async def poll(key, rid, cid):
        assert cid in trace
        return PathExecutionResponse(
            request_id=rid,
            execution_id=key,
            status="completed",
            result={
                "summary": None,
                "progress": [
                    dict(
                        objective="skill.alpha",
                        score=score,
                        details={"source": "assessment", "assessment_id": 1, "scoring_version": "v1"},
                    ),
                    dict(objective="metric.count", score=10),
                ],
            },
        )

    monkeypatch.setattr(state.paths.get("path_1"), "execute", execute)
    monkeypatch.setattr(state.paths.get("path_1"), "get_execution", poll)
    for score in (0, None):
        body = {"request_id": str(uuid.uuid4()), "input": {}}
        r = await parent.post(post, json=body)
        assert r.status_code == 201, r.text
        if score == 0:
            await tick(state)
        else:
            responses = await asyncio.gather(
                *(parent.get("/api/v1/executions/" + r.json()["id"]) for _ in range(3))
            )
            assert all(x.json()["status"] == "completed" for x in responses)
    await parent.patch(f"/api/v1/sessions/{sid}", json={"status": "completed"})
    assert (await parent.post(post, json=body)).status_code == 200
    async with state.sessionmaker() as db:
        records = list(await db.scalars(select(ProgressRecord).where(ProgressRecord.child_id == uuid.UUID(child))))
        assert len(records) == 4 and all(r.execution_id and not r.result_id for r in records)
    skills = (await parent.get(url + "/progress")).json()["skill_profile"]["skills"]
    assert skills[0]["score"] == 0 and skills[1]["status"] == "unassessed"
    assert (await parent.get(rec)).json()["status"] == "missing_age"
    assert (await parent.patch(url, json={"age_years": 10})).status_code == 200
    activity = dict(
        activity_id="ACT001", title="Test", description=None, score=1, targeted_skills=["alpha"], reason="Test",
        details=dict(
            parent_instructions="Do the activity", target_age_min=9, target_age_max=12, difficulty="Easy",
            estimated_duration_min=10, required_materials="", category="Test", setting="Home",
            number_of_participants="2", safety_notes="", source_name="", source_url_or_reference="", adaptation_notes="",
        ),
    )

    async def query(req):
        assert req.params == {"top_k": 5, "skill_scores": {"alpha": 0}, "excluded_activity_ids": []}
        assert req.child_profile == {"age_years": 10}
        return PathQueryResponse(
            request_id=req.request_id,
            result=dict(
                status="ok",
                target_score=80,
                assessed_skill_ids=["alpha"],
                skill_gaps={"alpha": 1},
                recommendations=[activity],
            ),
        )

    monkeypatch.setattr(state.paths.get("path_3"), "query", query)
    legacy = (await parent.get(rec)).json()
    assert legacy["status"] == "ok" and "details" not in legacy["recommendations"][0]
    activity["targeted_skills"] = ["beta"]
    assert (await parent.get(rec)).status_code == 502


async def test_path_2_completion_records_assessment_once(make_api, tmp_path, monkeypatch):
    objective = "skill.problem_solving_fixture"
    metric = "metric.problem_solving.challenge_completion"
    registry = tmp_path / "test-skill-registry.json"
    registry.write_text(json.dumps({"version": "test-only", "skills": [{
        "id": "fixture", "catalogue_id": "fixture", "display_name": "Test fixture",
        "source_objectives": [objective],
    }]}))
    api = await make_api(skill_registry_file=str(registry))
    state = api.app.state
    async with state.sessionmaker() as db:
        challenge = await db.get(Challenge, "p2.river")
        challenge.path_metadata = {**challenge.path_metadata, "challenge_id": "PS-112"}
        await db.commit()
    parent = await api.register()
    child = (await parent.add_child())["id"]
    progress_url = f"/api/v1/children/{child}/progress"
    profile_before = (await parent.get(progress_url)).json()["skill_profile"]["skills"]
    assert profile_before[0]["status"] == "unassessed"
    session = (await parent.start_session(child, "path_2"))["id"]
    url = f"/api/v1/sessions/{session}/executions"
    details = {
        "source": "path_2", "scoring_version": "1.0", "attempt_policy": "last_attempt",
        "completed_challenges": 5, "total_challenges": 5, "completion_percentage": 100,
        "correct_count": 2, "partially_correct_count": 2, "incorrect_count": 1,
        "earned_stars": 11, "maximum_stars": 15,
        "challenge.PS-112.outcome": "incorrect", "challenge.PS-112.stars": 1,
    }
    payload = {
        "kind": "activity_summary",
        "summary": {"activity": "drawing_challenge", "challenge_id": "PS-112", "completion": "effort",
                    "outcome": "incorrect"},
        "progress": [
            {"objective": metric, "score": 100, "details": {"unit": "percent", "done": 5, "total": 5}},
            {"objective": objective, "score": 60, "details": details},
        ],
        "output": {"kind": "effort", "strokes": [[[1, 2], [3, 4]]], "next": {"finished": True}},
    }

    async def execute(req, _correlation):
        return await read("path-2-final", req.request_id, _correlation)

    async def read(execution_id, request_id, _correlation):
        return PathExecutionResponse(
            request_id=request_id, execution_id=execution_id, status="completed", result=payload,
        )

    client = state.paths.get("path_2")
    monkeypatch.setattr(client, "execute", execute)
    monkeypatch.setattr(client, "get_execution", read)
    body = {"request_id": str(uuid.uuid4()), "challenge_id": "p2.river",
            "input": {"action": "complete_challenge", "challenge_id": "PS-112"}}
    first = await parent.post(url, json=body)
    replay = await parent.post(url, json=body)
    assert (first.status_code, replay.status_code) == (201, 200), (first.text, replay.text)
    assert first.json()["id"] == replay.json()["id"]
    async with state.sessionmaker() as db:
        rows = (await db.scalars(select(ProgressRecord).where(ProgressRecord.child_id == uuid.UUID(child)))).all()
        assert len(rows) == 2
        records = {row.objective: row for row in rows}
        assert records[metric].score == 100
        assert records[objective].score == 60 and records[objective].details == details
        assert records[objective].result_id == uuid.UUID(first.json()["result_id"])
    skill = (await parent.get(progress_url)).json()["skill_profile"]["skills"][0]
    assert (skill["status"], skill["score"], skill["objective"]) == ("assessed", 60, objective)


async def test_pending(api, monkeypatch):
    state = api.app.state
    parent, other = await api.register(), await api.register()
    child = (await parent.add_child())["id"]
    url = "/api/v1/children/" + child
    await parent.start_session(child)

    async def down(key):
        raise PathServiceUnavailable("offline")

    with monkeypatch.context() as m:
        m.setattr(state.paths.get("path_2"), "delete_child", down)
        assert (await parent.delete(url)).status_code == 202
        assert (await parent.get(url)).status_code == 404
        assert (await parent.get(url + "/deletion-status")).json()["status"] == "pending"
        assert (await other.get(url + "/deletion-status")).status_code == 404
    async with state.sessionmaker() as db:
        row = await db.get(Deletion, uuid.UUID(child))
        assert row.pending == ["path_2"]
        row.next_attempt = utcnow()
        await db.commit()
    await tick(state)
    assert (await parent.get(url + "/deletion-status")).json()["status"] == "completed"
    assert (await parent.delete(url)).status_code == 204


async def test_outbox(api, monkeypatch):
    state = api.app.state
    parent = await api.register()
    ids = []

    async def send(payload):
        ids.append(payload.event_id)
        if len(ids) == 1:
            raise PathServiceUnavailable("offline")

    monkeypatch.setattr(state.paths.get("path_1"), "send_session_event", send)
    await parent.start_session((await parent.add_child())["id"], "path_1")
    async with state.sessionmaker() as db:
        row = await db.get(Event, ids[0])
        row.next_attempt = utcnow()
        await db.commit()
    await tick(state)
    assert len(ids) == 2 and ids[0] == ids[1]


async def test_catalogue_import(api, tmp_path):
    from app.modules.challenges.service import seed_from_file

    (tmp_path / "seed").mkdir()
    (tmp_path / "contracts").mkdir()
    seed = tmp_path / "seed/challenges.json"
    seed.write_text('{"version":"1.0.0","challenges":[]}')
    (tmp_path / "contracts/path-2-challenges.json").write_text(
        json.dumps(
            {
                "version": "1.0.0",
                "challenges": [
                    dict(
                        id="PS-TEST",
                        central_id="p2.PS-TEST",
                        scene="TEST",
                        title="Synthetic",
                        instruction="Test",
                        asset_key="test",
                        sort_order=1,
                    )
                ],
            }
        )
    )
    async with api.app.state.sessionmaker() as db:
        await seed_from_file(db, seed)
    parent = await api.register()
    items = (await parent.get("/api/v1/challenges?path=path_2")).json()
    assert [c["id"] for c in items] == ["p2.PS-TEST"]
    sid = (await parent.start_session((await parent.add_child())["id"], "path_2", "p2.PS-TEST"))["id"]
    r = await parent.post(
        f"/api/v1/sessions/{sid}/executions", json={"input": {"action": "submit_drawing", "challenge_id": "river"}}
    )
    assert r.status_code == 422


def test_unknown_drawing_label():
    from app.schemas.execution import DrawingSubmission

    with pytest.raises(ValidationError):
        DrawingSubmission(submission_id=1, outcome="ineffective", tries=1, promote_continue=False)


def test_milestone_privacy():
    from app.schemas.execution import PathResultPayload

    with pytest.raises(ValidationError):
        PathResultPayload(summary={"answer": "synthetic"})
    with pytest.raises(ValidationError):
        PathResultPayload(progress=[{"objective": "x"}, {"objective": "x"}])
