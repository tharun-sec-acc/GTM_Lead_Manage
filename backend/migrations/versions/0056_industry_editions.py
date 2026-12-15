"""Tenant industry edition configuration

Revision ID: 0056_industry_editions
Revises: 0055_ai_agents
"""
from alembic import op
import sqlalchemy as sa

revision = "0056_industry_editions"
down_revision = "0055_ai_agents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "industry_edition_configs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("edition_key", sa.String(60), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("terminology", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("pipeline_stages", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("qualification_fields", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("enabled_modules", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("dashboard_widgets", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("pipeline_id", sa.String(36), sa.ForeignKey("crm_pipelines.id", ondelete="SET NULL"), nullable=True),
        sa.Column("applied_by_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "edition_key", name="uq_industry_edition_org_key"),
    )
    op.create_index("ix_industry_edition_configs_organization_id", "industry_edition_configs", ["organization_id"])


def downgrade() -> None:
    op.drop_index("ix_industry_edition_configs_organization_id", table_name="industry_edition_configs")
    op.drop_table("industry_edition_configs")
