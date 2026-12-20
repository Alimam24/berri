import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base, JSONType, created_at_col, updated_at_col, uuid_pk

RELATIONSHIPS = ("owner", "guardian")


class Child(Base):
    """A child profile. Minimal personal data: a display name (first name or nickname) only.
    `profile` holds the profile fields the Paths need, once their specifications define them."""

    __tablename__ = "children"

    id: Mapped[uuid.UUID] = uuid_pk()
    display_name: Mapped[str] = mapped_column(String(30), nullable=False)
    profile: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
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
