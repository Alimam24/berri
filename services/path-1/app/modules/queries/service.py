"""Validate and dispatch read-only Path 1 queries."""
from app.core.errors import PathFailure
from app.database.sqlite import owned
from app.modules.assessments import service as assessments
from app.modules.progress import service as progress
from app.modules.stories import service as stories


def query(db, body):
    child, name, params = str(body.child_id), body.query, body.params
    allowed = {"assessment": {"assessment_id"}, "report": {"assessment_id"}, "story": {"story_id"}}
    if set(params) - allowed.get(name, set()):
        raise PathFailure(422, "INVALID_INPUT", "Unexpected query parameters.")
    if name == "skills":
        return progress.available_skills()
    if name == "assessment":
        return assessments.quiz_view(owned(db, "quizzes", child, params.get("assessment_id")), body.child_profile)
    if name == "story":
        return stories.story_view(owned(db, "stories", child, params.get("story_id")))
    if name == "stories":
        return stories.list_stories(db, child)
    if "assessment_id" in params:
        owned(db, "quizzes", child, params["assessment_id"])
    return progress.report(db, child)


class QueryService:
    def __init__(self, database):
        self.database = database

    def read(self, body):
        with self.database.transaction(False) as db:
            return dict(request_id=body.request_id, result=query(db, body))
