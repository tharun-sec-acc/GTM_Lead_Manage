"""Customer context: communication identities, facts, briefings, merge audit

Revision ID: 0051_customer_context
Revises: 0050_telephony_engine
"""
from alembic import op
import sqlalchemy as sa

revision = "0051_customer_context"
down_revision = "0050_telephony_engine"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "communication_identities",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36),
                  sa.ForeignKey("organizations.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("address", sa.String(320), nullable=False),
        sa.Column("lead_id", sa.String(36),
                  sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("contact_id", sa.String(36),
                  sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(20), server_default="unresolved", nullable=False),
        sa.Column("verified", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("display_name", sa.String(300), nullable=True),
        sa.Column("provenance", sa.JSON(), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "channel", "address",
                            name="uq_comm_identity_address"),
    )
    op.create_index("ix_communication_identities_organization_id",
                    "communication_identities", ["organization_id"])
    op.create_index("ix_communication_identities_lead_id",
                    "communication_identities", ["lead_id"])

    op.create_table(
        "customer_facts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36),
                  sa.ForeignKey("organizations.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("lead_id", sa.String(36),
                  sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=True),
        sa.Column("contact_id", sa.String(36),
                  sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("fact_type", sa.String(60), nullable=False),
        sa.Column("fact_text", sa.Text(), nullable=False),
        sa.Column("source_type", sa.String(40), nullable=True),
        sa.Column("source_id", sa.String(64), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("status", sa.String(20), server_default="ai_inferred", nullable=False),
        sa.Column("confirmed_by", sa.String(36), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("superseded_by", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_customer_facts_organization_id", "customer_facts",
                    ["organization_id"])
    op.create_index("ix_customer_facts_lead_id", "customer_facts", ["lead_id"])

    op.create_table(
        "customer_briefings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36),
                  sa.ForeignKey("organizations.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("lead_id", sa.String(36),
                  sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content", sa.JSON(), nullable=True),
        sa.Column("source_hash", sa.String(64), nullable=True),
        sa.Column("generated_by", sa.String(20), server_default="deterministic", nullable=False),
        sa.Column("status", sa.String(20), server_default="ready", nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_customer_briefings_organization_id", "customer_briefings",
                    ["organization_id"])
    op.create_index("ix_customer_briefings_lead_id", "customer_briefings", ["lead_id"])

    op.create_table(
        "identity_merge_audit",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36),
                  sa.ForeignKey("organizations.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("identity_id", sa.String(36), nullable=False),
        sa.Column("action", sa.String(30), nullable=False),
        sa.Column("actor_user_id", sa.String(36), nullable=True),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_identity_merge_audit_organization_id",
                    "identity_merge_audit", ["organization_id"])


def downgrade() -> None:
    op.drop_table("identity_merge_audit")
    op.drop_table("customer_briefings")
    op.drop_table("customer_facts")
    op.drop_table("communication_identities")
