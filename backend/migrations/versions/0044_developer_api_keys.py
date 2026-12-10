"""Scoped tenant developer API keys (module 24)

Revision ID: 0044_developer_api_keys
Revises: 0043_market_webhook_subscription_tenant_scope
"""
from alembic import op
import sqlalchemy as sa

revision = "0044_developer_api_keys"
down_revision = "0043_market_webhook_subscription_tenant_scope"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "developer_api_keys",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("key_prefix", sa.String(length=16), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key_hash"),
    )
    op.create_index("ix_developer_api_keys_organization_id", "developer_api_keys", ["organization_id"])
    op.create_index("ix_dev_api_keys_org", "developer_api_keys", ["organization_id", "revoked_at"])


def downgrade() -> None:
    op.drop_index("ix_dev_api_keys_org", table_name="developer_api_keys")
    op.drop_index("ix_developer_api_keys_organization_id", table_name="developer_api_keys")
    op.drop_table("developer_api_keys")
