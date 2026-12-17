"""Add PostgreSQL Row-Level Security (RLS) policies for tenant isolation

This migration adds RLS policies to enforce tenant isolation at the database level
as defense in depth, complementing the application-level organization_id filters.

The policies use the transaction-local setting 'insightpilots.organization_id'
which is set by the bind_tenant() function in app/tenancy.py.

This migration focuses on the most critical tenant-owned tables.
Additional tables can be added in subsequent migrations.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0061_rls_tenant_isolation'
down_revision = '0060_event_cursor'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add RLS policies to critical tenant-owned tables."""
    if op.get_bind().dialect.name != "postgresql":
        return
    
    # Core business tables - highest priority for tenant isolation
    critical_tables = [
        'leads',
        'contacts',
        'crm_opportunities',
        'crm_activities',
        'crm_tasks',
        'customer_events',
        'automation_workflows',
        'automation_workflow_executions',
        'commerce_products',
        'commerce_quotes',
        'commerce_invoices',
        'telephony_calls',
        'conversations',
        'conversation_messages',
        'delivery_projects',
        'customers_tickets',
        'customers_health_records',
        'products',
        'campaigns',
        'batches',
    ]
    
    for table in critical_tables:
        # Enable RLS
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        
        # Create policy for SELECT
        op.execute(f"""
            CREATE POLICY {table}_tenant_select ON {table}
            FOR SELECT
            USING (organization_id = current_setting('insightpilots.organization_id', true))
        """)
        
        # Create policy for INSERT
        op.execute(f"""
            CREATE POLICY {table}_tenant_insert ON {table}
            FOR INSERT
            WITH CHECK (organization_id = current_setting('insightpilots.organization_id', true))
        """)
        
        # Create policy for UPDATE
        op.execute(f"""
            CREATE POLICY {table}_tenant_update ON {table}
            FOR UPDATE
            USING (organization_id = current_setting('insightpilots.organization_id', true))
            WITH CHECK (organization_id = current_setting('insightpilots.organization_id', true))
        """)
        
        # Create policy for DELETE
        op.execute(f"""
            CREATE POLICY {table}_tenant_delete ON {table}
            FOR DELETE
            USING (organization_id = current_setting('insightpilots.organization_id', true))
        """)


def downgrade() -> None:
    """Remove RLS policies from critical tenant-owned tables."""
    if op.get_bind().dialect.name != "postgresql":
        return
    
    critical_tables = [
        'leads',
        'contacts',
        'crm_opportunities',
        'crm_activities',
        'crm_tasks',
        'customer_events',
        'automation_workflows',
        'automation_workflow_executions',
        'commerce_products',
        'commerce_quotes',
        'commerce_invoices',
        'telephony_calls',
        'conversations',
        'conversation_messages',
        'delivery_projects',
        'customers_tickets',
        'customers_health_records',
        'products',
        'campaigns',
        'batches',
    ]
    
    for table in critical_tables:
        # Drop policies
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_select ON {table}")
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_insert ON {table}")
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_update ON {table}")
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_delete ON {table}")
        
        # Disable RLS
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
