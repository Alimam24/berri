import hashlib
import json
import os
import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from pathlib import Path
from threading import Event
from unittest.mock import patch
from uuid import uuid4

import yaml
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from app import ROOT, assessment_objective, create_app, read_catalog
from drawings import render_strokes
from store import Store


def uid():
    return str(uuid4())


class FixtureModel:
    def __init__(self):
        self.calls = []
        self.label = "Partially Correct"
        self.running = Event()
        self.release = Event()
        self.release.set()

    def classify(self, image, challenge, _title, _instruction):
        self.calls.append((challenge, image.size, image.mode))
        self.running.set()
        if not self.release.wait(5):
            raise RuntimeError("Fixture worker was never released")
        return self.label


class ContractTest(unittest.TestCase):
    skill_objective = "skill.problem_solving_fixture"

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.filename = Path(self.scratch.name) / "service.sqlite3"
        self.token = uid()
        registry = Path(self.scratch.name) / "test-skill-registry.json"
        registry.write_text(json.dumps({"version": "test-only", "skills": [{
            "id": "fixture", "catalogue_id": "fixture", "display_name": "Test fixture",
            "source_objectives": [self.skill_objective],
        }]}))
        environment = patch.dict(os.environ, {
            "BERRI_ENVIRONMENT": "test",
            "BERRI_SERVICE_TOKEN": self.token,
            "BERRI_PATH2_DB": str(self.filename),
            "BERRI_PATH2_RETENTION_DAYS": "0",
            "BERRI_PATH2_SCENES": str(ROOT / "scenes"),
            "BERRI_PATH2_SKILL_OBJECTIVE": self.skill_objective,
            "BERRI_PATH2_SKILL_REGISTRY_FILE": str(registry),
        })
        environment.start()
        self.addCleanup(environment.stop)
        self.headers = {"Authorization": "Bearer " + self.token}
        self.child = uid()
        self.model = FixtureModel()
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.client = self.stack.enter_context(TestClient(create_app(lambda: self.model), headers=self.headers))

    def drawing(self, challenge="PS-101"):
        return {"request_id": uid(), "child_id": self.child, "session_id": uid(),
                "challenge_id": f"p2.{challenge}",
                "input": {"action": "submit_drawing", "challenge_id": challenge,
                          "strokes": [[[150, 100], [170, 220]]]}}

    def complete(self, challenge="PS-101"):
        return {**self.drawing(challenge), "input": {"action": "complete_challenge", "challenge_id": challenge}}

    def query(self, name="current", **changes):
        body = {"request_id": uid(), "child_id": self.child, "query": name, "params": {}}
        return self.client.post("/v1/queries", json={**body, **changes})

    def post(self, body):
        return self.client.post("/v1/executions", json=body)

    def poll(self, execution_id):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            response = self.client.get(f"/v1/executions/{execution_id}")
            self.assertEqual(response.status_code, 200)
            if response.json()["status"] in {"completed", "failed"}:
                return response.json()
            time.sleep(0.01)
        self.fail("The job did not reach a terminal state")

    def test_health_auth_trace_and_common_errors(self):
        self.assertEqual(self.client.get("/health", headers={"Authorization": ""}).status_code, 200)
        self.assertEqual(self.client.get("/ready").status_code, 200)
        for token in ("", "Bearer invalid"):
            response = self.client.get("/ready", headers={"Authorization": token})
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json()["error"]["code"], "UNAUTHORIZED")
        trace, correlation = uid(), uid()
        response = self.client.get("/unknown", headers={"X-Request-ID": trace, "X-Correlation-ID": correlation})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.headers["X-Request-ID"], trace)
        self.assertEqual(response.headers["X-Correlation-ID"], correlation)
        self.assertEqual(response.json()["error"]["code"], "NOT_FOUND")
        self.assertIn("error", self.client.put("/v1/executions").json())
        self.assertEqual(self.client.get(f"/v1/executions/{uid()}").status_code, 404)
        self.assertEqual(self.client.delete("/v1/children/not-a-uuid").status_code, 422)

    def test_validation_and_no_attempts(self):
        self.assertEqual(self.query("Bad!").status_code, 422)
        self.assertEqual(self.query("unknown").status_code, 404)
        self.assertEqual(self.query(params={"unexpected": 0}).status_code, 422)
        drawing = self.drawing()
        for strokes, code in [
            ([], "blank_drawing"), ([[[True, 10], [100, 200]]], "INVALID_REQUEST"),
            ([[[1, 2, 3]]], "INVALID_REQUEST"),
            ([[]] * 601, "INVALID_REQUEST"), ([[[0, 0]] * 30001], "too_many_points"),
        ]:
            response = self.post({**drawing, "input": {**drawing["input"], "strokes": strokes}})
            self.assertEqual(response.status_code, 422)
            self.assertEqual(response.json()["error"]["code"], code)
        for invalid in ("NaN", "Infinity", "1e400"):
            response = self.client.post("/v1/executions", content=json.dumps(drawing).replace("150", invalid),
                                        headers={"Content-Type": "application/json"})
            self.assertEqual(response.status_code, 422)
        response = self.client.post("/v1/executions", content=b" " * (1024 * 1024 + 1),
                                    headers={"Content-Type": "application/json"})
        self.assertEqual(response.status_code, 413)
        self.assertEqual(self.post({**drawing, "challenge_id": "PS-101"}).status_code, 422)
        self.assertEqual(self.post(self.drawing("river")).status_code, 404)
        self.assertEqual(self.post(self.drawing("PS-104")).status_code, 409)
        self.assertEqual(self.post(self.complete()).status_code, 409)
        self.assertEqual(self.query().json()["result"]["tries"], 0)
        self.assertEqual(self.model.calls, [])

    def test_success_duplicate_progress_and_restart(self):
        drawing = self.drawing()
        self.model.release.clear()
        self.addCleanup(self.model.release.set)
        with ThreadPoolExecutor(max_workers=2) as workers:
            responses = list(workers.map(self.post, (drawing, drawing)))
        self.assertEqual([response.status_code for response in responses], [202, 202])
        ids = [response.json()["execution_id"] for response in responses]
        self.assertEqual(ids[0], ids[1])
        self.assertTrue(self.model.running.wait(2))
        self.assertEqual(self.post(self.complete()).status_code, 409)
        for changed in ({"metadata": {"changed": True}}, {"challenge_id": None}, {"child_id": uid()}):
            conflict = self.post({**drawing, **changed})
            self.assertEqual(conflict.status_code, 409)
            self.assertEqual(conflict.json()["error"]["code"], "CONFLICT")
        self.model.release.set()
        terminal = self.poll(ids[0])
        self.assertEqual(terminal["request_id"], drawing["request_id"])
        self.assertEqual(set(terminal["result"]), {"kind", "summary", "progress", "output"})
        self.assertIsNone(terminal["result"]["summary"])
        self.assertEqual(terminal["result"]["progress"], [])
        self.assertEqual(terminal["result"]["output"]["tries"], 1)
        self.assertEqual(terminal["result"]["output"]["outcome"], "partially_correct")
        self.assertEqual(self.model.calls, [("PS-101", (800, 600), "RGB")])
        self.assertEqual(self.post(drawing).json(), terminal)
        self.assertEqual(self.query(child_id=uid()).json()["result"]["tries"], 0)
        completion = self.complete()
        done = self.post(completion).json()
        self.assertEqual(done["result"]["output"]["kind"], "effort")
        self.assertEqual(done["result"]["output"]["next"]["challenge"]["id"], "PS-104")
        self.assertEqual(done["result"]["output"]["strokes"], drawing["input"]["strokes"])
        self.assertEqual(done["result"]["progress"][0]["objective"], "metric.problem_solving.challenge_completion")
        self.assertEqual(self.post(completion).json(), done)
        self.assertEqual(self.post(self.complete()).status_code, 409)
        progress = self.query("progress").json()["result"]
        self.assertEqual([item["status"] for item in progress["items"]],
                         ["done", "up_next", "coming_up", "coming_up", "coming_up"])
        self.stack.close()
        with TestClient(create_app(lambda: self.model), headers=self.headers) as restarted:
            self.assertEqual(restarted.get(f"/v1/executions/{ids[0]}").json(), terminal)
            self.assertEqual(restarted.post("/v1/executions", json=drawing).json(), terminal)
        self.assertEqual(len(self.model.calls), 1)

    def test_completed_level_replays_keep_unlocks_and_best_drawing(self):
        original = self.drawing()
        result = self.post(original)
        self.assertEqual(result.status_code, 202)
        self.poll(result.json()["execution_id"])
        self.assertEqual(self.post(self.complete()).status_code, 200)

        def replay(challenge="PS-101", x=50):
            body = self.drawing(challenge)
            body["input"].update(replay=True, strokes=[[[x, 80], [x + 20, 240]]])
            return body

        def check_progress(outcome, strokes):
            progress = self.query("progress").json()["result"]
            self.assertEqual(progress["done"], 1)
            self.assertEqual([item["status"] for item in progress["items"]],
                             ["done", "up_next", "coming_up", "coming_up", "coming_up"])
            self.assertEqual(progress["items"][0]["best_outcome"], outcome)
            self.assertEqual(progress["items"][0]["strokes"], strokes)
            self.assertEqual(self.query().json()["result"]["challenge"]["id"], "PS-104")

        self.assertEqual(self.post(replay("PS-104")).status_code, 409)
        self.assertEqual(self.post(replay("PS-108")).status_code, 409)
        self.assertEqual(self.post({**replay(), "child_id": uid()}).status_code, 409)
        baseline = original["input"]["strokes"]
        check_progress("partially_correct", baseline)
        self.model.label = "Incorrect"
        self.model.release.clear()
        self.addCleanup(self.model.release.set)
        lower = replay()
        execution = self.post(lower).json()
        check_progress("partially_correct", baseline)
        self.model.release.set()
        scored = self.poll(execution["execution_id"])
        self.assertEqual(scored["result"]["output"]["outcome"], "incorrect")
        self.assertEqual(scored["result"]["output"]["tries"], 1)
        self.assertEqual(self.post(lower).json(), scored)
        check_progress("partially_correct", baseline)

        self.model.label = "Correct"
        higher = replay(x=90)
        scored = self.poll(self.post(higher).json()["execution_id"])
        self.assertEqual(scored["result"]["output"]["outcome"], "correct")
        self.assertIsNone(scored["result"]["summary"])
        self.assertEqual(scored["result"]["progress"], [])
        check_progress("correct", higher["input"]["strokes"])
        self.assertEqual(self.post(self.complete()).status_code, 409)
        self.stack.close()
        with TestClient(create_app(lambda: self.model), headers=self.headers) as restarted:
            with patch.object(self, "client", restarted):
                check_progress("correct", higher["input"]["strokes"])

    def test_failure_and_erasure_during_inference(self):
        self.model.label = "unknown model label"
        execution = self.post(self.drawing()).json()
        failed = self.poll(execution["execution_id"])
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["error"]["code"], "inference_failed")
        self.assertEqual(self.query().json()["result"]["tries"], 0)

        self.model.running.clear()
        self.model.release.clear()
        self.addCleanup(self.model.release.set)
        execution = self.post(self.drawing()).json()
        self.assertTrue(self.model.running.wait(2))
        deleted = f"/v1/children/{self.child}"
        self.assertEqual(self.client.delete(deleted).status_code, 204)
        self.assertEqual(self.client.delete(deleted).status_code, 204)
        self.model.release.set()
        self.assertEqual(self.client.get("/v1/executions/" + execution["execution_id"]).status_code, 404)
        self.assertEqual(self.query().json()["result"]["tries"], 0)

    def finish_challenges(self, labels):
        for index, (challenge, label) in enumerate(zip(read_catalog(), labels, strict=True), 1):
            if label is not None:
                self.model.label = label
                drawing = self.post(self.drawing(challenge["id"]))
                self.assertEqual(drawing.status_code, 202)
                self.assertEqual(self.poll(drawing.json()["execution_id"])["status"], "completed")
            completion = self.complete(challenge["id"])
            response = self.post(completion)
            self.assertEqual(response.status_code, 200, response.text)
            progress = response.json()["result"]["progress"]
            self.assertEqual(progress[0], {
                "objective": "metric.problem_solving.challenge_completion", "level": None,
                "score": 20 * index, "details": {"done": index, "total": 5, "unit": "percent"},
            })
            self.assertEqual(len(progress), 1 if index < 5 else 2)
        return completion, response.json()

    def test_assessment_scoring(self):
        for labels, score, counts, stars in (
            (["Correct"] * 5, 100, (5, 0, 0), 15),
            (["Partially Correct"] * 5, 50, (0, 5, 0), 10),
            (["Incorrect"] * 5, 0, (0, 0, 5), 5),
            (["Correct"] * 2 + ["Partially Correct"] * 2 + ["Incorrect"], 60, (2, 2, 1), 11),
        ):
            with self.subTest(score=score):
                self.child = uid()
                _, final = self.finish_challenges(labels)
                observation = final["result"]["progress"][1]
                self.assertEqual(observation["objective"], self.skill_objective)
                self.assertEqual(observation["score"], score)
                details = observation["details"]
                self.assertEqual(tuple(details[f"{outcome}_count"] for outcome in
                                       ("correct", "partially_correct", "incorrect")), counts)
                self.assertEqual(details["earned_stars"], stars)
                self.assertEqual(details["maximum_stars"], 15)
                self.assertEqual(details["completed_challenges"], 5)
                self.assertEqual(details["total_challenges"], 5)
                self.assertEqual(details["completion_percentage"], 100)
                self.assertEqual(details["source"], "path_2")
                self.assertEqual(details["scoring_version"], "1.0")
                self.assertEqual(details["attempt_policy"], "last_attempt")

    def test_assessment_objective_requires_registry_mapping(self):
        with patch.dict(os.environ, {"BERRI_PATH2_SKILL_OBJECTIVE": ""}):
            self.assertIsNone(assessment_objective())
        with patch.dict(os.environ, {"BERRI_PATH2_SKILL_OBJECTIVE": "skill.unmapped_fixture"}):
            with self.assertRaisesRegex(RuntimeError, "appear exactly once"):
                assessment_objective()

    def test_assessment_skips_missing_historical_attempt(self):
        for index, challenge in enumerate(read_catalog()):
            challenge_id = challenge["id"]
            drawing = self.post(self.drawing(challenge_id)).json()
            self.assertEqual(self.poll(drawing["execution_id"])["status"], "completed")
            if index == 4:
                with closing(sqlite3.connect(self.filename)) as db, db:
                    db.execute("DELETE FROM executions WHERE child=? AND challenge='PS-101' AND strokes IS NOT NULL",
                               (self.child,))
            completion = self.post(self.complete(challenge_id)).json()
            self.assertEqual(len(completion["result"]["progress"]), 1)
        self.assertEqual(completion["result"]["progress"][0]["score"], 100)

    def test_assessment_last_successful_attempt_and_restart(self):
        for label in ("Correct", "Incorrect", "Partially Correct"):
            self.model.label = label
            drawing = self.post(self.drawing()).json()
            self.assertEqual(self.poll(drawing["execution_id"])["status"], "completed")
        self.model.label = "invalid"
        self.model.release.clear()
        try:
            pending = self.post(self.drawing()).json()
            refused = self.post(self.complete())
            self.assertEqual(refused.status_code, 409)
            self.assertEqual(refused.json()["error"]["message"], "Wait for the drawing result first.")
        finally:
            self.model.release.set()
        self.assertEqual(self.poll(pending["execution_id"])["status"], "failed")
        completion, final = self.finish_challenges([None] + ["Correct"] * 4)
        assessment = final["result"]["progress"][1]
        self.assertEqual(assessment["score"], 90)
        self.assertEqual(assessment["details"]["challenge.PS-101.outcome"], "partially_correct")
        self.assertEqual(assessment["details"]["challenge.PS-101.stars"], 2)
        self.assertEqual(self.post(completion).json(), final)
        self.assertEqual(self.post({**completion, "request_id": uid()}).status_code, 409)
        self.stack.close()
        with TestClient(create_app(lambda: self.model), headers=self.headers) as restarted:
            self.assertEqual(restarted.post("/v1/executions", json=completion).json(), final)
            self.assertEqual(restarted.get(f"/v1/executions/{final['execution_id']}").json(), final)
        with closing(sqlite3.connect(self.filename)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM completions").fetchone()[0], 5)
            self.assertEqual(db.execute(
                "SELECT count(*) FROM executions WHERE json_extract(result, '$.progress[1].objective') = ?",
                (self.skill_objective,),
            ).fetchone()[0], 1)

    def test_worker_unavailable_and_database_lock(self):
        with self.assertRaisesRegex(RuntimeError, "Another Path 2 process"):
            with TestClient(create_app(lambda: self.model)):
                self.fail("Two model workers acquired the same database")
        with patch.dict(os.environ, {"BERRI_PATH2_DB": str(self.filename.with_name("unavailable.sqlite3"))}):
            with TestClient(create_app(lambda: None), headers=self.headers) as unavailable:
                self.assertEqual(unavailable.get("/health").status_code, 200)
                self.assertEqual(unavailable.get("/ready").status_code, 503)
                response = unavailable.post("/v1/executions", json=self.drawing())
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json()["error"]["code"], "SERVICE_UNAVAILABLE")

    def test_session_events_are_optional_and_read_only(self):
        event = {"event_id": uid(), "child_id": self.child, "session_id": uid(),
                 "event": "session.expired", "occurred_at": "2026-12-20T12:00:00Z"}
        for event_name in ("session.expired", "session.expired", "session.future"):
            response = self.client.post("/v1/session-events", json={**event, "event": event_name})
            self.assertEqual(response.status_code, 202)
        self.assertEqual(self.query().json()["result"]["tries"], 0)
        self.assertEqual(self.post(self.drawing()).status_code, 202)
        self.assertEqual(self.client.post("/v1/session-events", json={**event, "occurred_at": "2026-12-20"}).status_code, 422)

    def test_production_docs_are_hidden(self):
        with patch.dict(os.environ, {"BERRI_ENVIRONMENT": "production", "BERRI_PATH2_RETENTION_DAYS": "30",
                                     "BERRI_PATH2_DB": str(self.filename.with_name("production.sqlite3"))}):
            with TestClient(create_app(lambda: self.model), headers=self.headers) as production:
                for route in ("/docs", "/redoc", "/openapi.json"):
                    self.assertEqual(production.get(route).status_code, 404)

    def test_processing_execution_recovers_on_startup(self):
        filename = self.filename.with_name("interrupted.sqlite3")
        store = Store(filename, read_catalog())
        body = self.drawing()
        strokes = body["input"]["strokes"]
        png = render_strokes(ROOT / "scenes/PS-101.png", strokes)
        accepted = store.execute(body["request_id"], self.child, body["session_id"], "PS-101",
                                 ("test fingerprint", "legacy"), (png, strokes))
        self.assertEqual(store.claim()["id"], accepted["execution_id"])
        with patch.dict(os.environ, {"BERRI_PATH2_DB": str(filename)}):
            with TestClient(create_app(lambda: self.model), headers=self.headers) as restarted:
                with patch.object(self, "client", restarted):
                    terminal = self.poll(accepted["execution_id"])
        self.assertEqual(terminal["status"], "completed")
        self.assertEqual(terminal["result"]["output"]["tries"], 1)
        self.assertEqual(len(self.model.calls), 1)

    def test_solved_status_and_catalogue_finish(self):
        self.model.label = "Correct"
        catalogue = read_catalog()
        for entry in catalogue:
            challenge = entry["id"]
            self.assertEqual(self.query().json()["result"]["challenge"]["id"], challenge)
            execution = self.post(self.drawing(challenge)).json()
            self.assertEqual(self.poll(execution["execution_id"])["result"]["output"]["outcome"], "correct")
            completion = self.complete(challenge)
            with ThreadPoolExecutor(max_workers=2) as workers:
                responses = list(workers.map(self.post, (completion, self.complete(challenge))))
            self.assertEqual(sorted(response.status_code for response in responses), [200, 409])
            done = next(response.json() for response in responses if response.status_code == 200)
            self.assertEqual(done["result"]["output"]["kind"], "solved")
        self.assertEqual(self.query().json()["result"],
                         {"finished": True, "challenge": None, "number": 5, "total": 5, "tries": 0})
        self.assertEqual(len(self.model.calls), 5)

    def test_openapi_and_response_schema(self):
        schema = yaml.safe_load((ROOT / "contracts/path-2.openapi.yaml").read_text(encoding="utf-8"))
        self.assertEqual(schema, self.client.get("/openapi.json").json())
        drawing = self.drawing()
        queued = self.post(drawing)
        result = self.poll(queued.json()["execution_id"])
        response = schema["paths"]["/v1/executions"]["post"]["responses"]["200"]["content"]
        validator = Draft202012Validator({**response["application/json"]["schema"], "components": schema["components"]})
        validator.validate(result)


class StorageMigrationTest(unittest.TestCase):
    def test_legacy_replay_and_retention(self):
        with tempfile.TemporaryDirectory() as scratch:
            filename = Path(scratch) / "legacy.sqlite3"
            execution, request, child = uid(), uid(), uid()
            legacy = hashlib.sha256(b"legacy payload").hexdigest()
            with closing(sqlite3.connect(filename)) as db, db:
                db.execute("""CREATE TABLE executions (
                    id TEXT PRIMARY KEY, request_id TEXT NOT NULL UNIQUE,
                    child TEXT NOT NULL, challenge TEXT NOT NULL, fingerprint TEXT NOT NULL,
                    status TEXT NOT NULL, image BLOB, strokes TEXT, result TEXT, error TEXT)""")
                db.execute("INSERT INTO executions VALUES (?, ?, ?, 'PS-101', ?, 'completed', NULL, '[]', ?, NULL)",
                           (execution, request, child, legacy, '{"output":{"submission_id":1}}'))
            store = Store(filename, read_catalog())
            with store.connect(write=True) as db:
                replay = store.existing(db, request, "new format", legacy)
                self.assertEqual(replay["result"]["kind"], "activity_summary")
                self.assertEqual(replay["execution_id"], execution)
                db.execute("UPDATE executions SET updated_at='2020-01-01T00:00:00+00:00'")
            store.expire_inactive(30)
            with store.connect() as db:
                self.assertIsNone(store.existing(db, request, "new format", legacy))


if __name__ == "__main__":
    unittest.main()
