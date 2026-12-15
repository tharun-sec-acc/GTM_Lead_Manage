"""Provider recording retrieval metadata

Revision ID: 0057_provider_recordings
Revises: 0056_industry_editions
"""
from alembic import op
import sqlalchemy as sa

revision = "0057_provider_recordings"
down_revision = "0056_industry_editions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("telephony_calls", sa.Column("recording_checksum", sa.String(64), nullable=True))
    op.add_column("telephony_calls", sa.Column("recording_original_url", sa.String(1024), nullable=True))
    op.add_column("telephony_calls", sa.Column("recording_retrieved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("telephony_calls", sa.Column("recording_deleted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("telephony_calls", "recording_deleted_at")
    op.drop_column("telephony_calls", "recording_retrieved_at")
    op.drop_column("telephony_calls", "recording_original_url")
    op.drop_column("telephony_calls", "recording_checksum")
