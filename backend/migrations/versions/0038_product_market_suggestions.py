"""Persist product-first market discovery runs and checkpoints."""

from alembic import op
import sqlalchemy as sa

revision = "0038_product_market_suggestions"
down_revision = "0037_workspace_mail_suppressions"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "market_suggestion_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("product_id", sa.String(36), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("product_name", sa.String(200), nullable=False),
        sa.Column("product_material", sa.Text(), nullable=False),
        sa.Column("product_website", sa.Text()),
        sa.Column("geography", sa.String(160), nullable=False),
        sa.Column("plan", sa.JSON(), nullable=False),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column("source_notes", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("model_used", sa.String(200)),
        sa.Column("worker_token", sa.String(36)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("product_id", "organization_id", "status"):
        op.create_index(f"ix_market_suggestion_runs_{column}", "market_suggestion_runs", [column])


def downgrade():
    op.drop_table("market_suggestion_runs")
