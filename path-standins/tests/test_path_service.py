"""The stand-in Path services (app/path_service.py) speak the Central contract correctly.
Run from the path-standins folder:  python -m unittest discover -s tests -t .
"""
import importlib
import json
import os
import shutil
import tempfile
import unittest
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from app import config, content

TOKEN = "test-token"


def load_service(path_name):
    os.environ["BERRI_PATH"] = path_name
    os.environ["BERRI_SERVICE_TOKEN"] = TOKEN
    import app.path_service as module
    return importlib.reload(module)


def line(x1, y1, x2, y2, steps=20):
    return [[x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps] for i in range(steps + 1)]


class Base(unittest.TestCase):
    PATH = "path_1"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copytree(Path(__file__).resolve().parent.parent / "data", self.tmp / "data")
        self._old = (config.DB_PATH, config.DATA_DIR, config.MOCK_DRAWING_OUTCOME)
        config.DB_PATH, config.DATA_DIR, config.MOCK_DRAWING_OUTCOME = self.tmp / "p.db", self.tmp / "data", ""
        content.clear_cache()
        self.module = load_service(self.PATH)
        self.client = TestClient(self.module.app)
        self.client.__enter__()
        self.child = str(uuid.uuid4())
        self.headers = {"Authorization": f"Bearer {TOKEN}"}

    def tearDown(self):
        self.client.__exit__(None, None, None)
        config.DB_PATH, config.DATA_DIR, config.MOCK_DRAWING_OUTCOME = self._old
        content.clear_cache()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_action(self, action, child=None, request_id=None, name="Yara", **data):
        body = {"request_id": request_id or str(uuid.uuid4()), "child_id": child or self.child,
                "session_id": str(uuid.uuid4()), "child_profile": {"display_name": name},
                "input": {"action": action, **data}, "metadata": {}}
        r = self.client.post("/v1/executions", json=body, headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def ask(self, query, child=None, name="Yara", **params):
        body = {"request_id": str(uuid.uuid4()), "child_id": child or self.child,
                "child_profile": {"display_name": name}, "query": query, "params": params}
        return self.client.post("/v1/queries", json=body, headers=self.headers)


class Path1Tests(Base):
    PATH = "path_1"

    def test_quiz_story_flow(self):
        quiz = self.run_action("start_assessment", skill_id="cooperation")
        self.assertEqual(quiz["status"], "completed")
        a = quiz["result"]["output"]
        self.assertEqual(a["child_name"], "Yara")
        self.assertIsNone(quiz["result"].get("summary"))  # starting is not a reportable milestone

        for q in a["questions"]:
            saved = self.run_action("save_answer", assessment_id=a["id"], question_id=q["id"],
                                    text="I would help my friend because we are a team")
            self.assertEqual(saved["result"]["output"], {"ok": True})
        sent = self.run_action("submit_assessment", assessment_id=a["id"])
        summary = sent["result"]["summary"]
        self.assertEqual((sent["result"]["kind"], summary["skill_id"], summary["status"]),
                         ("assessment_summary", "cooperation", "submitted"))
        self.assertNotIn("team", json.dumps(sent["result"]))  # answers stay inside the Path

        report = self.ask("report", assessment_id=a["id"]).json()["result"]
        self.assertEqual(report["items"][0]["answer"], "I would help my friend because we are a team")

        story = self.run_action("new_story", skill_id="cooperation")["result"]["output"]
        self.run_action("story_progress", story_id=story["id"], scene=1)
        done = self.run_action("story_answer", story_id=story["id"], text="We share the work")
        self.assertEqual(done["result"]["summary"]["status"], "answered")
        self.assertEqual(done["result"]["output"]["status"], "answered")
        listed = self.ask("stories").json()["result"]
        self.assertEqual([s["id"] for s in listed], [story["id"]])
        skills = {s["id"]: s for s in self.ask("overview").json()["result"]["skills"]}
        self.assertEqual(skills["cooperation"]["assessment"]["status"], "submitted")

    def test_errors_and_ownership(self):
        failed = self.run_action("submit_assessment", assessment_id=999)
        self.assertEqual((failed["status"], failed["error"]["code"]), ("failed", "not_found"))
        self.assertEqual(self.run_action("dance")["error"]["code"], "unknown_action")

        a = self.run_action("start_assessment", skill_id="cooperation")["result"]["output"]
        other = str(uuid.uuid4())
        # another child (another family) cannot read or change this quiz
        self.assertEqual(self.ask("report", child=other, assessment_id=a["id"]).status_code, 404)
        stolen = self.run_action("save_answer", child=other, assessment_id=a["id"], question_id="x", text="hi")
        self.assertEqual(stolen["error"]["code"], "not_found")
        self.assertEqual(self.ask("nope").status_code, 404)
        early = self.run_action("new_story", skill_id="cooperation")
        self.assertEqual(early["error"]["code"], "assessment_needed")

    def test_idempotency_auth_and_name_sync(self):
        rid = str(uuid.uuid4())
        first = self.run_action("start_assessment", request_id=rid, skill_id="cooperation")
        again = self.run_action("start_assessment", request_id=rid, skill_id="cooperation")
        self.assertEqual(first, again)
        polled = self.client.get(f"/v1/executions/{first['execution_id']}", headers=self.headers).json()
        self.assertEqual(polled, first)

        self.assertEqual(self.client.post("/v1/queries", json={}, headers={"Authorization": "Bearer no"}).status_code, 401)
        self.run_action("start_assessment", name="Yari", skill_id="cooperation")
        view = self.ask("assessment", name="Yari", assessment_id=first["result"]["output"]["id"]).json()["result"]
        self.assertEqual(view["child_name"], "Yari")


class Path2Tests(Base):
    PATH = "path_2"

    def test_drawing_flow(self):
        current = self.ask("current").json()["result"]
        cid = current["challenge"]["id"]
        blank = self.run_action("submit_drawing", challenge_id=cid, strokes=[])
        self.assertEqual((blank["status"], blank["error"]["code"]), ("failed", "blank_drawing"))

        drawing = [line(20, 150, 380, 150), line(200, 20, 200, 280)]
        sent = self.run_action("submit_drawing", challenge_id=cid, strokes=drawing)
        self.assertIn(sent["result"]["output"]["outcome"], ("correct", "partially_correct", "ineffective", "incorrect"))
        self.assertIsNone(sent["result"].get("summary"))

        done = self.run_action("complete_challenge", challenge_id=cid)
        self.assertEqual(done["result"]["summary"]["challenge_id"], cid)
        self.assertEqual(done["result"]["progress"][0]["details"], {"done": 1, "total": current["total"]})
        self.assertEqual(self.ask("progress").json()["result"]["done"], 1)
        self.assertNotEqual(self.ask("current").json()["result"]["challenge"]["id"], cid)


if __name__ == "__main__":
    unittest.main()
