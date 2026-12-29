"""Central owns the recommendation lifecycle and freezes the inputs to each request."""

import uuid
from datetime import datetime, timedelta
from typing import Literal

from pydantic import Field, model_validator
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from ...core.exceptions import AppError, Conflict, NotFound
from ...core.security import utcnow
from ...database.models import ActivityCompletion, ActivityFeedback, Child, RecommendationItem, RecommendationRequest
from ..children.service import get_accessible
from .service import DetailedActivity, Recommendations, Strict, profile, recommend

RequestRow = RecommendationRequest
Item = RecommendationItem
Completion = ActivityCompletion


class Generate(Strict):
    client_request_id: uuid.UUID
    top_k: int = Field(5, strict=True, ge=1, le=20)


class RankedActivity(DetailedActivity):
    recommendation_id: uuid.UUID
    rank: int
    completed_at: datetime | None


class SavedResult(Recommendations):
    recommendations: list[RankedActivity]


class Batch(Strict):
    request_id: uuid.UUID
    client_request_id: uuid.UUID
    state: Literal["processing", "completed", "failed"]
    created_at: datetime
    top_k: int
    skill_names: dict[str, str]
    result: SavedResult | None
    error_code: str | None


class Feedback(Strict):
    usefulness_rating: int = Field(strict=True, ge=1, le=5)
    child_engagement_rating: int = Field(strict=True, ge=1, le=5)
    comments: str | None = Field(None, max_length=2000)


class Complete(Strict):
    submission_id: uuid.UUID
    completed: bool = Field(strict=True)
    feedback: Feedback | None = None

    @model_validator(mode="after")
    def check_feedback(self):
        if self.completed != (self.feedback is not None):
            raise ValueError("Provide both ratings only when confirming completion.")
        return self


class Receipt(Strict):
    completed: bool
    recommendation_id: uuid.UUID
    completion_id: uuid.UUID | None = None
    activity_id: str
    completed_at: datetime | None = None


async def lock_child(db, user, child_id):
    await get_accessible(db, user, child_id)
    if db.bind.dialect.name == "sqlite":
        # SQLite has database-level write locks instead of SELECT FOR UPDATE.
        await db.execute(update(Child).where(Child.id == child_id).values(updated_at=Child.updated_at))
    else:
        await db.execute(select(Child.id).where(Child.id == child_id).with_for_update())
    child, _ = await get_accessible(db, user, child_id)
    await db.refresh(child)
    return child


def cutoff(settings, now):
    return now - timedelta(days=settings.recommendation_completion_exclusion_days)


def raise_previous(row):
    raise AppError(**row.error)


async def render(db, rows):
    item_ids = [item.id for row in rows for item in row.items]
    completed = {}
    if item_ids:
        completed = dict((await db.execute(
            select(Completion.recommendation_id, Completion.completed_at)
            .where(Completion.recommendation_id.in_(item_ids))
        )).all())
    return [
        Batch(
            request_id=row.id, client_request_id=row.client_request_id, state=row.state,
            created_at=row.created_at, top_k=row.top_k, skill_names=row.inputs["skill_names"],
            error_code=row.error["code"] if row.error else None,
            result=SavedResult(
                **row.result, recommendations=[
                    RankedActivity(**item.activity, recommendation_id=item.id, rank=item.rank,
                                   completed_at=completed.get(item.id))
                    for item in row.items
                ],
            ) if row.result is not None else None,
        )
        for row in rows
    ]


def lookup(child_id):
    return select(RequestRow).where(RequestRow.child_id == child_id).options(selectinload(RequestRow.items))


async def history(db, user, child_id, limit, offset):
    await get_accessible(db, user, child_id)
    rows = (await db.scalars(
        lookup(child_id).order_by(RequestRow.created_at.desc(), RequestRow.id.desc()).offset(offset).limit(limit)
    )).all()
    return await render(db, rows)


async def detail(db, user, child_id, request_id):
    await get_accessible(db, user, child_id)
    row = await db.scalar(
        lookup(child_id).where(RequestRow.id == request_id).execution_options(populate_existing=True)
    )
    if row is None:
        raise NotFound("Recommendation request not found.")
    return (await render(db, [row]))[0]


async def generate(db, user, child_id, paths, body, *, source="post"):
    child = await lock_child(db, user, child_id)
    now = utcnow()
    lease = now + timedelta(minutes=5)
    claim_id = uuid.uuid4()
    previous = await db.scalar(lookup(child_id).where(RequestRow.client_request_id == body.client_request_id))
    if previous:
        if previous.requester_id != user.id or previous.top_k != body.top_k or previous.source != source:
            raise Conflict("This request ID was already used.")
        if previous.state == "failed":
            raise_previous(previous)
        if previous.state == "completed" or previous.lease_until > now:
            return (await render(db, [previous]))[0]
        row = previous
        row.claim_id, row.lease_until = claim_id, lease
    else:
        measured = await profile(db, child_id, paths.skills)
        excluded = (await db.scalars(
            select(Completion.activity_id).where(
                Completion.child_id == child_id, Completion.completed_at > cutoff(paths.settings, now),
            ).distinct().order_by(Completion.activity_id)
        )).all()
        row = RequestRow(
            id=uuid.uuid4(), child_id=child_id, requester_id=user.id, client_request_id=body.client_request_id,
            top_k=body.top_k, state="processing", source=source, created_at=now,
            claim_id=claim_id, lease_until=lease,
            inputs={
                "measurements": measured.model_dump(mode="json"),
                "scores": {s.skill_id: s.score for s in measured.skills if s.score is not None},
                "skill_names": {s.id: s.display_name for s in paths.skills.skills},
                "age": child.age_years,
                "excluded": list(excluded),
                "target": paths.settings.recommender_target_score,
            },
        )
        db.add(row)

    request_id, inputs, top_k = row.id, row.inputs, row.top_k
    await db.commit()
    failure = None
    result = None
    try:
        result = await recommend(
            paths, request_id, child_id, scores=inputs["scores"], target=inputs["target"],
            age=inputs["age"], excluded=inputs["excluded"], top_k=top_k,
        )
    except AppError as error:
        failure = error

    await lock_child(db, user, child_id)
    row = await db.scalar(
        lookup(child_id).where(RequestRow.id == request_id).execution_options(populate_existing=True)
    )
    if row is None:
        raise NotFound("Recommendation request not found.")
    if row.state != "processing" or row.claim_id != claim_id:
        if row.state == "failed":
            raise_previous(row)
        return (await render(db, [row]))[0]
    row.finished_at = utcnow()
    if failure:
        row.state = "failed"
        row.error = {"status_code": failure.status_code, "code": failure.code, "message": failure.message}
        await db.commit()
        raise failure
    row.state = "completed"
    row.result = result.model_dump(mode="json", exclude={"recommendations"})
    db.add_all([
        Item(request_id=row.id, rank=rank, activity_id=activity.activity_id,
             score=activity.score, activity=activity.model_dump(mode="json"))
        for rank, activity in enumerate(result.recommendations, 1)
    ])
    await db.commit()
    return await detail(db, user, child_id, request_id)


def receipt(item, completion=None):
    return Receipt(
        completed=completion is not None, recommendation_id=item.id, activity_id=item.activity_id,
        completion_id=completion.id if completion else None,
        completed_at=completion.completed_at if completion else None,
    )


async def complete(db, user, child_id, recommendation_id, body, settings):
    await lock_child(db, user, child_id)
    item = await db.scalar(
        select(Item).join(RequestRow).where(
            RequestRow.child_id == child_id, RequestRow.state == "completed", Item.id == recommendation_id,
        )
    )
    if item is None:
        raise NotFound("Recommendation not found.")
    prior = await db.scalar(
        select(Completion).where(
            Completion.child_id == child_id, Completion.submission_id == body.submission_id,
        ).options(selectinload(Completion.feedback))
    )
    if prior:
        if (
            not body.completed or prior.recommendation_id != item.id or prior.confirmer_id != user.id
            or body.feedback.model_dump() != Feedback.model_validate(prior.feedback, from_attributes=True).model_dump()
        ):
            raise Conflict("This submission ID was already used.")
        return receipt(item, prior), False
    if not body.completed:
        return receipt(item), False

    now = utcnow()
    if await db.scalar(select(Completion.id).where(Completion.recommendation_id == item.id)):
        raise Conflict("This recommendation was already completed.", code="ALREADY_COMPLETED")
    if await db.scalar(
        select(Completion.id).where(
            Completion.child_id == child_id, Completion.activity_id == item.activity_id,
            Completion.completed_at > cutoff(settings, now),
        ).limit(1)
    ):
        raise Conflict("This activity was completed recently.", code="ACTIVITY_COOLDOWN_ACTIVE")
    entry = Completion(
        id=uuid.uuid4(), recommendation_id=item.id, child_id=child_id, activity_id=item.activity_id,
        confirmer_id=user.id, submission_id=body.submission_id, completed_at=now,
    )
    db.add(entry)
    await db.flush()
    db.add(ActivityFeedback(completion_id=entry.id, submitted_at=now, **body.feedback.model_dump()))
    await db.commit()
    return receipt(item, entry), True
