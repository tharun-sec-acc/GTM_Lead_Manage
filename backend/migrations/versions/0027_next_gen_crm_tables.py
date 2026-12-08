"""add cdp events deliverability agents compliance tables

Revision ID: 0027_next_gen_crm_tables
Revises: 0026_align_indexes_with_models
Create Date: 2026-11-25 21:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0027_next_gen_crm_tables'
down_revision: Union[str, Sequence[str], None] = '0026_align_indexes_with_models'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. customer_events
    op.create_table(
        'customer_events',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('event_name', sa.String(length=100), nullable=False),
        sa.Column('event_time', sa.DateTime(timezone=True), nullable=False),
        sa.Column('actor_type', sa.String(length=30), server_default='contact', nullable=False),
        sa.Column('actor_id', sa.String(length=320), nullable=True),
        sa.Column('lead_id', sa.String(length=36), nullable=True),
        sa.Column('contact_id', sa.String(length=36), nullable=True),
        sa.Column('campaign_id', sa.String(length=36), nullable=True),
        sa.Column('workflow_id', sa.String(length=36), nullable=True),
        sa.Column('source', sa.String(length=60), server_default='api', nullable=False),
        sa.Column('properties', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('correlation_id', sa.String(length=120), nullable=True),
        sa.Column('idempotency_key', sa.String(length=120), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['campaign_id'], ['campaigns.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['contact_id'], ['contacts.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['lead_id'], ['leads.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workflow_id'], ['automation_workflows.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_cust_event_org_idempotency', 'customer_events', ['organization_id', 'idempotency_key'], unique=False)
    op.create_index('ix_cust_event_org_name', 'customer_events', ['organization_id', 'event_name'], unique=False)
    op.create_index('ix_cust_event_org_time', 'customer_events', ['organization_id', 'event_time'], unique=False)
    op.create_index(op.f('ix_customer_events_actor_id'), 'customer_events', ['actor_id'], unique=False)
    op.create_index(op.f('ix_customer_events_campaign_id'), 'customer_events', ['campaign_id'], unique=False)
    op.create_index(op.f('ix_customer_events_contact_id'), 'customer_events', ['contact_id'], unique=False)
    op.create_index(op.f('ix_customer_events_correlation_id'), 'customer_events', ['correlation_id'], unique=False)
    op.create_index(op.f('ix_customer_events_event_name'), 'customer_events', ['event_name'], unique=False)
    op.create_index(op.f('ix_customer_events_event_time'), 'customer_events', ['event_time'], unique=False)
    op.create_index(op.f('ix_customer_events_lead_id'), 'customer_events', ['lead_id'], unique=False)
    op.create_index(op.f('ix_customer_events_organization_id'), 'customer_events', ['organization_id'], unique=False)
    op.create_index(op.f('ix_customer_events_workflow_id'), 'customer_events', ['workflow_id'], unique=False)

    # 2. email_sending_domains
    op.create_table(
        'email_sending_domains',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('domain', sa.String(length=253), nullable=False),
        sa.Column('status', sa.String(length=30), server_default='pending', nullable=False),
        sa.Column('spf_host', sa.String(length=100), nullable=False),
        sa.Column('spf_value', sa.String(length=255), nullable=False),
        sa.Column('spf_verified', sa.Boolean(), nullable=False),
        sa.Column('dkim_host', sa.String(length=100), nullable=False),
        sa.Column('dkim_value', sa.String(length=255), nullable=False),
        sa.Column('dkim_verified', sa.Boolean(), nullable=False),
        sa.Column('dmarc_host', sa.String(length=100), nullable=False),
        sa.Column('dmarc_value', sa.String(length=255), nullable=False),
        sa.Column('dmarc_verified', sa.Boolean(), nullable=False),
        sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('organization_id', 'domain', name='uq_org_sending_domain'),
    )
    op.create_index(op.f('ix_email_sending_domains_organization_id'), 'email_sending_domains', ['organization_id'], unique=False)

    # 3. ai_agent_run_logs
    op.create_table(
        'ai_agent_run_logs',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('agent_type', sa.String(length=50), nullable=False),
        sa.Column('target_entity_type', sa.String(length=30), server_default='lead', nullable=False),
        sa.Column('target_entity_id', sa.String(length=36), nullable=True),
        sa.Column('status', sa.String(length=20), server_default='completed', nullable=False),
        sa.Column('input_context', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('output_summary', sa.Text(), nullable=False),
        sa.Column('recommendations', sa.JSON(), server_default='[]', nullable=False),
        sa.Column('confidence_score', sa.Float(), server_default='0.9', nullable=False),
        sa.Column('tokens_used', sa.Integer(), server_default='450', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_ai_agent_run_logs_agent_type'), 'ai_agent_run_logs', ['agent_type'], unique=False)
    op.create_index(op.f('ix_ai_agent_run_logs_organization_id'), 'ai_agent_run_logs', ['organization_id'], unique=False)
    op.create_index(op.f('ix_ai_agent_run_logs_target_entity_id'), 'ai_agent_run_logs', ['target_entity_id'], unique=False)

    # 4. dsar_requests
    op.create_table(
        'dsar_requests',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('request_type', sa.String(length=32), nullable=False),
        sa.Column('subject_email', sa.String(length=255), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('requester_ip', sa.String(length=64), nullable=True),
        sa.Column('export_data', sa.JSON(), nullable=True),
        sa.Column('audit_notes', sa.String(length=512), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_dsar_org_subject', 'dsar_requests', ['organization_id', 'subject_email'], unique=False)

    # 5. communication_preferences
    op.create_table(
        'communication_preferences',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('token', sa.String(length=64), nullable=False),
        sa.Column('marketing_emails', sa.Boolean(), nullable=False),
        sa.Column('product_updates', sa.Boolean(), nullable=False),
        sa.Column('sales_outreach', sa.Boolean(), nullable=False),
        sa.Column('sms_alerts', sa.Boolean(), nullable=False),
        sa.Column('unsubscribed_all', sa.Boolean(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('token'),
    )
    op.create_index('ix_comm_pref_org_email', 'communication_preferences', ['organization_id', 'email'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_comm_pref_org_email', table_name='communication_preferences')
    op.drop_table('communication_preferences')
    op.drop_index('ix_dsar_org_subject', table_name='dsar_requests')
    op.drop_table('dsar_requests')
    op.drop_index(op.f('ix_ai_agent_run_logs_target_entity_id'), table_name='ai_agent_run_logs')
    op.drop_index(op.f('ix_ai_agent_run_logs_organization_id'), table_name='ai_agent_run_logs')
    op.drop_index(op.f('ix_ai_agent_run_logs_agent_type'), table_name='ai_agent_run_logs')
    op.drop_table('ai_agent_run_logs')
    op.drop_index(op.f('ix_email_sending_domains_organization_id'), table_name='email_sending_domains')
    op.drop_table('email_sending_domains')
    op.drop_index(op.f('ix_customer_events_workflow_id'), table_name='customer_events')
    op.drop_index(op.f('ix_customer_events_organization_id'), table_name='customer_events')
    op.drop_index(op.f('ix_customer_events_lead_id'), table_name='customer_events')
    op.drop_index(op.f('ix_customer_events_event_time'), table_name='customer_events')
    op.drop_index(op.f('ix_customer_events_event_name'), table_name='customer_events')
    op.drop_index(op.f('ix_customer_events_correlation_id'), table_name='customer_events')
    op.drop_index(op.f('ix_customer_events_contact_id'), table_name='customer_events')
    op.drop_index(op.f('ix_customer_events_campaign_id'), table_name='customer_events')
    op.drop_index(op.f('ix_customer_events_actor_id'), table_name='customer_events')
    op.drop_index('ix_cust_event_org_time', table_name='customer_events')
    op.drop_index('ix_cust_event_org_name', table_name='customer_events')
    op.drop_index('ix_cust_event_org_idempotency', table_name='customer_events')
    op.drop_table('customer_events')
