import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, Float, ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base, JSONType, UTCDateTime, uuid_pk
from .challenges import PATH_CHECK


class Result(Base):
    """Level 1 platform reporting (Addendum 01, section 5): a summary, never per-interaction detail.
    `summary` is Path-specific; its shape comes from each Path's specification."""

    __tablename__ = "results"
    __table_args__ = (
        CheckConstraint(PATH_CHECK, name="path"),
        Index("ix_results_child_recorded", "child_id", "recorded_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    child_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("children.id", ondelete="CASCADE"), nullable=False)
    session_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("activity_sessions.id", ondelete="SET NULL"))
    execution_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("executions.id", ondelete="SET NULL"), unique=True)
    challenge_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("challenges.id", ondelete="RESTRICT"))
    path: Mapped[str] = mapped_column(String(16), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="activity_summary")
    summary: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)


class ProgressRecord(Base):
    """Cross-Path progress history: one row per reported milestone for a learning objective.
    The latest row per (child, path, objective) is the current level."""

    __tablename__ = "progress_records"
    __table_args__ = (
        CheckConstraint(PATH_CHECK, name="path"),
        Index("uq_progress_execution_objective","execution_id","objective",unique=True),
        Index("ix_progress_child_path_objective", "child_id", "path", "objective"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    child_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("children.id", ondelete="CASCADE"), nullable=False)
    path: Mapped[str] = mapped_column(String(16), nullable=False)
    objective: Mapped[str] = mapped_column(String(100), nullable=False)
    level: Mapped[str | None] = mapped_column(String(50))
    score: Mapped[float | None] = mapped_column(Float)
    details: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    result_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("results.id", ondelete="SET NULL"))
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    execution_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("executions.id", ondelete="CASCADE"))
