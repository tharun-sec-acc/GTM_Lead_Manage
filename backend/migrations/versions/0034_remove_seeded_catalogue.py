"""Remove the demo product catalogue that 0012 and 0014 seeded for every tenant.

Products are tenant-owned: a workspace starts empty and the user defines its
own product line. Earlier revisions inserted VDI/IE/MCE with a NULL
organization_id, which made them show up in every account.

Revision ID: 0034_remove_seeded_catalogue
Revises: 0033_contact_columns_and_session_epoch
"""

from alembic import op
import sqlalchemy as sa

revision = "0034_remove_seeded_catalogue"
down_revision = "0033_contact_columns_and_session_epoch"
branch_labels = None
depends_on = None

_SEEDED_IDS = (
    "00000000-0000-0000-0000-000000000002",
    "00000000-0000-0000-0000-000000000003",
    "00000000-0000-0000-0000-000000000004",
)


def upgrade():
    conn = op.get_bind()

    # Drop every reference to the globally seeded catalogue before deleting it.
    conn.execute(
        sa.text("DELETE FROM product_leads WHERE product_id IN :ids").bindparams(
            sa.bindparam("ids", expanding=True)
        ),
        {"ids": list(_SEEDED_IDS)},
    )
    conn.execute(
        sa.text(
            "DELETE FROM research_fact_overrides WHERE product_id IN :ids"
        ).bindparams(sa.bindparam("ids", expanding=True)),
        {"ids": list(_SEEDED_IDS)},
    )
    conn.execute(
        sa.text(
            "UPDATE email_templates SET product_id = NULL WHERE product_id IN :ids"
        ).bindparams(sa.bindparam("ids", expanding=True)),
        {"ids": list(_SEEDED_IDS)},
    )
    conn.execute(
        sa.text("UPDATE campaigns SET product_id = NULL WHERE product_id IN :ids").bindparams(
            sa.bindparam("ids", expanding=True)
        ),
        {"ids": list(_SEEDED_IDS)},
    )
    conn.execute(
        sa.text("UPDATE batches SET product_id = NULL WHERE product_id IN :ids").bindparams(
            sa.bindparam("ids", expanding=True)
        ),
        {"ids": list(_SEEDED_IDS)},
    )
    conn.execute(
        sa.text(
            "DELETE FROM products WHERE organization_id IS NULL OR id IN :ids"
        ).bindparams(sa.bindparam("ids", expanding=True)),
        {"ids": list(_SEEDED_IDS)},
    )


def downgrade():
    # The seeded catalogue was demo content; it is intentionally not recreated.
    pass
