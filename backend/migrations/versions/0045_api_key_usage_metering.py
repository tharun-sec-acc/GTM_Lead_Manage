"""API key usage metering counter

Revision ID: 0045_api_key_usage_metering
Revises: 0044_developer_api_keys
"""
from alembic import op
import sqlalchemy as sa

revision = "0045_api_key_usage_metering"
down_revision = "0044_developer_api_keys"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "developer_api_keys",
        sa.Column("request_count", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("developer_api_keys", "request_count")
