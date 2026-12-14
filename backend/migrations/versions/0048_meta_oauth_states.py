"""Meta OAuth state table (Facebook Login for WhatsApp/Messenger/Instagram)

Revision ID: 0048_meta_oauth_states
Revises: 0047_linkedin_oauth_states
"""
from alembic import op
import sqlalchemy as sa

revision = "0048_meta_oauth_states"
down_revision = "0047_linkedin_oauth_states"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "meta_oauth_states",
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("browser_hash", sa.String(length=64), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=True),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("state_hash"),
    )
    op.create_index("ix_meta_oauth_states_organization_id", "meta_oauth_states", ["organization_id"])


def downgrade() -> None:
    op.drop_index("ix_meta_oauth_states_organization_id", table_name="meta_oauth_states")
    op.drop_table("meta_oauth_states")
