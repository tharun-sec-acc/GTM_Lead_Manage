"""Post-call fact extraction status on telephony calls

Revision ID: 0053_call_fact_status
Revises: 0052_telephony_runtime
"""
from alembic import op
import sqlalchemy as sa

revision = "0053_call_fact_status"
down_revision = "0052_telephony_runtime"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("telephony_calls", sa.Column("fact_status", sa.String(20),
                nullable=False, server_default="none"))


def downgrade() -> None:
    op.drop_column("telephony_calls", "fact_status")
