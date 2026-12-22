"""Progress lineage, lifecycle outbox, reconciliation and erasure."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002"
down_revision = "0001"
utc = sa.DateTime(timezone=True)


def upgrade():
    op.add_column("executions", sa.Column("action", sa.String(32)))
    op.add_column("executions", sa.Column("next_poll", utc))
    op.add_column("executions", sa.Column("polls", sa.Integer, nullable=False, server_default="0"))
    with op.batch_alter_table("progress_records") as batch:
        batch.add_column(sa.Column("execution_id", sa.Uuid))
        batch.create_foreign_key(
            "fk_progress_records_execution_id_executions",
            "executions",
            ["execution_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_index("uq_progress_execution_objective", ["execution_id", "objective"], unique=True)
    op.execute("""UPDATE progress_records AS p SET execution_id =
       (SELECT execution_id FROM results r WHERE r.id=p.result_id AND r.child_id=p.child_id AND r.path=p.path)
       WHERE result_id IS NOT NULL AND 1=(SELECT count(*) FROM progress_records q
         WHERE q.result_id=p.result_id AND q.objective=p.objective)""")
    op.create_table(
        "deletions",
        sa.Column("child_id", sa.Uuid, primary_key=True),
        sa.Column("owner_id", sa.Uuid, nullable=False),
        sa.Column("pending", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False),
        sa.Column("completed_at", utc),
        sa.Column("next_attempt", utc, nullable=False),
    )
    op.create_table(
        "session_events",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "session_id", sa.Uuid, sa.ForeignKey("activity_sessions.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("event", sa.String(32), nullable=False),
        sa.Column("occurred_at", utc, nullable=False),
        sa.Column("next_attempt", utc, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
    )


def downgrade():
    op.drop_column("executions", "action")
    op.drop_table("session_events")
    op.drop_table("deletions")
    with op.batch_alter_table("progress_records") as batch:
        batch.drop_index("uq_progress_execution_objective")
        batch.drop_constraint("fk_progress_records_execution_id_executions", type_="foreignkey")
        batch.drop_column("execution_id")
    op.drop_column("executions", "polls")
    op.drop_column("executions", "next_poll")
