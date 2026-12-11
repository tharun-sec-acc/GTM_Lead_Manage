"""Invoice digital signing, share tokens, and document audit events

Revision ID: 0046_invoice_digital_signing
Revises: 0045_api_key_usage_metering
"""
from alembic import op
import sqlalchemy as sa

revision = "0046_invoice_digital_signing"
down_revision = "0045_api_key_usage_metering"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("commerce_invoices", sa.Column("share_token", sa.String(length=64), nullable=True))
    op.add_column("commerce_invoices", sa.Column("signature_name", sa.String(length=160), nullable=True))
    op.add_column("commerce_invoices", sa.Column("signature_email", sa.String(length=160), nullable=True))
    op.add_column("commerce_invoices", sa.Column("signature_consent", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("commerce_invoices", sa.Column("signature_method", sa.String(length=32), nullable=True))
    op.add_column("commerce_invoices", sa.Column("signed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("commerce_invoices", sa.Column("signature_ip", sa.String(length=64), nullable=True))
    op.add_column("commerce_invoices", sa.Column("signature_hash", sa.String(length=64), nullable=True))
    op.create_index("ix_commerce_invoices_share_token", "commerce_invoices", ["share_token"], unique=True)

    op.create_table(
        "commerce_invoice_document_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("invoice_id", sa.String(length=36), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("actor_label", sa.String(length=160), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("detail_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["invoice_id"], ["commerce_invoices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_commerce_invoice_document_events_organization_id", "commerce_invoice_document_events", ["organization_id"])
    op.create_index("ix_commerce_invoice_document_events_invoice_id", "commerce_invoice_document_events", ["invoice_id"])


def downgrade() -> None:
    op.drop_index("ix_commerce_invoice_document_events_invoice_id", table_name="commerce_invoice_document_events")
    op.drop_index("ix_commerce_invoice_document_events_organization_id", table_name="commerce_invoice_document_events")
    op.drop_table("commerce_invoice_document_events")
    op.drop_index("ix_commerce_invoices_share_token", table_name="commerce_invoices")
    for col in ("signature_hash", "signature_ip", "signed_at", "signature_method",
                "signature_consent", "signature_email", "signature_name", "share_token"):
        op.drop_column("commerce_invoices", col)
