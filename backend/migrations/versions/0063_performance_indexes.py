"""Add performance indexes for common query patterns

This migration adds indexes to improve query performance for:
- Tenant-scoped queries (organization_id)
- Time-based queries (created_at, updated_at)
- Status-based queries (status, lifecycle_stage)
- Foreign key lookups
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0063_performance_indexes'
down_revision = '0062_domain_events'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add performance indexes for common query patterns.
    
    Note: Only adding indexes for columns that are confirmed to exist.
    Some indexes may already exist from previous migrations.
    """
    
    # Leads table - composite indexes for common query patterns
    # ix_leads_email already exists
    op.create_index('ix_leads_org_created', 'leads', ['organization_id', 'created_at'])
    op.create_index('ix_leads_org_lifecycle', 'leads', ['organization_id', 'lifecycle_stage'])
    op.create_index('ix_leads_org_score', 'leads', ['organization_id', 'score'])
    # ix_leads_owner_id already exists
    op.create_index('ix_leads_domain', 'leads', ['domain'])
    
    # Contacts table
    # ix_contacts_organization_id already exists
    op.create_index('ix_contacts_org_lead', 'contacts', ['organization_id', 'lead_id'])
    op.create_index('ix_contacts_lead_active', 'contacts', ['lead_id', 'is_active'])
    op.create_index('ix_contacts_email', 'contacts', ['email'])
    
    # Campaigns table
    # ix_campaigns_organization_id already exists
    op.create_index('ix_campaigns_org_status', 'campaigns', ['organization_id', 'status'])
    op.create_index('ix_campaigns_org_created', 'campaigns', ['organization_id', 'created_at'])
    
    # Enrollments table
    op.create_index('ix_enrollments_campaign_status', 'enrollments', ['campaign_id', 'status'])
    op.create_index('ix_enrollments_lead', 'enrollments', ['lead_id'])
    op.create_index('ix_enrollments_contact', 'enrollments', ['contact_id'])
    op.create_index('ix_enrollments_recipient', 'enrollments', ['recipient'])
    
    # Email messages table
    op.create_index('ix_email_messages_enrollment_step', 'email_messages', ['enrollment_id', 'step_number'])
    op.create_index('ix_email_messages_status_due', 'email_messages', ['status', 'due_at'])
    op.create_index('ix_email_messages_enrollment', 'email_messages', ['enrollment_id'])
    # ix_email_messages_message_id and ix_email_messages_open_token already exist as unique constraints
    
    # Email events table
    op.create_index('ix_email_events_email_type', 'email_events', ['email_id', 'event_type'])
    op.create_index('ix_email_events_event_time', 'email_events', ['event_time'])
    
    # Email replies table
    op.create_index('ix_email_replies_org_received', 'email_replies', ['organization_id', 'received_at'])
    op.create_index('ix_email_replies_enrollment', 'email_replies', ['enrollment_id'])
    op.create_index('ix_email_replies_original', 'email_replies', ['original_email_id'])
    op.create_index('ix_email_replies_sender', 'email_replies', ['sender'])
    
    # Sales tasks table
    op.create_index('ix_sales_tasks_status', 'sales_tasks', ['status'])
    op.create_index('ix_sales_tasks_created', 'sales_tasks', ['created_at'])
    
    # Products table
    # ix_products_organization_id already exists
    op.create_index('ix_products_org_status', 'products', ['organization_id', 'status'])
    op.create_index('ix_products_slug', 'products', ['slug'])
    
    # Product leads table
    op.create_index('ix_product_leads_product_stage', 'product_leads', ['product_id', 'stage'])
    op.create_index('ix_product_leads_lead', 'product_leads', ['lead_id'])
    op.create_index('ix_product_leads_status', 'product_leads', ['status'])
    
    # Batches table
    # ix_batches_organization_id already exists
    op.create_index('ix_batches_org_status', 'batches', ['organization_id', 'status'])
    op.create_index('ix_batches_created', 'batches', ['created_at'])
    
    # Import rows table
    op.create_index('ix_import_rows_batch_status', 'import_rows', ['batch_id', 'status'])
    op.create_index('ix_import_rows_lead', 'import_rows', ['lead_id'])


def downgrade() -> None:
    """Remove performance indexes."""
    
    # Drop only the indexes we created in this migration
    # Note: Some indexes may not exist if they were already present
    
    op.drop_index('ix_import_rows_lead', 'import_rows')
    op.drop_index('ix_import_rows_batch_status', 'import_rows')
    
    op.drop_index('ix_batches_created', 'batches')
    op.drop_index('ix_batches_org_status', 'batches')
    
    op.drop_index('ix_products_slug', 'products')
    op.drop_index('ix_products_org_status', 'products')
    
    op.drop_index('ix_product_leads_status', 'product_leads')
    op.drop_index('ix_product_leads_lead', 'product_leads')
    op.drop_index('ix_product_leads_product_stage', 'product_leads')
    
    op.drop_index('ix_sales_tasks_created', 'sales_tasks')
    op.drop_index('ix_sales_tasks_status', 'sales_tasks')
    
    op.drop_index('ix_email_replies_sender', 'email_replies')
    op.drop_index('ix_email_replies_original', 'email_replies')
    op.drop_index('ix_email_replies_enrollment', 'email_replies')
    op.drop_index('ix_email_replies_org_received', 'email_replies')
    
    op.drop_index('ix_email_events_event_time', 'email_events')
    op.drop_index('ix_email_events_email_type', 'email_events')
    
    op.drop_index('ix_email_messages_enrollment', 'email_messages')
    op.drop_index('ix_email_messages_status_due', 'email_messages')
    op.drop_index('ix_email_messages_enrollment_step', 'email_messages')
    
    op.drop_index('ix_enrollments_recipient', 'enrollments')
    op.drop_index('ix_enrollments_contact', 'enrollments')
    op.drop_index('ix_enrollments_lead', 'enrollments')
    op.drop_index('ix_enrollments_campaign_status', 'enrollments')
    
    op.drop_index('ix_campaigns_org_created', 'campaigns')
    op.drop_index('ix_campaigns_org_status', 'campaigns')
    
    op.drop_index('ix_contacts_email', 'contacts')
    op.drop_index('ix_contacts_lead_active', 'contacts')
    op.drop_index('ix_contacts_org_lead', 'contacts')
    
    op.drop_index('ix_leads_domain', 'leads')
    op.drop_index('ix_leads_org_score', 'leads')
    op.drop_index('ix_leads_org_lifecycle', 'leads')
    op.drop_index('ix_leads_org_created', 'leads')
