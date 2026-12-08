"""Attach source documents to tenant products.

Products are defined by the workspace. Supporting material (datasheets,
capability decks, specifications) lives with the product so the outreach and
opportunity engines can use it.

Revision ID: 0035_product_documents
Revises: 0034_remove_seeded_catalogue
"""

from alembic import op
import sqlalchemy as sa

revision = "0035_product_documents"
down_revision = "0034_remove_seeded_catalogue"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "product_documents",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "product_id",
            sa.String(length=36),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=127), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_product_documents_organization_id", "product_documents", ["organization_id"]
    )
    op.create_index(
        "ix_product_documents_product_id", "product_documents", ["product_id"]
    )


def downgrade():
    op.drop_index("ix_product_documents_product_id", table_name="product_documents")
    op.drop_index("ix_product_documents_organization_id", table_name="product_documents")
    op.drop_table("product_documents")
