"""Keep workspace-created mail suppressions within their organization."""

from alembic import op
import sqlalchemy as sa

revision = "0037_workspace_mail_suppressions"
down_revision = "0036_attachment_ownership"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "workspace_mail_suppressions",
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("email", sa.String(320), primary_key=True),
        sa.Column("reason", sa.String(100), nullable=False),
    )


def downgrade():
    op.drop_table("workspace_mail_suppressions")
