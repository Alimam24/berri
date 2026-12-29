import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base, JSONType, created_at_col, updated_at_col, uuid_pk

RELATIONSHIPS = ("owner", "guardian")


class Child(Base):
    """A child profile with a nickname or first name and an optional age in completed years."""

    __tablename__ = "children"
    __table_args__ = (CheckConstraint("age_years BETWEEN 1 AND 17", name="age_years"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    display_name: Mapped[str] = mapped_column(String(30), nullable=False)
    profile: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    age_years: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class ChildGuardian(Base):
    """Parent-child relationship and its permission level.
    owner: full control (edit, delete). guardian: view and run activities (reserved for sharing)."""

    __tablename__ = "child_guardians"
    __table_args__ = (CheckConstraint("relationship IN ('owner', 'guardian')", name="relationship"),)

    child_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("children.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    relationship: Mapped[str] = mapped_column(String(16), nullable=False, default="owner")
    created_at: Mapped[datetime] = created_at_col()
