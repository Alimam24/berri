"""Opt-in acceptance against an isolated Compose project running real Central and Path 1."""
import asyncio
import json
import os
import socket
import subprocess
import uuid

import httpx
import pytest


PROJECT = os.getenv("BERRI_PATH1_LIVE_PROJECT", "")
URL = os.getenv("BERRI_PATH1_LIVE_URL", "")

pytestmark = pytest.mark.skipif(
    not URL or not PROJECT.startswith("berri-p1-it-"), reason="Requires an isolated Path 1 Compose project",
)


def container(service):
    containers = subprocess.check_output(
        ["docker", "ps", "-q", "--filter", f"label=com.docker.compose.project={PROJECT}",
         "--filter", f"label=com.docker.compose.service={service}"], text=True,
    ).split()
    assert len(containers) == 1
    return containers[0]


async def test_path1_container_journey():
    real = os.getenv("BERRI_PATH1_LIVE_REAL") == "1"
    path = container("path-1")
    db = container("db")
    async with httpx.AsyncClient(base_url=URL.rstrip("/") + "/api/v1", timeout=85, trust_env=False) as api:
        async def post(route, body):
            response = await api.post(route, json=body)
            assert response.status_code in (200, 201), response.text
            return response.json()

        async def token():
            result = await post("/auth/register", {"email": str(uuid.uuid4()) + "@example.com",
                                                   "password": uuid.uuid4().hex})
            return "Bearer " + result["access_token"]

        other = await token()
        api.headers["Authorization"] = await token()
        child = (await post("/children", {"display_name": "Synthetic learner"}))["id"]
        sibling = (await post("/children", {"display_name": "Synthetic sibling"}))["id"]
        base = f"/children/{child}"
        path_base = base + "/paths/path_1"

        async def queries(name, **params):
            return (await post(path_base + "/queries", {"query": name, "params": params}))["result"]

        async def new_session():
            return (await post("/sessions", {"child_id": child, "path": "path_1"}))["id"]

        def request(action, **fields):
            return {"request_id": str(uuid.uuid4()), "input": {"action": action, **fields}}

        async def execute(action, **fields):
            return await post(f"/sessions/{sid}/executions", request(action, **fields))

        async def poll(execution):
            for _ in range(200):
                if execution["status"] in ("completed", "failed"):
                    return execution
                assert execution["status"] in ("accepted", "processing"), execution.get("error")
                await asyncio.sleep(1)
                response = await api.get("/executions/" + execution["id"])
                assert response.status_code == 200, response.text
                execution = response.json()
            pytest.fail("Path 1 worker did not finish")

        async def finish(execution):
            complete = await poll(execution)
            assert complete["status"] == "completed", complete.get("error")
            return complete["output"]

        def measurements():
            statement = (
                "SELECT objective,score FROM progress_records WHERE path='path_1' "
                f"AND child_id='{uuid.UUID(child)}' ORDER BY objective,score"
            )
            rows = subprocess.check_output(
                ["docker", "exec", db, "psql", "-U", "berri", "-d", "berri_central", "-Atc", statement],
                text=True,
            )
            return [(objective, float(score)) for objective, score in (row.split("|") for row in rows.splitlines())]

        try:
            assert (await api.get(base, headers={"Authorization": other})).status_code == 404
            assert (await api.get(base + "/recommendations")).json()["status"] == "insufficient_assessment_data"
            sid = await new_session()
            quiz = await finish(await execute("start_assessment", skill_id="SK1"))
            aid = quiz["id"]
            questions = quiz["questions"]
            params = {"assessment_id": aid, "question_id": questions[0]["id"]}
            listen = path_base + "/listen"
            transcribe = path_base + "/transcribe"
            listen_params = {**params, "part": "question"}
            assert (await api.post(listen, params=listen_params, headers={"Authorization": other})).status_code == 404
            assert (await api.post(f"/children/{sibling}/paths/path_1/listen", params=listen_params)).status_code == 404
            audio = await api.post(listen, params=listen_params)
            assert audio.status_code == 200, audio.text if audio.status_code != 200 else ""
            assert audio.headers["content-type"] == "audio/wav" and audio.content.startswith(b"RIFF")
            assert audio.headers["cache-control"] == "no-store"
            invalid = await api.post(transcribe, params=params, content=b"not audio",
                                     headers={"content-type": "audio/wav"})
            assert invalid.status_code == 415
            upload = await api.post(transcribe, params=params, content=audio.content,
                                    headers={"content-type": "audio/wav"})
            assert upload.status_code == 200, upload.text
            assert upload.json()["text"].strip()
            assert upload.headers["cache-control"] == "no-store"
            reviewed = upload.json()["text"].strip() if real else "Delayed practice answer"
            assert await finish(await execute("save_answer", assessment_id=aid, question_id=questions[0]["id"],
                                              text=reviewed, skipped=False)) == {"ok": True}
            await finish(await execute("save_answer", assessment_id=aid, question_id=questions[1]["id"],
                                       text="", skipped=True))
            # Start a different Central session to emulate leaving the learner screen.
            assert (await api.patch(f"/sessions/{sid}", json={"status": "cancelled"})).status_code == 200
            sid = await new_session()
            resumed = await queries("assessment", assessment_id=aid)
            assert resumed["current_question_index"] == 2
            assert resumed["answers"] == {questions[0]["id"]: reviewed}
            assert resumed["skipped_questions"] == [questions[1]["id"]]
            for q in questions[2:]:
                await finish(await execute("save_answer", assessment_id=aid, question_id=q["id"],
                                           text="", skipped=True))
            assert (await queries("assessment", assessment_id=aid))["current_question_index"] is None

            submit = request("submit_assessment", assessment_id=aid)
            if not real:
                from urllib.parse import urlsplit
                parsed = urlsplit(URL)
                assert parsed.scheme == "http" and parsed.hostname == "127.0.0.1"
                # Dispatch the request, then close the client connection without reading its response.
                payload = json.dumps(submit).encode()
                with socket.create_connection((parsed.hostname, parsed.port), timeout=5) as sock:
                    headers = (f"POST /api/v1/sessions/{sid}/executions HTTP/1.1\r\n"
                               f"Host: {parsed.netloc}\r\nAuthorization: {api.headers['Authorization']}\r\n"
                               f"Content-Type: application/json\r\nContent-Length: {len(payload)}\r\n\r\n")
                    sock.sendall(headers.encode() + payload)
                for _ in range(30):
                    marker = subprocess.run(["docker", "exec", path, "test", "-f",
                                             f"/service/local/provider-started-{child}"], capture_output=True)
                    if marker.returncode == 0:
                        break
                    await asyncio.sleep(0.25)
                else:
                    pytest.fail("The interrupted submission did not reach the durable worker")
            job = await post(f"/sessions/{sid}/executions", submit)
            if not real:
                assert job["status"] == "processing"
                subprocess.run(["docker", "restart", "--timeout", "1", path], check=True, capture_output=True)
            await finish(job)
            assert (await post(f"/sessions/{sid}/executions", submit))["id"] == job["id"]
            assert (await queries("assessment", assessment_id=aid))["status"] == "submitted"
            assert measurements() == [(f"skill.sk1_c{i}", 0.0) for i in (1, 2, 3)]
            report = {skill["id"]: skill for skill in (await queries("report"))["skills"]}
            assert set(report) == {"SK1", "SK2"}
            assert report["SK1"]["assessed"] and report["SK1"]["components"] == dict.fromkeys(("C1", "C2", "C3"), 0)
            assert not report["SK2"]["assessed"] and report["SK2"]["components"] == dict.fromkeys(("C1", "C2", "C3"))

            if not real:
                failure = await poll(await execute("new_story", skill_id="SK1"))
                assert failure["status"] == "failed"
                assert failure["error"]["details"]["path_error_code"] == "GENERATION_FAILED"
            story = await finish(await execute("new_story", skill_id="SK1"))
            story_id = story["id"]
            assert story["story"] and story["question"] and story["evaluation_status"] is None
            assert (await finish(await execute("story_progress", story_id=story_id)))["status"] == "reading"
            assert (await api.patch(f"/sessions/{sid}", json={"status": "cancelled"})).status_code == 200
            sid = await new_session()
            resumed_story = await queries("story", story_id=story_id)
            assert resumed_story["story"] == story["story"] and resumed_story["status"] == "reading"
            story_audio = await api.post(listen, params={"story_id": story_id, "part": "question"})
            assert story_audio.status_code == 200
            story_text = await api.post(transcribe, params={"story_id": story_id}, content=story_audio.content,
                                        headers={"content-type": "audio/wav"})
            assert story_text.status_code == 200, story_text.text
            answer = await execute("story_answer", story_id=story_id, text=story_text.json()["text"])
            if not real:
                assert answer["status"] == "processing"
                pending = await queries("story", story_id=story_id)
                assert pending["evaluation_status"] == "pending" and pending["answer"] == story_text.json()["text"]
            scored = await finish(answer)
            assert scored["status"] == "answered" and scored["evaluation_status"] == "scored"
            assert await finish(answer) == scored
            rows = measurements()
            assert len(rows) == 4 and sum(score > 0 for _, score in rows) == 1
            updated = {skill["id"]: skill for skill in (await queries("report"))["skills"]}
            assert sum(score > 0 for score in updated["SK1"]["components"].values()) == 1
            summaries = (await api.get(base + "/results")).json()
            assert summaries["total"] == 2 and "Delayed practice answer" not in str(summaries)
        finally:
            for target in (child, sibling):
                route = f"/children/{target}"
                assert (await api.delete(route)).status_code in (202, 204)
                for _ in range(30):
                    deletion = await api.get(route + "/deletion-status")
                    if deletion.json()["status"] == "completed":
                        break
                    await asyncio.sleep(1)
                assert (await api.delete(route)).status_code == 204
        assert measurements() == []
        code = """
import os, sqlite3, sys
with sqlite3.connect(os.environ["PATH1_DATABASE"]) as db:
    for table in ("quizzes", "stories", "executions"):
        assert not db.execute(f"SELECT 1 FROM {table} WHERE child=?", (sys.argv[1],)).fetchone()
"""
        subprocess.run(["docker", "exec", path, "python", "-c", code, child], check=True)
