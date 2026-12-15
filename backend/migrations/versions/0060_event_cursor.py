"""Support keyset pagination in the event stream."""
from alembic import op

revision = "0060_event_cursor"
down_revision = "0059_workflow_deliveries"
branch_labels = depends_on = None


def upgrade():
    op.create_index("ix_event_ingestion_cursor", "customer_events", ["organization_id", "created_at", "id"])


def downgrade():
    op.drop_index("ix_event_ingestion_cursor", table_name="customer_events")
