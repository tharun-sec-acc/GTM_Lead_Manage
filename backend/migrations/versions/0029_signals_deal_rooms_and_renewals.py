"""add signals, deal rooms, and renewals pipeline

Revision ID: 0029_signals_deal_rooms_and_renewals
Revises: 0028_connectors_and_lead_sources
Create Date: 2026-11-26 19:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0029_signals_deal_rooms_and_renewals'
down_revision: Union[str, Sequence[str], None] = '0028_connectors_and_lead_sources'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. account_signals
    op.create_table(
        'account_signals',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('lead_id', sa.String(length=36), nullable=False),
        sa.Column('signal_type', sa.String(length=50), nullable=False),
        sa.Column('title', sa.String(length=300), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('source_url', sa.String(length=500), nullable=True),
        sa.Column('publisher', sa.String(length=120), nullable=True),
        sa.Column('confidence_score', sa.Float(), nullable=False),
        sa.Column('status', sa.String(length=30), server_default='new', nullable=False),
        sa.Column('action_taken', sa.String(length=120), nullable=True),
        sa.Column('metadata_payload', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('detected_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['lead_id'], ['leads.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_account_signals_organization_id', 'account_signals', ['organization_id'], unique=False)
    op.create_index('ix_account_signals_lead_id', 'account_signals', ['lead_id'], unique=False)
    op.create_index('ix_signal_detected_at', 'account_signals', ['detected_at'], unique=False)
    op.create_index('ix_signal_org_status', 'account_signals', ['organization_id', 'status'], unique=False)
    op.create_index('ix_signal_org_type', 'account_signals', ['organization_id', 'signal_type'], unique=False)

    # 2. deal_rooms
    op.create_table(
        'deal_rooms',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('opportunity_id', sa.String(length=36), nullable=True),
        sa.Column('lead_id', sa.String(length=36), nullable=False),
        sa.Column('slug', sa.String(length=64), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('target_go_live_date', sa.Date(), nullable=True),
        sa.Column('status', sa.String(length=30), server_default='active', nullable=False),
        sa.Column('e_signature_status', sa.String(length=30), server_default='pending', nullable=False),
        sa.Column('signer_name', sa.String(length=120), nullable=True),
        sa.Column('signer_email', sa.String(length=150), nullable=True),
        sa.Column('signed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('contract_value_cents', sa.Integer(), server_default='0', nullable=False),
        sa.Column('currency', sa.String(length=3), server_default='INR', nullable=False),
        sa.Column('welcome_message', sa.Text(), nullable=True),
        sa.Column('proposal_document_url', sa.String(length=500), nullable=True),
        sa.Column('custom_terms', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['lead_id'], ['leads.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['opportunity_id'], ['crm_opportunities.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('slug')
    )
    op.create_index('ix_deal_rooms_organization_id', 'deal_rooms', ['organization_id'], unique=False)
    op.create_index('ix_deal_rooms_opportunity_id', 'deal_rooms', ['opportunity_id'], unique=False)
    op.create_index('ix_deal_rooms_lead_id', 'deal_rooms', ['lead_id'], unique=False)
    op.create_index('ix_deal_room_org_status', 'deal_rooms', ['organization_id', 'status'], unique=False)
    op.create_index('ix_deal_room_slug', 'deal_rooms', ['slug'], unique=True)

    # 3. deal_room_milestones
    op.create_table(
        'deal_room_milestones',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('deal_room_id', sa.String(length=36), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('owner_type', sa.String(length=20), nullable=False),
        sa.Column('owner_name', sa.String(length=100), nullable=True),
        sa.Column('due_date', sa.Date(), nullable=True),
        sa.Column('is_completed', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['deal_room_id'], ['deal_rooms.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_deal_room_milestones_deal_room_id', 'deal_room_milestones', ['deal_room_id'], unique=False)
    op.create_index('ix_map_milestone_room', 'deal_room_milestones', ['deal_room_id', 'sort_order'], unique=False)

    # 4. deal_room_telemetry
    op.create_table(
        'deal_room_telemetry',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('deal_room_id', sa.String(length=36), nullable=False),
        sa.Column('stakeholder_email', sa.String(length=150), nullable=True),
        sa.Column('event_type', sa.String(length=40), nullable=False),
        sa.Column('dwell_seconds', sa.Integer(), nullable=False),
        sa.Column('page_name', sa.String(length=100), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['deal_room_id'], ['deal_rooms.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_deal_room_telemetry_deal_room_id', 'deal_room_telemetry', ['deal_room_id'], unique=False)
    op.create_index('ix_telemetry_room_event', 'deal_room_telemetry', ['deal_room_id', 'event_type'], unique=False)

    # 5. renewal_contracts
    op.create_table(
        'renewal_contracts',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('lead_id', sa.String(length=36), nullable=False),
        sa.Column('contract_name', sa.String(length=200), nullable=False),
        sa.Column('annual_value_cents', sa.Integer(), nullable=False),
        sa.Column('currency', sa.String(length=3), server_default='INR', nullable=False),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('renewal_date', sa.Date(), nullable=False),
        sa.Column('renewal_stage', sa.String(length=30), server_default='90_days', nullable=False),
        sa.Column('health_score', sa.Float(), nullable=False),
        sa.Column('expansion_potential_cents', sa.Integer(), nullable=False),
        sa.Column('expansion_notes', sa.Text(), nullable=True),
        sa.Column('last_qbr_date', sa.Date(), nullable=True),
        sa.Column('metadata_payload', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['lead_id'], ['leads.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_renewal_contracts_organization_id', 'renewal_contracts', ['organization_id'], unique=False)
    op.create_index('ix_renewal_contracts_lead_id', 'renewal_contracts', ['lead_id'], unique=False)
    op.create_index('ix_renewal_date', 'renewal_contracts', ['renewal_date'], unique=False)
    op.create_index('ix_renewal_org_stage', 'renewal_contracts', ['organization_id', 'renewal_stage'], unique=False)

    # 6. webhook_delivery_logs
    op.create_table(
        'webhook_delivery_logs',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('connector_id', sa.String(length=36), nullable=True),
        sa.Column('event_type', sa.String(length=60), nullable=False),
        sa.Column('payload_preview', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('response_status', sa.Integer(), nullable=False),
        sa.Column('latency_ms', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['connector_id'], ['lead_connectors.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_webhook_delivery_logs_organization_id', 'webhook_delivery_logs', ['organization_id'], unique=False)
    op.create_index('ix_webhook_delivery_logs_connector_id', 'webhook_delivery_logs', ['connector_id'], unique=False)
    op.create_index('ix_wh_log_connector', 'webhook_delivery_logs', ['connector_id', 'created_at'], unique=False)


def downgrade() -> None:
    op.drop_table('webhook_delivery_logs')
    op.drop_table('renewal_contracts')
    op.drop_table('deal_room_telemetry')
    op.drop_table('deal_room_milestones')
    op.drop_table('deal_rooms')
    op.drop_table('account_signals')
