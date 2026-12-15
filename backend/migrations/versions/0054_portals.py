"""Configurable customer, partner and vendor portals

Revision ID: 0054_portals
Revises: 0053_call_fact_status
"""
from alembic import op
import sqlalchemy as sa

revision = "0054_portals"
down_revision = "0053_call_fact_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "portal_configurations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("portal_type", sa.String(20), nullable=False, server_default="customer"),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("welcome_message", sa.Text(), nullable=True),
        sa.Column("theme_color", sa.String(20), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("enabled_modules", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("custom_navigation", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_by_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "portal_type", "slug", name="uq_portal_config_slug"),
    )
    op.create_index("ix_portal_configurations_organization_id", "portal_configurations", ["organization_id"])
    op.create_index("ix_portal_configurations_slug", "portal_configurations", ["slug"])

    op.create_table(
        "portal_invitations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "portal_configuration_id",
            sa.String(36),
            sa.ForeignKey("portal_configurations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("name", sa.String(200), nullable=True),
        sa.Column("company_name", sa.String(300), nullable=True),
        sa.Column("portal_type", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_id", sa.String(36), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_membership_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_portal_invitations_organization_id", "portal_invitations", ["organization_id"])
    op.create_index("ix_portal_invitations_portal_configuration_id", "portal_invitations", ["portal_configuration_id"])
    op.create_index("ix_portal_invitations_email", "portal_invitations", ["email"])
    op.create_index("ix_portal_invitations_token_hash", "portal_invitations", ["token_hash"], unique=True)

    op.create_table(
        "portal_memberships",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "portal_configuration_id",
            sa.String(36),
            sa.ForeignKey("portal_configurations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("display_name", sa.String(200), nullable=True),
        sa.Column("company_name", sa.String(300), nullable=True),
        sa.Column("portal_type", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("access_token_hash", sa.String(64), nullable=False),
        sa.Column("token_issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_access_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lead_id", sa.String(36), sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "portal_configuration_id", "email", name="uq_portal_member_email"),
    )
    op.create_index("ix_portal_memberships_organization_id", "portal_memberships", ["organization_id"])
    op.create_index("ix_portal_memberships_portal_configuration_id", "portal_memberships", ["portal_configuration_id"])
    op.create_index("ix_portal_memberships_email", "portal_memberships", ["email"])
    op.create_index("ix_portal_memberships_lead_id", "portal_memberships", ["lead_id"])
    op.create_index("ix_portal_memberships_access_token_hash", "portal_memberships", ["access_token_hash"], unique=True)

    op.create_table(
        "portal_partner_deals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "portal_configuration_id",
            sa.String(36),
            sa.ForeignKey("portal_configurations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "membership_id",
            sa.String(36),
            sa.ForeignKey("portal_memberships.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("company_name", sa.String(300), nullable=False),
        sa.Column("contact_name", sa.String(200), nullable=True),
        sa.Column("contact_email", sa.String(320), nullable=True),
        sa.Column("contact_phone", sa.String(60), nullable=True),
        sa.Column("deal_value_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("status", sa.String(20), nullable=False, server_default="submitted"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("expected_close_date", sa.Date(), nullable=True),
        sa.Column("lead_id", sa.String(36), sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("reviewed_by_id", sa.String(36), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_portal_partner_deals_organization_id", "portal_partner_deals", ["organization_id"])
    op.create_index("ix_portal_partner_deals_portal_configuration_id", "portal_partner_deals", ["portal_configuration_id"])
    op.create_index("ix_portal_partner_deals_membership_id", "portal_partner_deals", ["membership_id"])
    op.create_index("ix_portal_partner_deals_lead_id", "portal_partner_deals", ["lead_id"])

    op.create_table(
        "portal_vendor_compliance",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "portal_configuration_id",
            sa.String(36),
            sa.ForeignKey("portal_configurations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "membership_id",
            sa.String(36),
            sa.ForeignKey("portal_memberships.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("document_type", sa.String(40), nullable=False, server_default="other"),
        sa.Column("document_number", sa.String(120), nullable=True),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("reference_url", sa.String(500), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="submitted"),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("reviewed_by_id", sa.String(36), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_portal_vendor_compliance_organization_id", "portal_vendor_compliance", ["organization_id"])
    op.create_index("ix_portal_vendor_compliance_portal_configuration_id", "portal_vendor_compliance", ["portal_configuration_id"])
    op.create_index("ix_portal_vendor_compliance_membership_id", "portal_vendor_compliance", ["membership_id"])


def downgrade() -> None:
    op.drop_index("ix_portal_vendor_compliance_membership_id", table_name="portal_vendor_compliance")
    op.drop_index("ix_portal_vendor_compliance_portal_configuration_id", table_name="portal_vendor_compliance")
    op.drop_index("ix_portal_vendor_compliance_organization_id", table_name="portal_vendor_compliance")
    op.drop_table("portal_vendor_compliance")

    op.drop_index("ix_portal_partner_deals_lead_id", table_name="portal_partner_deals")
    op.drop_index("ix_portal_partner_deals_membership_id", table_name="portal_partner_deals")
    op.drop_index("ix_portal_partner_deals_portal_configuration_id", table_name="portal_partner_deals")
    op.drop_index("ix_portal_partner_deals_organization_id", table_name="portal_partner_deals")
    op.drop_table("portal_partner_deals")

    op.drop_index("ix_portal_memberships_access_token_hash", table_name="portal_memberships")
    op.drop_index("ix_portal_memberships_lead_id", table_name="portal_memberships")
    op.drop_index("ix_portal_memberships_email", table_name="portal_memberships")
    op.drop_index("ix_portal_memberships_portal_configuration_id", table_name="portal_memberships")
    op.drop_index("ix_portal_memberships_organization_id", table_name="portal_memberships")
    op.drop_table("portal_memberships")

    op.drop_index("ix_portal_invitations_token_hash", table_name="portal_invitations")
    op.drop_index("ix_portal_invitations_email", table_name="portal_invitations")
    op.drop_index("ix_portal_invitations_portal_configuration_id", table_name="portal_invitations")
    op.drop_index("ix_portal_invitations_organization_id", table_name="portal_invitations")
    op.drop_table("portal_invitations")

    op.drop_index("ix_portal_configurations_slug", table_name="portal_configurations")
    op.drop_index("ix_portal_configurations_organization_id", table_name="portal_configurations")
    op.drop_table("portal_configurations")
