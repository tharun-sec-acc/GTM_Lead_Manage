"""Record workspace ownership for outreach attachments."""

from alembic import op
import sqlalchemy as sa

revision = "0036_attachment_ownership"
down_revision = "0035_product_documents"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("email_attachments") as table:
        table.add_column(sa.Column("organization_id", sa.String(36)))
        table.create_foreign_key(
            "fk_email_attachments_organization_id", "organizations",
            ["organization_id"], ["id"], ondelete="CASCADE",
        )
        table.create_index("ix_email_attachments_organization_id", ["organization_id"])
    op.execute("""
        UPDATE email_attachments
        SET organization_id = (
            SELECT campaigns.organization_id
            FROM email_messages
            JOIN enrollments ON enrollments.id = email_messages.enrollment_id
            JOIN campaigns ON campaigns.id = enrollments.campaign_id
            WHERE email_messages.id = email_attachments.message_id
        )
        WHERE message_id IS NOT NULL
    """)
    with op.batch_alter_table("email_replies") as table:
        table.add_column(sa.Column("organization_id", sa.String(36)))
        table.create_foreign_key(
            "fk_email_replies_organization_id", "organizations",
            ["organization_id"], ["id"], ondelete="CASCADE",
        )
        table.create_index("ix_email_replies_organization_id", ["organization_id"])
    op.execute("""
        UPDATE email_replies SET organization_id = (
            SELECT campaigns.organization_id
            FROM enrollments JOIN campaigns ON campaigns.id = enrollments.campaign_id
            WHERE enrollments.id = email_replies.enrollment_id
        )
        WHERE enrollment_id IS NOT NULL
    """)


def downgrade():
    with op.batch_alter_table("email_replies") as table:
        table.drop_index("ix_email_replies_organization_id")
        table.drop_constraint("fk_email_replies_organization_id", type_="foreignkey")
        table.drop_column("organization_id")
    with op.batch_alter_table("email_attachments") as table:
        table.drop_index("ix_email_attachments_organization_id")
        table.drop_constraint("fk_email_attachments_organization_id", type_="foreignkey")
        table.drop_column("organization_id")
