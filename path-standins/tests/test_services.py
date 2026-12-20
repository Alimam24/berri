"""Tests with simulated answers and drawings. Run from the path-standins folder:
    python -m unittest discover -s tests -t .
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from app import config, content, db
from app.ai.drawing import ink_length
from app.ai.evaluation import AnswerEvaluator, parse_reply
from app.ai.llm import LLMClient
from app.ai.stories import validate_story
from app.errors import ServiceError
from app.services import assessments, challenges, children, stories


def line(x1, y1, x2, y2, steps=20):
    return [[x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps] for i in range(steps + 1)]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        # copy the real content so tests can add a rubric without touching the project
        shutil.copytree(Path(__file__).resolve().parent.parent / "data", self.tmp / "data")
        self._old = (config.DB_PATH, config.DATA_DIR, config.MOCK_DRAWING_OUTCOME)
        config.DB_PATH = self.tmp / "test.db"
        config.DATA_DIR = self.tmp / "data"
        config.MOCK_DRAWING_OUTCOME = ""
        content.clear_cache()
        db.init_db()
        self.child = children.create_child("  Yara ")

    def tearDown(self):
        config.DB_PATH, config.DATA_DIR, config.MOCK_DRAWING_OUTCOME = self._old
        content.clear_cache()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def add_rubric(self, skill_id):
        (config.DATA_DIR / "rubrics" / f"{skill_id}.json").write_text(json.dumps({
            "skill_id": skill_id, "scale": [0, 1, 2],
            "levels": {"0": "a", "1": "b", "2": "c"},
            "level_thresholds": {"beginning": 0, "developing": 5, "secure": 9},
        }))

    def finish_quiz(self, skill_id="cooperation", text="I would help my friend because we are a team and it matters"):
        a = assessments.start_or_resume(self.child["id"], skill_id)
        for q in a["questions"]:
            assessments.save_answer(a["id"], q["id"], text)
        assessments.submit(a["id"])
        return a["id"]


class ChildrenTests(Base):
    def test_name_is_tidied_and_required(self):
        self.assertEqual(self.child["name"], "Yara")
        with self.assertRaises(ServiceError):
            children.create_child("   ")
        with self.assertRaises(ServiceError):
            children.create_child("x" * 31)

    def test_overview(self):
        o = children.overview(self.child["id"])
        self.assertEqual(len(o["skills"]), 4)
        self.assertFalse(next(s for s in o["skills"] if s["id"] == "respecting_opinions")["available"])
        self.assertEqual(o["problem_solving"], {"done": 0, "total": 6})


class AssessmentTests(Base):
    def test_resume_returns_same_quiz_and_answers(self):
        a = assessments.start_or_resume(self.child["id"], "cooperation")
        assessments.save_answer(a["id"], "C1-Q1", "Share it")
        b = assessments.start_or_resume(self.child["id"], "cooperation")
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(b["answers"], {"C1-Q1": "Share it"})
        self.assertNotIn("source", b["questions"][0])  # child view has no sources

    def test_incomplete_skill_is_blocked(self):
        with self.assertRaises(ServiceError) as e:
            assessments.start_or_resume(self.child["id"], "respecting_opinions")
        self.assertEqual(e.exception.code, "skill_not_ready")

    def test_submit_needs_all_answers(self):
        a = assessments.start_or_resume(self.child["id"], "cooperation")
        with self.assertRaises(ServiceError):
            assessments.submit(a["id"])

    def test_without_rubric_answers_wait_and_no_level(self):
        aid = self.finish_quiz()
        r = assessments.report(aid)
        self.assertTrue(all(i["status"] == "pending_rubric" for i in r["items"]))
        self.assertIsNone(r["level"])
        with self.assertRaises(ServiceError):
            assessments.save_answer(aid, "C1-Q1", "late change")

    def test_rubric_added_later_then_evaluate(self):
        aid = self.finish_quiz()
        self.add_rubric("cooperation")
        r = assessments.evaluate(aid)
        self.assertTrue(all(i["status"] == "scored" for i in r["items"]))
        self.assertEqual(r["level"], "secure")  # mock: long answers -> 2 each -> 12
        self.assertEqual(assessments.latest_level(self.child["id"], "cooperation"), "secure")

    def test_bad_model_reply_needs_adult_review(self):
        class Broken(LLMClient):
            def complete(self, system, prompt):
                return '{"score": 7}'
        result = AnswerEvaluator(Broken()).evaluate(
            {"name": "x"}, {"id": "q", "scenario": "s", "question": "q"}, "an answer", {"scale": [0, 1, 2]})
        self.assertEqual(result["status"], "error")
        self.assertIsNone(result["score"])

    def test_parse_reply(self):
        self.assertEqual(parse_reply('```json\n{"score": 1, "reason": "ok"}\n```', [0, 1, 2])[0], 1)
        with self.assertRaises(ValueError):
            parse_reply("no json here", [0, 1, 2])


class StoryTests(Base):
    def test_sample_stories_follow_design_rules(self):
        for s in content.sample_stories():
            self.assertEqual(validate_story(s), [], s["id"])

    def test_story_needs_quiz_first(self):
        with self.assertRaises(ServiceError) as e:
            stories.create_or_resume(self.child["id"], "cooperation")
        self.assertEqual(e.exception.code, "assessment_needed")

    def test_read_and_answer(self):
        self.finish_quiz()
        s = stories.create_or_resume(self.child["id"], "cooperation")
        self.assertEqual(stories.create_or_resume(self.child["id"], "cooperation")["id"], s["id"])  # resume
        stories.set_progress(s["id"], 2)
        self.assertEqual(stories.get_story(s["id"])["current_scene"], 2)
        with self.assertRaises(ServiceError):
            stories.answer(s["id"], "  ")
        done = stories.answer(s["id"], "Because the team needs everyone")
        self.assertEqual(done["status"], "answered")
        self.assertNotEqual(stories.create_or_resume(self.child["id"], "cooperation")["id"], s["id"])


class ChallengeTests(Base):
    def test_assigned_in_order_no_choice(self):
        cur = challenges.current(self.child["id"])
        self.assertEqual((cur["challenge"]["id"], cur["number"], cur["total"]), ("river", 1, 6))
        with self.assertRaises(ServiceError) as e:
            challenges.submit(self.child["id"], "kite", [line(0, 0, 300, 0)])
        self.assertEqual(e.exception.code, "not_assigned")

    def test_blank_is_not_counted(self):
        with self.assertRaises(ServiceError) as e:
            challenges.submit(self.child["id"], "river", [[[10, 10], [12, 12]]])
        self.assertEqual(e.exception.code, "blank_drawing")
        self.assertEqual(challenges.current(self.child["id"])["tries"], 0)

    def test_outcomes_tries_and_effort_completion(self):
        small = [line(0, 0, 150, 0)]  # 150 units -> ineffective
        for i in range(3):
            r = challenges.submit(self.child["id"], "river", small)
        self.assertEqual(r["outcome"], "ineffective")
        self.assertEqual(r["tries"], 3)
        self.assertTrue(r["promote_continue"])
        done = challenges.complete(self.child["id"], "river")
        self.assertEqual(done["kind"], "effort")
        self.assertEqual(done["next"]["challenge"]["id"], "kite")

    def test_solved_and_progress(self):
        big = [line(0, 0, 400, 0), line(0, 100, 400, 100)]  # 800 units -> correct
        self.assertEqual(challenges.submit(self.child["id"], "river", big)["outcome"], "correct")
        self.assertEqual(challenges.complete(self.child["id"], "river")["kind"], "solved")
        p = challenges.progress(self.child["id"])
        self.assertEqual(p["done"], 1)
        self.assertEqual([i["status"] for i in p["items"]][:3], ["done", "up_next", "coming_up"])
        self.assertNotIn("instruction", p["items"][2])  # coming-up stays hidden

    def test_finish_all(self):
        config.MOCK_DRAWING_OUTCOME = "correct"
        for ch in content.challenges():
            challenges.submit(self.child["id"], ch["id"], [line(0, 0, 100, 0)])
            challenges.complete(self.child["id"], ch["id"])
        self.assertTrue(challenges.current(self.child["id"])["finished"])

    def test_bad_strokes_rejected(self):
        with self.assertRaises(ServiceError):
            challenges.submit(self.child["id"], "river", [["a", "b"]])
        self.assertAlmostEqual(ink_length([line(0, 0, 30, 40)]), 50)


if __name__ == "__main__":
    unittest.main()
