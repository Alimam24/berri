"""Opt-in acceptance against an isolated Central stack and real Paths."""

import asyncio
import json
import os
import uuid
from pathlib import Path

import httpx
import pytest


@pytest.mark.skipif(
    not os.getenv("BERRI_LIVE_FIXTURE"), reason="Real stack and approved synthetic fixture required"
)
async def test_real_stack():
    fixture = json.loads(Path(os.environ["BERRI_LIVE_FIXTURE"]).read_text())
    async with httpx.AsyncClient(base_url=os.environ["BERRI_LIVE_URL"].rstrip("/") + "/api/v1/", timeout=90) as c:

        async def post(route, body):
            r = await c.post(route, json=body)
            assert r.status_code in (200, 201)
            return r.json()

        async def register():
            pair = await post(
                "auth/register", dict(email=f"{uuid.uuid4()}@example.com", password=uuid.uuid4().hex)
            )
            return "Bearer " + pair["access_token"]

        other = await register()
        c.headers["Authorization"] = await register()
        child = (await post("children", {"display_name": "Synthetic", "age_years": 10}))["id"]
        root = f"children/{child}"

        async def query(path, name, **params):
            return (await post(f"{root}/paths/{path}/queries", dict(query=name, params=params)))["result"]

        async def step(action, **fields):
            route = f"sessions/{sid}/executions"
            body = dict(request_id=str(uuid.uuid4()), input=dict(action=action, **fields))
            ex = await post(route, body)
            assert (await post(route, body))["id"] == ex["id"]
            for _ in range(120):
                if ex["status"] in ("failed", "completed"):
                    break
                await asyncio.sleep(1)
                ex = (await c.get("executions/" + ex["id"])).json()
            assert ex["status"] == "completed"
            return ex["output"]

        try:
            assert (await c.get(root, headers={"Authorization": other})).status_code == 404
            assert (await c.post("sessions", json=dict(child_id=child, path="path_3"))).status_code == 422
            assert (
                await c.post(
                    root + "/paths/path_3/queries",
                    json=dict(query="recommend_activities", params={"skill_scores": {}}),
                )
            ).status_code == 422
            assert (await c.get(root + "/recommendations")).json()["status"] == "insufficient_assessment_data"
            sid = (await post("sessions", dict(child_id=child, path="path_1")))["id"]
            skill = fixture["skill_id"]
            assessment = await step("start_assessment", skill_id=skill)
            aid = assessment["id"]
            for q in assessment["questions"]:
                await step("save_answer", assessment_id=aid, question_id=q["id"], text=fixture["answers"][q["id"]], skipped=False)
            await step("submit_assessment", assessment_id=aid)
            assert {s["id"] for s in (await query("path_1", "report"))["skills"]} == {"SK1", "SK2"}
            story = await step("new_story", skill_id=skill)
            await step("story_progress", story_id=story["id"])
            assert (await step("story_answer", story_id=story["id"], text=fixture["story_answer"]))[
                "status"
            ] == "answered"
            current = await query("path_2", "current")
            challenge = current["challenge"]["id"]
            sid = (
                await post("sessions", dict(child_id=child, path="path_2", challenge_id=fixture["central_id"]))
            )["id"]
            out = await step("submit_drawing", challenge_id=challenge, strokes=fixture["strokes"])
            assert out["tries"] == 1 and out["outcome"] in ("correct", "incorrect", "partially_correct")
            assert (await step("complete_challenge", challenge_id=challenge))["kind"] in ("effort", "solved")
            progress = (await c.get(root + "/progress")).json()
            skills = progress["skill_profile"]["skills"]
            assert {s["skill_id"]: s["score"] for s in skills} == fixture["expected_scores"]
            rec = (await c.get(root + "/recommendations")).json()
            assert [[a["activity_id"], a["score"]] for a in rec["recommendations"]] == fixture["expected_ranking"]
            results = (await c.get(root + "/results")).json()
            assert (
                results["total"] == 3
                and "strokes" not in str(results)
                and fixture["story_answer"] not in str(results)
            )
        finally:
            assert (await c.delete(root)).status_code in (202, 204)
            for _ in range(90):
                if (await c.get(root + "/deletion-status")).json()["status"] == "completed":
                    break
                await asyncio.sleep(1)
            assert (await c.delete(root)).status_code == 204
