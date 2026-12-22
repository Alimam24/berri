import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base, JSONType, UTCDateTime, created_at_col, updated_at_col, uuid_pk
from .challenges import PATH_CHECK

EXECUTION_STATUSES = ("accepted", "processing", "completed", "failed")
TERMINAL = ("completed", "failed")


class Execution(Base):
    """One Path execution, tracked by the Central Backend.

    request_id is the idempotency key: a retry of the same logical request reuses it.
    The child's input is NOT stored here (the Path owns interaction detail); only a digest,
    to detect a request_id being reused for a different payload.
    """

    __tablename__ = "executions"
    __table_args__ = (
        CheckConstraint(PATH_CHECK, name="path"),
        CheckConstraint("status IN ('accepted', 'processing', 'completed', 'failed')", name="status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    request_id: Mapped[uuid.UUID] = mapped_column(Uuid, unique=True, nullable=False)
    correlation_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    session_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("activity_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    child_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("children.id", ondelete="CASCADE"), nullable=False, index=True)
    path: Mapped[str] = mapped_column(String(16), nullable=False)
    challenge_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("challenges.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="accepted")
    input_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    path_execution_id: Mapped[str | None] = mapped_column(String(128))
    dispatch_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[dict | None] = mapped_column(JSONType)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    next_poll: Mapped[datetime | None] = mapped_column(UTCDateTime)
    polls: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    action: Mapped[str | None] = mapped_column(String(32))
