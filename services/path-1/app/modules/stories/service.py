"""Story lifecycle and presentation within the caller's transaction."""
from app.core.errors import require
from app.database.sqlite import owned
from app.modules.progress.service import skill_ref, state_for


def story_view(row):
    evaluated = row["status"] == "answered"
    return dict(id=row["id"], child_id=row["child"], skill=skill_ref(row["skill"]),
                story=row["story"], question=row["question"], status=row["status"],
                created_at=row["created"], answer=row["answer"],
                evaluation_status="scored" if evaluated else "pending" if row["answer"] else None)


def list_stories(db, child):
    return [dict(id=row["id"], skill_id=row["skill"], status=row["status"], created_at=row["created"])
            for row in db.execute("SELECT * FROM stories WHERE child=? ORDER BY id DESC", (child,))]


def open_story(db, child, action):
    quiz = db.execute("SELECT * FROM quizzes WHERE child=? AND skill=?",
                      (child, action.skill_id)).fetchone()
    require(quiz and quiz["status"] == "submitted", "Complete the assessment first.")
    require(not state_for(quiz).complete, "Skill complete.")
    current = db.execute("SELECT * FROM stories WHERE quiz=? AND status!='answered'",
                         (quiz["id"],)).fetchone()
    if current:
        return quiz["id"], current["id"], story_view(current)
    return quiz["id"], None, None


def record_progress(db, child, action):
    story = owned(db, "stories", child, action.story_id)
    if story["status"] == "new":
        db.execute("UPDATE stories SET status='reading' WHERE id=?", (story["id"],))
    return story["quiz"], story["id"], story_view(owned(db, "stories", child, story["id"]))


def accept_answer(db, child, action):
    story = owned(db, "stories", child, action.story_id)
    require(story["status"] != "answered", "Story already scored.")
    require(story["answer"] in (None, action.text), "Answer already confirmed.")
    db.execute("UPDATE stories SET answer=?, status='reading' WHERE id=?", (action.text, story["id"]))
    return story["quiz"], story["id"], None
