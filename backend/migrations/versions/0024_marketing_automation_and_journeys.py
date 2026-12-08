"""Add Marketing Automation and Journeys: workflows, nodes, executions, steps, approval gates, segments

Revision ID: 0024_marketing_automation
Revises: 0023_conversations
Create Date: 2026-11-24 22:00:00.000000

Additive only: six new tables for Marketing Automation (Release 5).
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0024_marketing_automation'
down_revision = '0023_conversations'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'automation_workflows',
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('organization_id', sa.String(length=36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(length=150), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=20), server_default='draft', nullable=False),
        sa.Column('trigger_type', sa.String(length=50), nullable=False),
        sa.Column('trigger_config', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('entry_node_id', sa.String(length=36), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('enrolled_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('completed_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('organization_id', 'name', name='uq_workflow_org_name'),
    )
    op.create_index('ix_automation_workflows_organization_id', 'automation_workflows', ['organization_id'])

    op.create_table(
        'automation_workflow_nodes',
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('workflow_id', sa.String(length=36), sa.ForeignKey('automation_workflows.id', ondelete='CASCADE'), nullable=False),
        sa.Column('node_type', sa.String(length=30), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('action_type', sa.String(length=50), nullable=True),
        sa.Column('config', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('next_node_id', sa.String(length=36), nullable=True),
        sa.Column('alternate_node_id', sa.String(length=36), nullable=True),
        sa.Column('position_x', sa.Integer(), server_default='0', nullable=False),
        sa.Column('position_y', sa.Integer(), server_default='0', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_automation_workflow_nodes_workflow_id', 'automation_workflow_nodes', ['workflow_id'])

    op.create_table(
        'automation_workflow_executions',
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('organization_id', sa.String(length=36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('workflow_id', sa.String(length=36), sa.ForeignKey('automation_workflows.id', ondelete='CASCADE'), nullable=False),
        sa.Column('lead_id', sa.String(length=36), sa.ForeignKey('leads.id', ondelete='SET NULL'), nullable=True),
        sa.Column('contact_id', sa.String(length=36), sa.ForeignKey('contacts.id', ondelete='SET NULL'), nullable=True),
        sa.Column('opportunity_id', sa.String(length=36), sa.ForeignKey('crm_opportunities.id', ondelete='SET NULL'), nullable=True),
        sa.Column('current_node_id', sa.String(length=36), nullable=True),
        sa.Column('status', sa.String(length=30), server_default='running', nullable=False),
        sa.Column('context_data', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('next_step_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_automation_workflow_executions_organization_id', 'automation_workflow_executions', ['organization_id'])
    op.create_index('ix_automation_workflow_executions_workflow_id', 'automation_workflow_executions', ['workflow_id'])
    op.create_index('ix_automation_workflow_executions_lead_id', 'automation_workflow_executions', ['lead_id'])

    op.create_table(
        'automation_execution_steps',
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('execution_id', sa.String(length=36), sa.ForeignKey('automation_workflow_executions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('node_id', sa.String(length=36), nullable=False),
        sa.Column('node_type', sa.String(length=30), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('input_data', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('output_data', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('executed_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_automation_execution_steps_execution_id', 'automation_execution_steps', ['execution_id'])

    op.create_table(
        'automation_approval_gates',
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('organization_id', sa.String(length=36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('execution_id', sa.String(length=36), sa.ForeignKey('automation_workflow_executions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('node_id', sa.String(length=36), nullable=False),
        sa.Column('action_type', sa.String(length=50), nullable=False),
        sa.Column('summary', sa.Text(), nullable=False),
        sa.Column('proposed_payload', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('status', sa.String(length=20), server_default='pending', nullable=False),
        sa.Column('requested_by', sa.String(length=36), nullable=True),
        sa.Column('resolved_by', sa.String(length=36), nullable=True),
        sa.Column('decision_note', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_automation_approval_gates_organization_id', 'automation_approval_gates', ['organization_id'])
    op.create_index('ix_automation_approval_gates_execution_id', 'automation_approval_gates', ['execution_id'])

    op.create_table(
        'automation_audience_segments',
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('organization_id', sa.String(length=36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('rules', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('lead_count_cached', sa.Integer(), server_default='0', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('organization_id', 'name', name='uq_audience_segment_org_name'),
    )
    op.create_index('ix_automation_audience_segments_organization_id', 'automation_audience_segments', ['organization_id'])


def downgrade():
    op.drop_index('ix_automation_audience_segments_organization_id', table_name='automation_audience_segments')
    op.drop_table('automation_audience_segments')

    op.drop_index('ix_automation_approval_gates_execution_id', table_name='automation_approval_gates')
    op.drop_index('ix_automation_approval_gates_organization_id', table_name='automation_approval_gates')
    op.drop_table('automation_approval_gates')

    op.drop_index('ix_automation_execution_steps_execution_id', table_name='automation_execution_steps')
    op.drop_table('automation_execution_steps')

    op.drop_index('ix_automation_workflow_executions_lead_id', table_name='automation_workflow_executions')
    op.drop_index('ix_automation_workflow_executions_workflow_id', table_name='automation_workflow_executions')
    op.drop_index('ix_automation_workflow_executions_organization_id', table_name='automation_workflow_executions')
    op.drop_table('automation_workflow_executions')

    op.drop_index('ix_automation_workflow_nodes_workflow_id', table_name='automation_workflow_nodes')
    op.drop_table('automation_workflow_nodes')

    op.drop_index('ix_automation_workflows_organization_id', table_name='automation_workflows')
    op.drop_table('automation_workflows')
