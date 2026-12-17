"""Enhanced Analytics tables (funnels, cohorts, experiments, reports)

Revision ID: 0066_enhanced_analytics
Revises: 0065_custom_fields_objects
Create Date: 2024-12-22 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0066_enhanced_analytics'
down_revision: Union[str, None] = '0065_custom_fields_objects'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Analytics Funnels table
    op.create_table(
        'analytics_funnels',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('funnel_key', sa.String(length=100), nullable=False),
        sa.Column('funnel_name', sa.String(length=255), nullable=False),
        sa.Column('funnel_description', sa.Text(), nullable=True),
        sa.Column('funnel_type', sa.String(length=50), nullable=False),
        sa.Column('steps', sa.JSON(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=True),
        sa.Column('is_system', sa.Boolean(), nullable=True),
        sa.Column('created_by', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_analytics_funnels_organization_id'), 'analytics_funnels', ['organization_id'], unique=False)

    # Analytics Funnel Steps table
    op.create_table(
        'analytics_funnel_steps',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('funnel_id', sa.String(length=36), nullable=False),
        sa.Column('step_order', sa.Integer(), nullable=False),
        sa.Column('step_name', sa.String(length=255), nullable=False),
        sa.Column('step_key', sa.String(length=100), nullable=False),
        sa.Column('conditions', sa.JSON(), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['funnel_id'], ['analytics_funnels.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_analytics_funnel_steps_funnel_id'), 'analytics_funnel_steps', ['funnel_id'], unique=False)

    # Analytics Funnel Results table
    op.create_table(
        'analytics_funnel_results',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('funnel_id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('period_start', sa.DateTime(timezone=True), nullable=False),
        sa.Column('period_end', sa.DateTime(timezone=True), nullable=False),
        sa.Column('step_metrics', sa.JSON(), nullable=False),
        sa.Column('total_users_entered', sa.Integer(), nullable=False),
        sa.Column('total_users_completed', sa.Integer(), nullable=False),
        sa.Column('overall_conversion_rate', sa.Float(), nullable=False),
        sa.Column('calculated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['funnel_id'], ['analytics_funnels.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_analytics_funnel_results_funnel_id'), 'analytics_funnel_results', ['funnel_id'], unique=False)
    op.create_index(op.f('ix_analytics_funnel_results_organization_id'), 'analytics_funnel_results', ['organization_id'], unique=False)

    # Analytics Cohorts table
    op.create_table(
        'analytics_cohorts',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('cohort_key', sa.String(length=100), nullable=False),
        sa.Column('cohort_name', sa.String(length=255), nullable=False),
        sa.Column('cohort_description', sa.Text(), nullable=True),
        sa.Column('cohort_criteria', sa.JSON(), nullable=False),
        sa.Column('cohort_type', sa.String(length=50), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=True),
        sa.Column('is_system', sa.Boolean(), nullable=True),
        sa.Column('created_by', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_analytics_cohorts_organization_id'), 'analytics_cohorts', ['organization_id'], unique=False)

    # Analytics Cohort Retention table
    op.create_table(
        'analytics_cohort_retention',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('cohort_id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('period_start', sa.DateTime(timezone=True), nullable=False),
        sa.Column('period_end', sa.DateTime(timezone=True), nullable=False),
        sa.Column('retention_metrics', sa.JSON(), nullable=False),
        sa.Column('initial_cohort_size', sa.Integer(), nullable=False),
        sa.Column('avg_retention_rate', sa.Float(), nullable=False),
        sa.Column('calculated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['cohort_id'], ['analytics_cohorts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_analytics_cohort_retention_cohort_id'), 'analytics_cohort_retention', ['cohort_id'], unique=False)
    op.create_index(op.f('ix_analytics_cohort_retention_organization_id'), 'analytics_cohort_retention', ['organization_id'], unique=False)

    # Analytics Experiments table
    op.create_table(
        'analytics_experiments',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('experiment_key', sa.String(length=100), nullable=False),
        sa.Column('experiment_name', sa.String(length=255), nullable=False),
        sa.Column('experiment_description', sa.Text(), nullable=True),
        sa.Column('experiment_type', sa.String(length=50), nullable=False),
        sa.Column('variants', sa.JSON(), nullable=False),
        sa.Column('traffic_allocation', sa.JSON(), nullable=True),
        sa.Column('target_criteria', sa.JSON(), nullable=True),
        sa.Column('status', sa.String(length=50), nullable=False),
        sa.Column('start_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('end_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('success_metrics', sa.JSON(), nullable=True),
        sa.Column('created_by', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_analytics_experiments_organization_id'), 'analytics_experiments', ['organization_id'], unique=False)

    # Analytics Experiment Results table
    op.create_table(
        'analytics_experiment_results',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('experiment_id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('period_start', sa.DateTime(timezone=True), nullable=False),
        sa.Column('period_end', sa.DateTime(timezone=True), nullable=False),
        sa.Column('variant_metrics', sa.JSON(), nullable=False),
        sa.Column('winner_variant_id', sa.String(length=100), nullable=True),
        sa.Column('confidence_level', sa.Float(), nullable=True),
        sa.Column('is_significant', sa.Boolean(), nullable=True),
        sa.Column('calculated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['experiment_id'], ['analytics_experiments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_analytics_experiment_results_experiment_id'), 'analytics_experiment_results', ['experiment_id'], unique=False)
    op.create_index(op.f('ix_analytics_experiment_results_organization_id'), 'analytics_experiment_results', ['organization_id'], unique=False)

    # Analytics Enhanced Reports table (renamed: analytics_custom_reports is owned by migration 0040 business BI)
    op.create_table(
        'analytics_enhanced_reports',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('report_key', sa.String(length=100), nullable=False),
        sa.Column('report_name', sa.String(length=255), nullable=False),
        sa.Column('report_description', sa.Text(), nullable=True),
        sa.Column('report_type', sa.String(length=50), nullable=False),
        sa.Column('configuration', sa.JSON(), nullable=False),
        sa.Column('is_scheduled', sa.Boolean(), nullable=True),
        sa.Column('schedule_cron', sa.String(length=100), nullable=True),
        sa.Column('last_run_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('next_run_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True),
        sa.Column('is_public', sa.Boolean(), nullable=True),
        sa.Column('created_by', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_analytics_enhanced_reports_organization_id'), 'analytics_enhanced_reports', ['organization_id'], unique=False)

    # Analytics Enhanced Report Results table
    op.create_table(
        'analytics_enhanced_report_results',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('report_id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('result_data', sa.JSON(), nullable=False),
        sa.Column('result_metadata', sa.JSON(), nullable=True),
        sa.Column('executed_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('execution_time_ms', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(length=50), nullable=False),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['report_id'], ['analytics_enhanced_reports.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_analytics_enhanced_report_results_report_id'), 'analytics_enhanced_report_results', ['report_id'], unique=False)
    op.create_index(op.f('ix_analytics_enhanced_report_results_organization_id'), 'analytics_enhanced_report_results', ['organization_id'], unique=False)


def downgrade() -> None:
    op.drop_table('analytics_enhanced_report_results')
    op.drop_table('analytics_enhanced_reports')
    op.drop_table('analytics_experiment_results')
    op.drop_table('analytics_experiments')
    op.drop_table('analytics_cohort_retention')
    op.drop_table('analytics_cohorts')
    op.drop_table('analytics_funnel_results')
    op.drop_table('analytics_funnel_steps')
    op.drop_table('analytics_funnels')
