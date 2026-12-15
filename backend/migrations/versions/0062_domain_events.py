"""Add domain event infrastructure tables

This migration adds tables for the enhanced domain event system:
- domain_event_deliveries: Transactional outbox for domain events
- domain_event_consumers: Consumer processing state for idempotency
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = '0062_domain_events'
down_revision = '0061_rls_tenant_isolation'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create domain event infrastructure tables."""
    
    # Create domain_event_deliveries table
    op.create_table(
        'domain_event_deliveries',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('event_id', sa.String(36), nullable=False, unique=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('event_type', sa.String(100), nullable=False),
        sa.Column('event_version', sa.Integer(), default=1),
        sa.Column('aggregate_type', sa.String(50), nullable=False),
        sa.Column('aggregate_id', sa.String(36), nullable=False),
        sa.Column('aggregate_version', sa.Integer(), default=1),
        sa.Column('payload', postgresql.JSONB(), server_default='{}'),
        sa.Column('metadata', postgresql.JSONB(), server_default='{}'),
        sa.Column('status', sa.String(20), server_default='pending'),
        sa.Column('attempts', sa.Integer(), default=0),
        sa.Column('max_attempts', sa.Integer(), default=8),
        sa.Column('due_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('lease', sa.String(36)),
        sa.Column('lease_expires_at', sa.DateTime(timezone=True)),
        sa.Column('last_error', sa.Text()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('published_at', sa.DateTime(timezone=True)),
        sa.Column('completed_at', sa.DateTime(timezone=True)),
        sa.Column('correlation_id', sa.String(120)),
        sa.Column('causation_id', sa.String(36)),
    )
    
    # Create indexes for domain_event_deliveries
    op.create_index('ix_domain_event_due', 'domain_event_deliveries', ['status', 'due_at'])
    op.create_index('ix_domain_event_org_type', 'domain_event_deliveries', ['organization_id', 'event_type'])
    op.create_index('ix_domain_event_aggregate', 'domain_event_deliveries', ['aggregate_type', 'aggregate_id'])
    op.create_index('ix_domain_event_event_id', 'domain_event_deliveries', ['event_id'])
    op.create_index('ix_domain_event_correlation', 'domain_event_deliveries', ['correlation_id'])
    
    # Create domain_event_consumers table
    op.create_table(
        'domain_event_consumers',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('event_id', sa.String(36), sa.ForeignKey('domain_event_deliveries.event_id', ondelete='CASCADE'), nullable=False),
        sa.Column('consumer_name', sa.String(100), nullable=False),
        sa.Column('organization_id', sa.String(36), nullable=False),
        sa.Column('status', sa.String(20), server_default='pending'),
        sa.Column('processed_at', sa.DateTime(timezone=True)),
        sa.Column('error_message', sa.Text()),
        sa.Column('retry_count', sa.Integer(), default=0),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
    )
    
    # Create indexes for domain_event_consumers
    op.create_index('ix_event_consumer_lookup', 'domain_event_consumers', ['event_id', 'consumer_name'])
    op.create_index('ix_event_consumer_org', 'domain_event_consumers', ['organization_id'])


def downgrade() -> None:
    """Drop domain event infrastructure tables."""
    op.drop_table('domain_event_consumers')
    op.drop_table('domain_event_deliveries')
