"""Child age, recommendation snapshots and parent completion feedback."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"

utc = sa.DateTime(timezone=True)
snapshot = sa.JSON().with_variant(JSONB(), "postgresql")
nullable_snapshot = sa.JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")


def upgrade():
    with op.batch_alter_table("children") as batch:
        batch.add_column(sa.Column("age_years", sa.Integer()))
        batch.create_check_constraint("age_years", "age_years BETWEEN 1 AND 17")
    op.create_table(
        "recommendation_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("child_id", sa.Uuid(), sa.ForeignKey("children.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requester_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("client_request_id", sa.Uuid(), nullable=False),
        sa.Column("top_k", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column("source", sa.String(12), nullable=False),
        sa.Column("created_at", utc, nullable=False),
        sa.Column("finished_at", utc),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("lease_until", utc, nullable=False),
        sa.Column("inputs", snapshot, nullable=False),
        sa.Column("result", nullable_snapshot),
        sa.Column("error", nullable_snapshot),
        sa.UniqueConstraint("child_id", "client_request_id"),
        sa.CheckConstraint("top_k BETWEEN 1 AND 20", name="top_k"),
        sa.CheckConstraint("source IN ('post', 'legacy_get')", name="source"),
        sa.CheckConstraint(
            "(state = 'processing' AND finished_at IS NULL AND result IS NULL AND error IS NULL) OR "
            "(state = 'completed' AND finished_at IS NOT NULL AND result IS NOT NULL AND error IS NULL) OR "
            "(state = 'failed' AND finished_at IS NOT NULL AND result IS NULL AND error IS NOT NULL)",
            name="state",
        ),
    )
    op.create_index("ix_recommendation_requests_child_history", "recommendation_requests",
                    ["child_id", "created_at", "id"])
    op.create_table(
        "recommendation_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("request_id", sa.Uuid(), sa.ForeignKey("recommendation_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("activity_id", sa.String(64), nullable=False),
        sa.Column("score", sa.Float(53), nullable=False),
        sa.Column("activity", snapshot, nullable=False),
        sa.UniqueConstraint("request_id", "rank"),
        sa.UniqueConstraint("request_id", "activity_id", name="uq_recommendation_items_request_activity"),
        sa.CheckConstraint("rank > 0", name="rank"),
        sa.CheckConstraint("score > 0 AND score <= 1", name="score"),
    )
    op.create_table(
        "activity_completions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("child_id", sa.Uuid(), sa.ForeignKey("children.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recommendation_id", sa.Uuid(),
                  sa.ForeignKey("recommendation_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("activity_id", sa.String(64), nullable=False),
        sa.Column("confirmer_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column("completed_at", utc, nullable=False),
        sa.UniqueConstraint("child_id", "submission_id"),
        sa.UniqueConstraint("recommendation_id"),
    )
    op.create_index("ix_activity_completions_child_recent", "activity_completions", ["child_id", "completed_at"])
    op.create_index("ix_activity_completions_child_activity_time", "activity_completions",
                    ["child_id", "activity_id", "completed_at"])
    op.create_table(
        "activity_feedback",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("completion_id", sa.Uuid(), sa.ForeignKey("activity_completions.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("usefulness_rating", sa.Integer(), nullable=False),
        sa.Column("child_engagement_rating", sa.Integer(), nullable=False),
        sa.Column("comments", sa.Text()),
        sa.Column("submitted_at", utc, nullable=False),
        sa.UniqueConstraint("completion_id"),
        sa.CheckConstraint("usefulness_rating BETWEEN 1 AND 5", name="usefulness_rating"),
        sa.CheckConstraint("child_engagement_rating BETWEEN 1 AND 5", name="child_engagement_rating"),
    )


def downgrade():
    op.drop_table("activity_feedback")
    op.drop_table("activity_completions")
    op.drop_table("recommendation_items")
    op.drop_table("recommendation_requests")
    with op.batch_alter_table("children") as batch:
        batch.drop_constraint(op.f("ck_children_age_years"), type_="check")
        batch.drop_column("age_years")
