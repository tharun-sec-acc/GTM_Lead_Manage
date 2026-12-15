"""Conversation snooze timestamp for inbox filters

Revision ID: 0058_conversation_snooze
Revises: 0057_provider_recordings
"""
from alembic import op
import sqlalchemy as sa

revision = "0058_conversation_snooze"
down_revision = "0057_provider_recordings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("snoozed_until", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("conversations", "snoozed_until")
