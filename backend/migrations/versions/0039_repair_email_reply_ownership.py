"""Repair the email reply ownership column when 0036 was recorded before it applied fully."""

from alembic import op
import sqlalchemy as sa

revision = "0039_repair_email_reply_ownership"
down_revision = "0038_product_market_suggestions"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("email_replies")}
    if "organization_id" not in columns:
        with op.batch_alter_table("email_replies") as table:
            table.add_column(sa.Column("organization_id", sa.String(36), nullable=True))
            table.create_foreign_key(
                "fk_email_replies_organization_id", "organizations",
                ["organization_id"], ["id"], ondelete="CASCADE",
            )
            table.create_index("ix_email_replies_organization_id", ["organization_id"])
    op.execute(sa.text("""
        UPDATE email_replies SET organization_id = (
            SELECT campaigns.organization_id
            FROM enrollments JOIN campaigns ON campaigns.id = enrollments.campaign_id
            WHERE enrollments.id = email_replies.enrollment_id
        )
        WHERE organization_id IS NULL AND enrollment_id IS NOT NULL
    """))


def downgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("email_replies")}
    if "organization_id" in columns:
        with op.batch_alter_table("email_replies") as table:
            table.drop_index("ix_email_replies_organization_id")
            table.drop_constraint("fk_email_replies_organization_id", type="foreignkey")
            table.drop_column("organization_id")
