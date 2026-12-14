"""Telephony runtime: SIP extensions, trunk sync state, call pipeline status

Revision ID: 0052_telephony_runtime
Revises: 0051_customer_context
"""
from alembic import op
import sqlalchemy as sa

revision = "0052_telephony_runtime"
down_revision = "0051_customer_context"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("telephony_calls", sa.Column("recording_status", sa.String(20),
                nullable=False, server_default="none"))
    op.add_column("telephony_calls", sa.Column("transcript_status", sa.String(20),
                nullable=False, server_default="none"))
    op.add_column("telephony_calls", sa.Column("recording_path", sa.String(512), nullable=True))
    op.add_column("telephony_calls", sa.Column("summary_status", sa.String(20),
                nullable=False, server_default="none"))

    op.add_column("telephony_sip_trunks", sa.Column("sync_status", sa.String(20),
                nullable=False, server_default="pending"))
    op.add_column("telephony_sip_trunks", sa.Column("sync_error", sa.String(300), nullable=True))
    op.add_column("telephony_sip_trunks", sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "telephony_extensions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36),
                  sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("extension", sa.String(8), nullable=False),
        sa.Column("sip_username", sa.String(120), nullable=False),
        sa.Column("password_encrypted", sa.LargeBinary(), nullable=False),
        sa.Column("display_name", sa.String(120), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sync_status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_telephony_ext_user"),
        sa.UniqueConstraint("extension", name="uq_telephony_ext_number"),
    )


def downgrade() -> None:
    op.drop_table("telephony_extensions")
    op.drop_column("telephony_sip_trunks", "last_sync_at")
    op.drop_column("telephony_sip_trunks", "sync_error")
    op.drop_column("telephony_sip_trunks", "sync_status")
    op.drop_column("telephony_calls", "summary_status")
    op.drop_column("telephony_calls", "recording_path")
    op.drop_column("telephony_calls", "transcript_status")
    op.drop_column("telephony_calls", "recording_status")
