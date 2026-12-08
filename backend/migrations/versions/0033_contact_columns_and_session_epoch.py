"""Align contact/ticket/task columns with the models and add session invalidation.

Several columns were added to the SQLAlchemy models without a matching revision,
so a database built purely from `alembic upgrade head` was missing them (and
`alembic check` flagged the drift). This revision adds them, plus
`users.session_epoch`, which lets a password change or reset retire every
session token issued before it.

Revision ID: 0033_contact_columns_and_session_epoch
Revises: 0032_gstin_radar_configs
Create Date: 2026-11-29 11:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0033_contact_columns_and_session_epoch"
down_revision: Union[str, Sequence[str], None] = "0032_gstin_radar_configs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(table: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


def _indexes(table: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return set()
    return {index["name"] for index in inspector.get_indexes(table)}


def upgrade() -> None:
    # Guarded so the revision is safe on databases where these columns were
    # already created out-of-band with `Base.metadata.create_all`.
    if "phone" not in _columns("contacts"):
        op.add_column("contacts", sa.Column("phone", sa.String(length=100), nullable=True))

    if "contact_id" not in _columns("crm_tasks"):
        op.add_column("crm_tasks", sa.Column("contact_id", sa.String(length=36), nullable=True))
    if "ix_crm_tasks_contact_id" not in _indexes("crm_tasks"):
        op.create_index("ix_crm_tasks_contact_id", "crm_tasks", ["contact_id"])

    ticket_columns = _columns("customers_tickets")
    if "contact_name" not in ticket_columns:
        op.add_column(
            "customers_tickets", sa.Column("contact_name", sa.String(length=120), nullable=True)
        )
    if "contact_phone" not in ticket_columns:
        op.add_column(
            "customers_tickets", sa.Column("contact_phone", sa.String(length=32), nullable=True)
        )
    if "product_affected" not in ticket_columns:
        op.add_column(
            "customers_tickets",
            sa.Column("product_affected", sa.String(length=120), nullable=True),
        )

    if "session_epoch" not in _columns("users"):
        op.add_column(
            "users",
            sa.Column("session_epoch", sa.Integer(), server_default="0", nullable=False),
        )


def downgrade() -> None:
    if "session_epoch" in _columns("users"):
        op.drop_column("users", "session_epoch")

    ticket_columns = _columns("customers_tickets")
    if "product_affected" in ticket_columns:
        op.drop_column("customers_tickets", "product_affected")
    if "contact_phone" in ticket_columns:
        op.drop_column("customers_tickets", "contact_phone")
    if "contact_name" in ticket_columns:
        op.drop_column("customers_tickets", "contact_name")

    if "ix_crm_tasks_contact_id" in _indexes("crm_tasks"):
        op.drop_index("ix_crm_tasks_contact_id", table_name="crm_tasks")
    if "contact_id" in _columns("crm_tasks"):
        op.drop_column("crm_tasks", "contact_id")

    if "phone" in _columns("contacts"):
        op.drop_column("contacts", "phone")
