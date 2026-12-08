"""add lead connectors and ingestion framework

Revision ID: 0028_connectors_and_lead_sources
Revises: 0027_next_gen_crm_tables
Create Date: 2026-11-26 17:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0028_connectors_and_lead_sources'
down_revision: Union[str, Sequence[str], None] = '0027_next_gen_crm_tables'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'lead_connectors',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('connector_type', sa.String(length=40), nullable=False),
        sa.Column('status', sa.String(length=20), server_default='active', nullable=False),
        sa.Column('webhook_slug', sa.String(length=64), nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('credentials', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('field_mappings', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('sync_schedule', sa.String(length=30), server_default='realtime', nullable=False),
        sa.Column('last_synced_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('leads_captured_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('organization_id', 'name', name='uq_connector_org_name'),
    )
    op.create_index('ix_connector_org_type', 'lead_connectors', ['organization_id', 'connector_type'], unique=False)
    op.create_index(op.f('ix_lead_connectors_organization_id'), 'lead_connectors', ['organization_id'], unique=False)
    op.create_index(op.f('ix_lead_connectors_webhook_slug'), 'lead_connectors', ['webhook_slug'], unique=True)


def downgrade() -> None:
    op.drop_index(op.f('ix_lead_connectors_webhook_slug'), table_name='lead_connectors')
    op.drop_index(op.f('ix_lead_connectors_organization_id'), table_name='lead_connectors')
    op.drop_index('ix_connector_org_type', table_name='lead_connectors')
    op.drop_table('lead_connectors')
