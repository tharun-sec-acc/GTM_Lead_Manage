"""Add commerce, customers, support, delivery projects, and telephony tables

Revision ID: 0025_commercials_support_ops
Revises: 0024_marketing_automation
Create Date: 2026-11-24 16:30:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0025_commercials_support_ops"
down_revision: Union[str, None] = "0024_marketing_automation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Commerce products
    op.create_table(
        "commerce_products",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=64), server_default="Service", nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("unit_price", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("currency", sa.String(length=10), server_default="USD", nullable=False),
        sa.Column("recurring_interval", sa.String(length=20), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "sku", name="uq_commerce_product_org_sku"),
    )
    op.create_index("ix_commerce_products_org_id", "commerce_products", ["organization_id"])

    # 2. Commerce quotes
    op.create_table(
        "commerce_quotes",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("quote_number", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("deal_id", sa.String(length=36), sa.ForeignKey("crm_opportunities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("lead_id", sa.String(length=36), sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("customer_name", sa.String(length=160), nullable=False),
        sa.Column("customer_email", sa.String(length=160), nullable=False),
        sa.Column("subtotal", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("discount_amount", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("tax_amount", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("total_amount", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("currency", sa.String(length=10), server_default="USD", nullable=False),
        sa.Column("status", sa.String(length=32), server_default="draft", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("terms", sa.Text(), nullable=True),
        sa.Column("created_by_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "quote_number", name="uq_commerce_quote_number"),
    )
    op.create_index("ix_commerce_quotes_org_id", "commerce_quotes", ["organization_id"])
    op.create_index("ix_commerce_quotes_quote_number", "commerce_quotes", ["quote_number"])

    # 3. Commerce quote items
    op.create_table(
        "commerce_quote_items",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("quote_id", sa.String(length=36), sa.ForeignKey("commerce_quotes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.String(length=36), sa.ForeignKey("commerce_products.id", ondelete="SET NULL"), nullable=True),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("quantity", sa.Float(), server_default="1.0", nullable=False),
        sa.Column("unit_price", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("discount_pct", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("total_price", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_index("ix_commerce_quote_items_quote_id", "commerce_quote_items", ["quote_id"])

    # 4. Commerce proposals and contracts
    op.create_table(
        "commerce_proposals_contracts",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("quote_id", sa.String(length=36), sa.ForeignKey("commerce_quotes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("deal_id", sa.String(length=36), sa.ForeignKey("crm_opportunities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="draft", nullable=False),
        sa.Column("content_html", sa.Text(), nullable=False),
        sa.Column("e_signature_name", sa.String(length=160), nullable=True),
        sa.Column("e_signature_email", sa.String(length=160), nullable=True),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_commerce_proposals_contracts_org_id", "commerce_proposals_contracts", ["organization_id"])

    # 5. Commerce invoices
    op.create_table(
        "commerce_invoices",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("invoice_number", sa.String(length=64), nullable=False),
        sa.Column("quote_id", sa.String(length=36), sa.ForeignKey("commerce_quotes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("deal_id", sa.String(length=36), sa.ForeignKey("crm_opportunities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("customer_name", sa.String(length=160), nullable=False),
        sa.Column("customer_email", sa.String(length=160), nullable=False),
        sa.Column("amount", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("tax_amount", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("total_amount", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("currency", sa.String(length=10), server_default="USD", nullable=False),
        sa.Column("status", sa.String(length=32), server_default="draft", nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payment_method", sa.String(length=64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "invoice_number", name="uq_commerce_invoice_number"),
    )
    op.create_index("ix_commerce_invoices_org_id", "commerce_invoices", ["organization_id"])
    op.create_index("ix_commerce_invoices_invoice_number", "commerce_invoices", ["invoice_number"])

    # 6. Commerce payment links
    op.create_table(
        "commerce_payment_links",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("invoice_id", sa.String(length=36), sa.ForeignKey("commerce_invoices.id", ondelete="SET NULL"), nullable=True),
        sa.Column("quote_id", sa.String(length=36), sa.ForeignKey("commerce_quotes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider", sa.String(length=32), server_default="mock", nullable=False),
        sa.Column("payment_url", sa.String(length=512), nullable=False),
        sa.Column("amount", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("currency", sa.String(length=10), server_default="USD", nullable=False),
        sa.Column("status", sa.String(length=32), server_default="active", nullable=False),
        sa.Column("external_id", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_commerce_payment_links_org_id", "commerce_payment_links", ["organization_id"])

    # 7. Customer support tickets
    op.create_table(
        "customers_tickets",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ticket_number", sa.String(length=64), nullable=False),
        sa.Column("lead_id", sa.String(length=36), sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("contact_email", sa.String(length=160), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=64), server_default="technical", nullable=False),
        sa.Column("priority", sa.String(length=32), server_default="medium", nullable=False),
        sa.Column("status", sa.String(length=32), server_default="open", nullable=False),
        sa.Column("assigned_to_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sla_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("csat_score", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "ticket_number", name="uq_customers_ticket_number"),
    )
    op.create_index("ix_customers_tickets_org_id", "customers_tickets", ["organization_id"])
    op.create_index("ix_customers_tickets_ticket_number", "customers_tickets", ["ticket_number"])

    # 8. Customer ticket messages
    op.create_table(
        "customers_ticket_messages",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("ticket_id", sa.String(length=36), sa.ForeignKey("customers_tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_type", sa.String(length=32), nullable=False),
        sa.Column("sender_email", sa.String(length=160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("is_internal", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_customers_ticket_messages_ticket_id", "customers_ticket_messages", ["ticket_id"])

    # 9. Customer health records
    op.create_table(
        "customers_health_records",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lead_id", sa.String(length=36), sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("health_score", sa.Integer(), server_default="100", nullable=False),
        sa.Column("health_status", sa.String(length=32), server_default="healthy", nullable=False),
        sa.Column("churn_risk_score", sa.Integer(), server_default="0", nullable=False),
        sa.Column("onboarding_pct", sa.Integer(), server_default="0", nullable=False),
        sa.Column("nps_score", sa.Integer(), nullable=True),
        sa.Column("last_contact_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "lead_id", name="uq_customers_health_lead"),
    )
    op.create_index("ix_customers_health_records_org_id", "customers_health_records", ["organization_id"])

    # 10. Customer onboarding tasks
    op.create_table(
        "customers_onboarding_tasks",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lead_id", sa.String(length=36), sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("sequence_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("due_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_customers_onboarding_tasks_org_id", "customers_onboarding_tasks", ["organization_id"])

    # 11. Customer portal sessions
    op.create_table(
        "customers_portal_sessions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lead_id", sa.String(length=36), sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("access_token", sa.String(length=128), unique=True, nullable=False),
        sa.Column("customer_email", sa.String(length=160), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_customers_portal_sessions_token", "customers_portal_sessions", ["access_token"])

    # 12. Delivery projects
    op.create_table(
        "delivery_projects",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("deal_id", sa.String(length=36), sa.ForeignKey("crm_opportunities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("lead_id", sa.String(length=36), sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("client_name", sa.String(length=160), nullable=False),
        sa.Column("client_email", sa.String(length=160), nullable=True),
        sa.Column("status", sa.String(length=32), server_default="planning", nullable=False),
        sa.Column("budget", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("currency", sa.String(length=10), server_default="USD", nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("target_end_date", sa.Date(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("owner_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_delivery_projects_org_id", "delivery_projects", ["organization_id"])

    # 13. Delivery milestones
    op.create_table(
        "delivery_milestones",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("delivery_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("sequence_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_delivery_milestones_project_id", "delivery_milestones", ["project_id"])

    # 14. Delivery tasks
    op.create_table(
        "delivery_tasks",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("delivery_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("milestone_id", sa.String(length=36), sa.ForeignKey("delivery_milestones.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), server_default="todo", nullable=False),
        sa.Column("priority", sa.String(length=32), server_default="medium", nullable=False),
        sa.Column("assigned_to_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_delivery_tasks_project_id", "delivery_tasks", ["project_id"])

    # 15. Telephony calls
    op.create_table(
        "telephony_calls",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("caller_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("lead_id", sa.String(length=36), sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("deal_id", sa.String(length=36), sa.ForeignKey("crm_opportunities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("direction", sa.String(length=16), server_default="outbound", nullable=False),
        sa.Column("from_number", sa.String(length=32), nullable=False),
        sa.Column("to_number", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="initiated", nullable=False),
        sa.Column("duration_seconds", sa.Integer(), server_default="0", nullable=False),
        sa.Column("recording_url", sa.String(length=512), nullable=True),
        sa.Column("transcript", sa.Text(), nullable=True),
        sa.Column("ai_summary", sa.Text(), nullable=True),
        sa.Column("sentiment", sa.String(length=32), nullable=True),
        sa.Column("disposition_code", sa.String(length=64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_telephony_calls_org_id", "telephony_calls", ["organization_id"])

    # 16. Telephony settings
    op.create_table(
        "telephony_settings",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(length=32), server_default="mock", nullable=False),
        sa.Column("phone_number", sa.String(length=32), server_default="+1-555-0100", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("auto_record", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("auto_transcribe", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", name="uq_telephony_org_settings"),
    )
    op.create_index("ix_telephony_settings_org_id", "telephony_settings", ["organization_id"])


def downgrade() -> None:
    op.drop_table("telephony_settings")
    op.drop_table("telephony_calls")
    op.drop_table("delivery_tasks")
    op.drop_table("delivery_milestones")
    op.drop_table("delivery_projects")
    op.drop_table("customers_portal_sessions")
    op.drop_table("customers_onboarding_tasks")
    op.drop_table("customers_health_records")
    op.drop_table("customers_ticket_messages")
    op.drop_table("customers_tickets")
    op.drop_table("commerce_payment_links")
    op.drop_table("commerce_invoices")
    op.drop_table("commerce_proposals_contracts")
    op.drop_table("commerce_quote_items")
    op.drop_table("commerce_quotes")
    op.drop_table("commerce_products")
