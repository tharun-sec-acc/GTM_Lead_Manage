"""landing_pages

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0042'
down_revision: Union[str, Sequence[str], None] = '0041'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('landing_pages',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('slug', sa.String(length=120), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='draft', nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('sections', sa.JSON(), server_default='[]', nullable=False),
    sa.Column('seo_title', sa.String(length=200), nullable=True),
    sa.Column('seo_description', sa.String(length=500), nullable=True),
    sa.Column('theme', sa.JSON(), server_default='{}', nullable=False),
    sa.Column('form_id', sa.String(length=36), nullable=True),
    sa.Column('requires_consent', sa.Boolean(), server_default=sa.true(), nullable=False),
    sa.Column('success_message', sa.String(length=300), nullable=True),
    sa.Column('redirect_url', sa.String(length=500), nullable=True),
    sa.Column('view_count', sa.Integer(), server_default='0', nullable=False),
    sa.Column('submission_count', sa.Integer(), server_default='0', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['form_id'], ['lead_capture_forms.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('slug', name='uq_landing_page_slug')
    )
    op.create_index(op.f('ix_landing_pages_organization_id'), 'landing_pages', ['organization_id'], unique=False)
    op.create_index(op.f('ix_landing_pages_slug'), 'landing_pages', ['slug'], unique=False)
    op.create_index(op.f('ix_landing_pages_form_id'), 'landing_pages', ['form_id'], unique=False)
    op.create_index('ix_landing_pages_org_status', 'landing_pages', ['organization_id', 'status'], unique=False)
    op.create_table('landing_page_events',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('page_id', sa.String(length=36), nullable=False),
    sa.Column('event_type', sa.String(length=20), nullable=False),
    sa.Column('label', sa.String(length=300), nullable=True),
    sa.Column('utm', sa.JSON(), server_default='{}', nullable=False),
    sa.Column('referrer', sa.String(length=2000), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['page_id'], ['landing_pages.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_landing_page_events_organization_id'), 'landing_page_events', ['organization_id'], unique=False)
    op.create_index(op.f('ix_landing_page_events_page_id'), 'landing_page_events', ['page_id'], unique=False)
    op.create_index('ix_landing_events_page_type', 'landing_page_events', ['page_id', 'event_type'], unique=False)
    op.create_index('ix_landing_events_org_created', 'landing_page_events', ['organization_id', 'created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_landing_events_org_created', table_name='landing_page_events')
    op.drop_index('ix_landing_events_page_type', table_name='landing_page_events')
    op.drop_index(op.f('ix_landing_page_events_page_id'), table_name='landing_page_events')
    op.drop_index(op.f('ix_landing_page_events_organization_id'), table_name='landing_page_events')
    op.drop_table('landing_page_events')
    op.drop_index('ix_landing_pages_org_status', table_name='landing_pages')
    op.drop_index(op.f('ix_landing_pages_form_id'), table_name='landing_pages')
    op.drop_index(op.f('ix_landing_pages_slug'), table_name='landing_pages')
    op.drop_index(op.f('ix_landing_pages_organization_id'), table_name='landing_pages')
    op.drop_table('landing_pages')
