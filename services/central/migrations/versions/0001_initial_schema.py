"""Initial Central Backend schema: users, children, challenges, sessions, executions, results, progress.

Revision ID: 0001
Revises: 
Create Date: 2026-12-19 21:16:41.986379
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('challenges',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('path', sa.String(length=16), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('sort_order', sa.Integer(), nullable=False),
    sa.Column('path_metadata', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.CheckConstraint("path IN ('path_1', 'path_2', 'path_3')", name=op.f('ck_challenges_path')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_challenges'))
    )
    with op.batch_alter_table('challenges', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_challenges_path'), ['path'], unique=False)

    op.create_table('children',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('display_name', sa.String(length=30), nullable=False),
    sa.Column('profile', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_children'))
    )
    op.create_table('users',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('role', sa.String(length=16), nullable=False),
    sa.Column('display_name', sa.String(length=80), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.CheckConstraint("role IN ('parent', 'admin')", name=op.f('ck_users_role')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email'))
    )
    op.create_table('activity_sessions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('child_id', sa.Uuid(), nullable=False),
    sa.Column('path', sa.String(length=16), nullable=False),
    sa.Column('challenge_id', sa.String(length=64), nullable=True),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('session_metadata', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_activity_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_lifecycle_event', sa.String(length=32), nullable=True),
    sa.Column('lifecycle_delivered', sa.Boolean(), nullable=True),
    sa.CheckConstraint("path IN ('path_1', 'path_2', 'path_3')", name=op.f('ck_activity_sessions_path')),
    sa.CheckConstraint("status IN ('active', 'completed', 'cancelled', 'expired')", name=op.f('ck_activity_sessions_status')),
    sa.ForeignKeyConstraint(['challenge_id'], ['challenges.id'], name=op.f('fk_activity_sessions_challenge_id_challenges'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['child_id'], ['children.id'], name=op.f('fk_activity_sessions_child_id_children'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_activity_sessions'))
    )
    with op.batch_alter_table('activity_sessions', schema=None) as batch_op:
        batch_op.create_index('ix_activity_sessions_child_started', ['child_id', 'started_at'], unique=False)
        batch_op.create_index('uq_activity_sessions_one_active', ['child_id', 'path'], unique=True, postgresql_where=sa.text("status = 'active'"), sqlite_where=sa.text("status = 'active'"))

    op.create_table('child_guardians',
    sa.Column('child_id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('relationship', sa.String(length=16), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.CheckConstraint("relationship IN ('owner', 'guardian')", name=op.f('ck_child_guardians_relationship')),
    sa.ForeignKeyConstraint(['child_id'], ['children.id'], name=op.f('fk_child_guardians_child_id_children'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_child_guardians_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('child_id', 'user_id', name=op.f('pk_child_guardians'))
    )
    with op.batch_alter_table('child_guardians', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_child_guardians_user_id'), ['user_id'], unique=False)

    op.create_table('refresh_tokens',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('family_id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_refresh_tokens_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_refresh_tokens')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_refresh_tokens_token_hash'))
    )
    with op.batch_alter_table('refresh_tokens', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_refresh_tokens_family_id'), ['family_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_refresh_tokens_user_id'), ['user_id'], unique=False)

    op.create_table('executions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('request_id', sa.Uuid(), nullable=False),
    sa.Column('correlation_id', sa.Uuid(), nullable=False),
    sa.Column('session_id', sa.Uuid(), nullable=False),
    sa.Column('child_id', sa.Uuid(), nullable=False),
    sa.Column('path', sa.String(length=16), nullable=False),
    sa.Column('challenge_id', sa.String(length=64), nullable=True),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('input_digest', sa.String(length=64), nullable=False),
    sa.Column('path_execution_id', sa.String(length=128), nullable=True),
    sa.Column('dispatch_attempts', sa.Integer(), nullable=False),
    sa.Column('error', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("path IN ('path_1', 'path_2', 'path_3')", name=op.f('ck_executions_path')),
    sa.CheckConstraint("status IN ('accepted', 'processing', 'completed', 'failed')", name=op.f('ck_executions_status')),
    sa.ForeignKeyConstraint(['challenge_id'], ['challenges.id'], name=op.f('fk_executions_challenge_id_challenges'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['child_id'], ['children.id'], name=op.f('fk_executions_child_id_children'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['session_id'], ['activity_sessions.id'], name=op.f('fk_executions_session_id_activity_sessions'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_executions')),
    sa.UniqueConstraint('request_id', name=op.f('uq_executions_request_id'))
    )
    with op.batch_alter_table('executions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_executions_child_id'), ['child_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_executions_session_id'), ['session_id'], unique=False)

    op.create_table('results',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('child_id', sa.Uuid(), nullable=False),
    sa.Column('session_id', sa.Uuid(), nullable=True),
    sa.Column('execution_id', sa.Uuid(), nullable=True),
    sa.Column('challenge_id', sa.String(length=64), nullable=True),
    sa.Column('path', sa.String(length=16), nullable=False),
    sa.Column('kind', sa.String(length=32), nullable=False),
    sa.Column('summary', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("path IN ('path_1', 'path_2', 'path_3')", name=op.f('ck_results_path')),
    sa.ForeignKeyConstraint(['challenge_id'], ['challenges.id'], name=op.f('fk_results_challenge_id_challenges'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['child_id'], ['children.id'], name=op.f('fk_results_child_id_children'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['execution_id'], ['executions.id'], name=op.f('fk_results_execution_id_executions'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['session_id'], ['activity_sessions.id'], name=op.f('fk_results_session_id_activity_sessions'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_results')),
    sa.UniqueConstraint('execution_id', name=op.f('uq_results_execution_id'))
    )
    with op.batch_alter_table('results', schema=None) as batch_op:
        batch_op.create_index('ix_results_child_recorded', ['child_id', 'recorded_at'], unique=False)

    op.create_table('progress_records',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('child_id', sa.Uuid(), nullable=False),
    sa.Column('path', sa.String(length=16), nullable=False),
    sa.Column('objective', sa.String(length=100), nullable=False),
    sa.Column('level', sa.String(length=50), nullable=True),
    sa.Column('score', sa.Float(), nullable=True),
    sa.Column('details', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('result_id', sa.Uuid(), nullable=True),
    sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("path IN ('path_1', 'path_2', 'path_3')", name=op.f('ck_progress_records_path')),
    sa.ForeignKeyConstraint(['child_id'], ['children.id'], name=op.f('fk_progress_records_child_id_children'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['result_id'], ['results.id'], name=op.f('fk_progress_records_result_id_results'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_progress_records'))
    )
    with op.batch_alter_table('progress_records', schema=None) as batch_op:
        batch_op.create_index('ix_progress_child_path_objective', ['child_id', 'path', 'objective'], unique=False)



def downgrade() -> None:
    with op.batch_alter_table('progress_records', schema=None) as batch_op:
        batch_op.drop_index('ix_progress_child_path_objective')

    op.drop_table('progress_records')
    with op.batch_alter_table('results', schema=None) as batch_op:
        batch_op.drop_index('ix_results_child_recorded')

    op.drop_table('results')
    with op.batch_alter_table('executions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_executions_session_id'))
        batch_op.drop_index(batch_op.f('ix_executions_child_id'))

    op.drop_table('executions')
    with op.batch_alter_table('refresh_tokens', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_refresh_tokens_user_id'))
        batch_op.drop_index(batch_op.f('ix_refresh_tokens_family_id'))

    op.drop_table('refresh_tokens')
    with op.batch_alter_table('child_guardians', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_child_guardians_user_id'))

    op.drop_table('child_guardians')
    with op.batch_alter_table('activity_sessions', schema=None) as batch_op:
        batch_op.drop_index('uq_activity_sessions_one_active', postgresql_where=sa.text("status = 'active'"), sqlite_where=sa.text("status = 'active'"))
        batch_op.drop_index('ix_activity_sessions_child_started')

    op.drop_table('activity_sessions')
    op.drop_table('users')
    op.drop_table('children')
    with op.batch_alter_table('challenges', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_challenges_path'))

    op.drop_table('challenges')
