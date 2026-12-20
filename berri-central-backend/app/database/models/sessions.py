import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base, JSONType, uuid_pk, UTCDateTime
from .challenges import PATH_CHECK

SESSION_STATUSES = ("active", "completed", "cancelled", "expired")


class ActivitySession(Base):
    """One independent activity session of one child in one Path (Addendum 01, section 3).
    At most one active session per child and Path (enforced by a partial unique index)."""

    __tablename__ = "activity_sessions"
    __table_args__ = (
        CheckConstraint(PATH_CHECK, name="path"),
        CheckConstraint("status IN ('active', 'completed', 'cancelled', 'expired')", name="status"),
        Index(
            "uq_activity_sessions_one_active",
            "child_id", "path",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
        Index("ix_activity_sessions_child_started", "child_id", "started_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    child_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("children.id", ondelete="CASCADE"), nullable=False)
    path: Mapped[str] = mapped_column(String(16), nullable=False)
    challenge_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("challenges.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    session_metadata: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    last_activity_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Lifecycle notifications to the Path (best effort; failures are recorded, not fatal)
    last_lifecycle_event: Mapped[str | None] = mapped_column(String(32))
    lifecycle_delivered: Mapped[bool | None] = mapped_column()
