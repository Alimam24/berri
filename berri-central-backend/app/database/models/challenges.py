from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base, JSONType, created_at_col, updated_at_col

PATHS = ("path_1", "path_2", "path_3")
PATH_CHECK = "path IN ('path_1', 'path_2', 'path_3')"


class Challenge(Base):
    """Central challenge catalog. Common fields here; anything Path-specific goes in path_metadata,
    whose shape each Path defines. The id is a stable string shared with the Path service."""

    __tablename__ = "challenges"
    __table_args__ = (CheckConstraint(PATH_CHECK, name="path"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    path: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    path_metadata: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()
