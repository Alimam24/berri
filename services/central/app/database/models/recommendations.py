import uuid
from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base, JSONType, UTCDateTime, uuid_pk

NullableSnapshot = JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")


class RecommendationRequest(Base):
    __tablename__ = "recommendation_requests"
    __table_args__ = (
        UniqueConstraint("child_id", "client_request_id"),
        CheckConstraint("top_k BETWEEN 1 AND 20", name="top_k"),
        CheckConstraint("source IN ('post', 'legacy_get')", name="source"),
        CheckConstraint(
            "(state = 'processing' AND finished_at IS NULL AND result IS NULL AND error IS NULL) OR "
            "(state = 'completed' AND finished_at IS NOT NULL AND result IS NOT NULL AND error IS NULL) OR "
            "(state = 'failed' AND finished_at IS NOT NULL AND result IS NULL AND error IS NOT NULL)",
            name="state",
        ),
        Index("ix_recommendation_requests_child_history", "child_id", "created_at", "id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    child_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("children.id", ondelete="CASCADE"))
    requester_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    client_request_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    top_k: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(12))
    source: Mapped[str] = mapped_column(String(12))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    claim_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    lease_until: Mapped[datetime] = mapped_column(UTCDateTime)
    inputs: Mapped[dict] = mapped_column(JSONType)
    result: Mapped[dict | None] = mapped_column(NullableSnapshot)
    error: Mapped[dict | None] = mapped_column(NullableSnapshot)
    items: Mapped[list["RecommendationItem"]] = relationship(
        order_by="RecommendationItem.rank", lazy="raise", viewonly=True,
    )


class RecommendationItem(Base):
    __tablename__ = "recommendation_items"
    __table_args__ = (
        UniqueConstraint("request_id", "rank"),
        UniqueConstraint("request_id", "activity_id", name="uq_recommendation_items_request_activity"),
        CheckConstraint("rank > 0", name="rank"),
        CheckConstraint("score > 0 AND score <= 1", name="score"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    request_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("recommendation_requests.id", ondelete="CASCADE"))
    rank: Mapped[int] = mapped_column(Integer)
    activity_id: Mapped[str] = mapped_column(String(64))
    score: Mapped[float] = mapped_column(Float(53))
    activity: Mapped[dict] = mapped_column(JSONType)


class ActivityCompletion(Base):
    __tablename__ = "activity_completions"
    __table_args__ = (
        UniqueConstraint("child_id", "submission_id"),
        UniqueConstraint("recommendation_id"),
        Index("ix_activity_completions_child_recent", "child_id", "completed_at"),
        Index("ix_activity_completions_child_activity_time", "child_id", "activity_id", "completed_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    child_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("children.id", ondelete="CASCADE"))
    recommendation_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("recommendation_items.id", ondelete="CASCADE"))
    activity_id: Mapped[str] = mapped_column(String(64))
    confirmer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    submission_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    completed_at: Mapped[datetime] = mapped_column(UTCDateTime)
    feedback: Mapped["ActivityFeedback"] = relationship(lazy="raise", viewonly=True)


class ActivityFeedback(Base):
    __tablename__ = "activity_feedback"
    __table_args__ = (
        UniqueConstraint("completion_id"),
        CheckConstraint("usefulness_rating BETWEEN 1 AND 5", name="usefulness_rating"),
        CheckConstraint("child_engagement_rating BETWEEN 1 AND 5", name="child_engagement_rating"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    completion_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("activity_completions.id", ondelete="CASCADE"))
    usefulness_rating: Mapped[int] = mapped_column(Integer)
    child_engagement_rating: Mapped[int] = mapped_column(Integer)
    comments: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime] = mapped_column(UTCDateTime)
