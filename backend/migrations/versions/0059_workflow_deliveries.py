"""Durable customer event delivery. Review duplicate request keys before upgrading."""
from alembic import op
import sqlalchemy as sa

revision = "0059_workflow_deliveries"
down_revision = "0058_conversation_snooze"
branch_labels = depends_on = None


def upgrade():
    op.create_index("uq_event_request", "customer_events", ["organization_id", "idempotency_key"],
                    unique=True, postgresql_where=sa.text("idempotency_key <> ''"),
                    sqlite_where=sa.text("idempotency_key <> ''"))
    op.create_table(
        "workflow_deliveries",
        sa.Column("event_id", sa.String(36), sa.ForeignKey("customer_events.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("organization_id", sa.String(36), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease", sa.String(36)),
        sa.Column("last_error", sa.String(120)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_delivery_due", "workflow_deliveries", ["status", "due_at"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM workflow_deliveries WHERE status <> 'done'")):
        raise RuntimeError("Drain or reconcile outstanding deliveries before downgrade.")
    op.drop_table("workflow_deliveries")
    op.drop_index("uq_event_request", table_name="customer_events")
