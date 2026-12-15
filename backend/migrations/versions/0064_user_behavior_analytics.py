"""User Behavior Analytics tables

Revision ID: 0064_user_behavior_analytics
Revises: 0063_performance_indexes
Create Date: 2024-12-22 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0064_user_behavior_analytics'
down_revision: Union[str, None] = '0063_performance_indexes'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Product Analytics Events table
    op.create_table(
        'product_analytics_events',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('event_id', sa.String(length=128), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=True),
        sa.Column('organization_id', sa.String(length=36), nullable=True),
        sa.Column('session_id', sa.String(length=128), nullable=False),
        sa.Column('event_name', sa.String(length=100), nullable=False),
        sa.Column('page', sa.String(length=500), nullable=True),
        sa.Column('component', sa.String(length=200), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('session_id', 'event_id', name='uq_analytics_session_event')
    )
    op.create_index(op.f('ix_product_analytics_events_created_at'), 'product_analytics_events', ['created_at'], unique=False)
    op.create_index(op.f('ix_product_analytics_events_event_name'), 'product_analytics_events', ['event_name'], unique=False)
    op.create_index(op.f('ix_product_analytics_events_organization_id'), 'product_analytics_events', ['organization_id'], unique=False)
    op.create_index(op.f('ix_product_analytics_events_session_id'), 'product_analytics_events', ['session_id'], unique=False)
    op.create_index(op.f('ix_product_analytics_events_user_id'), 'product_analytics_events', ['user_id'], unique=False)

    # Product Analytics Sessions table
    op.create_table(
        'product_analytics_sessions',
        sa.Column('id', sa.String(length=128), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=True),
        sa.Column('organization_id', sa.String(length=36), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_active_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('active_duration', sa.Integer(), nullable=True),
        sa.Column('device_type', sa.String(length=50), nullable=True),
        sa.Column('browser', sa.String(length=100), nullable=True),
        sa.Column('operating_system', sa.String(length=100), nullable=True),
        sa.Column('screen_width', sa.Integer(), nullable=True),
        sa.Column('screen_height', sa.Integer(), nullable=True),
        sa.Column('entry_page', sa.String(length=500), nullable=True),
        sa.Column('exit_page', sa.String(length=500), nullable=True),
        sa.Column('is_returning', sa.Boolean(), nullable=True),
        sa.Column('page_views', sa.Integer(), nullable=True),
        sa.Column('interactions', sa.Integer(), nullable=True),
        sa.Column('errors', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_product_analytics_sessions_last_active_at'), 'product_analytics_sessions', ['last_active_at'], unique=False)
    op.create_index(op.f('ix_product_analytics_sessions_organization_id'), 'product_analytics_sessions', ['organization_id'], unique=False)
    op.create_index(op.f('ix_product_analytics_sessions_started_at'), 'product_analytics_sessions', ['started_at'], unique=False)
    op.create_index(op.f('ix_product_analytics_sessions_user_id'), 'product_analytics_sessions', ['user_id'], unique=False)

    # Product Analytics Daily aggregates table
    op.create_table(
        'product_analytics_daily',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('date', sa.DateTime(timezone=True), nullable=False),
        sa.Column('page', sa.String(length=500), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=True),
        sa.Column('total_views', sa.Integer(), nullable=True),
        sa.Column('unique_users', sa.Integer(), nullable=True),
        sa.Column('total_interactions', sa.Integer(), nullable=True),
        sa.Column('average_engagement', sa.Integer(), nullable=True),
        sa.Column('error_count', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('date', 'page', 'organization_id', name='uq_analytics_daily_page_org')
    )
    op.create_index(op.f('ix_product_analytics_daily_date'), 'product_analytics_daily', ['date'], unique=False)
    op.create_index(op.f('ix_product_analytics_daily_organization_id'), 'product_analytics_daily', ['organization_id'], unique=False)
    op.create_index(op.f('ix_product_analytics_daily_page'), 'product_analytics_daily', ['page'], unique=False)

    # Product Analytics Preferences table
    op.create_table(
        'product_analytics_preferences',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('analytics_enabled', sa.Boolean(), nullable=True),
        sa.Column('replay_enabled', sa.Boolean(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', name='uq_analytics_preferences_user')
    )
    op.create_index(op.f('ix_product_analytics_preferences_user_id'), 'product_analytics_preferences', ['user_id'], unique=False)

    # Product Analytics Heatmap table
    op.create_table(
        'product_analytics_heatmaps',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('page', sa.String(length=500), nullable=False),
        sa.Column('element_selector', sa.String(length=500), nullable=True),
        sa.Column('x_position', sa.Integer(), nullable=False),
        sa.Column('y_position', sa.Integer(), nullable=False),
        sa.Column('scroll_depth', sa.Integer(), nullable=True),
        sa.Column('event_type', sa.String(length=50), nullable=False),
        sa.Column('session_id', sa.String(length=128), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_product_analytics_heatmaps_created_at'), 'product_analytics_heatmaps', ['created_at'], unique=False)
    op.create_index(op.f('ix_product_analytics_heatmaps_organization_id'), 'product_analytics_heatmaps', ['organization_id'], unique=False)
    op.create_index(op.f('ix_product_analytics_heatmaps_page'), 'product_analytics_heatmaps', ['page'], unique=False)
    op.create_index(op.f('ix_product_analytics_heatmaps_session_id'), 'product_analytics_heatmaps', ['session_id'], unique=False)

    # Product Analytics Form Abandonment table
    op.create_table(
        'product_analytics_form_abandonment',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('form_id', sa.String(length=200), nullable=False),
        sa.Column('form_name', sa.String(length=200), nullable=True),
        sa.Column('page', sa.String(length=500), nullable=False),
        sa.Column('session_id', sa.String(length=128), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=True),
        sa.Column('organization_id', sa.String(length=36), nullable=True),
        sa.Column('fields_completed', sa.Integer(), nullable=True),
        sa.Column('total_fields', sa.Integer(), nullable=True),
        sa.Column('time_spent', sa.Integer(), nullable=True),
        sa.Column('abandonment_point', sa.String(length=200), nullable=True),
        sa.Column('completed', sa.Boolean(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_product_analytics_form_abandonment_created_at'), 'product_analytics_form_abandonment', ['created_at'], unique=False)
    op.create_index(op.f('ix_product_analytics_form_abandonment_form_id'), 'product_analytics_form_abandonment', ['form_id'], unique=False)
    op.create_index(op.f('ix_product_analytics_form_abandonment_organization_id'), 'product_analytics_form_abandonment', ['organization_id'], unique=False)
    op.create_index(op.f('ix_product_analytics_form_abandonment_session_id'), 'product_analytics_form_abandonment', ['session_id'], unique=False)

    # Product Analytics Session Replay table
    op.create_table(
        'product_analytics_session_replays',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('session_id', sa.String(length=128), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=True),
        sa.Column('organization_id', sa.String(length=36), nullable=True),
        sa.Column('replay_data', sa.JSON(), nullable=False),
        sa.Column('duration_seconds', sa.Integer(), nullable=False),
        sa.Column('page_count', sa.Integer(), nullable=True),
        sa.Column('interaction_count', sa.Integer(), nullable=True),
        sa.Column('masked_sensitive_data', sa.Boolean(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_product_analytics_session_replays_created_at'), 'product_analytics_session_replays', ['created_at'], unique=False)
    op.create_index(op.f('ix_product_analytics_session_replays_expires_at'), 'product_analytics_session_replays', ['expires_at'], unique=False)
    op.create_index(op.f('ix_product_analytics_session_replays_organization_id'), 'product_analytics_session_replays', ['organization_id'], unique=False)
    op.create_index(op.f('ix_product_analytics_session_replays_session_id'), 'product_analytics_session_replays', ['session_id'], unique=False)
    op.create_index(op.f('ix_product_analytics_session_replays_user_id'), 'product_analytics_session_replays', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_product_analytics_session_replays_user_id'), table_name='product_analytics_session_replays')
    op.drop_index(op.f('ix_product_analytics_session_replays_session_id'), table_name='product_analytics_session_replays')
    op.drop_index(op.f('ix_product_analytics_session_replays_organization_id'), table_name='product_analytics_session_replays')
    op.drop_index(op.f('ix_product_analytics_session_replays_expires_at'), table_name='product_analytics_session_replays')
    op.drop_index(op.f('ix_product_analytics_session_replays_created_at'), table_name='product_analytics_session_replays')
    op.drop_table('product_analytics_session_replays')

    op.drop_index(op.f('ix_product_analytics_form_abandonment_session_id'), table_name='product_analytics_form_abandonment')
    op.drop_index(op.f('ix_product_analytics_form_abandonment_organization_id'), table_name='product_analytics_form_abandonment')
    op.drop_index(op.f('ix_product_analytics_form_abandonment_form_id'), table_name='product_analytics_form_abandonment')
    op.drop_index(op.f('ix_product_analytics_form_abandonment_created_at'), table_name='product_analytics_form_abandonment')
    op.drop_table('product_analytics_form_abandonment')

    op.drop_index(op.f('ix_product_analytics_heatmaps_session_id'), table_name='product_analytics_heatmaps')
    op.drop_index(op.f('ix_product_analytics_heatmaps_page'), table_name='product_analytics_heatmaps')
    op.drop_index(op.f('ix_product_analytics_heatmaps_organization_id'), table_name='product_analytics_heatmaps')
    op.drop_index(op.f('ix_product_analytics_heatmaps_created_at'), table_name='product_analytics_heatmaps')
    op.drop_table('product_analytics_heatmaps')

    op.drop_index(op.f('ix_product_analytics_preferences_user_id'), table_name='product_analytics_preferences')
    op.drop_table('product_analytics_preferences')

    op.drop_index(op.f('ix_product_analytics_daily_page'), table_name='product_analytics_daily')
    op.drop_index(op.f('ix_product_analytics_daily_organization_id'), table_name='product_analytics_daily')
    op.drop_index(op.f('ix_product_analytics_daily_date'), table_name='product_analytics_daily')
    op.drop_table('product_analytics_daily')

    op.drop_index(op.f('ix_product_analytics_sessions_user_id'), table_name='product_analytics_sessions')
    op.drop_index(op.f('ix_product_analytics_sessions_started_at'), table_name='product_analytics_sessions')
    op.drop_index(op.f('ix_product_analytics_sessions_organization_id'), table_name='product_analytics_sessions')
    op.drop_index(op.f('ix_product_analytics_sessions_last_active_at'), table_name='product_analytics_sessions')
    op.drop_table('product_analytics_sessions')

    op.drop_index(op.f('ix_product_analytics_events_user_id'), table_name='product_analytics_events')
    op.drop_index(op.f('ix_product_analytics_events_session_id'), table_name='product_analytics_events')
    op.drop_index(op.f('ix_product_analytics_events_organization_id'), table_name='product_analytics_events')
    op.drop_index(op.f('ix_product_analytics_events_event_name'), table_name='product_analytics_events')
    op.drop_index(op.f('ix_product_analytics_events_created_at'), table_name='product_analytics_events')
    op.drop_table('product_analytics_events')
