"""User notification read cursors

Revision ID: 0067_user_notification_cursors
Revises: 0066_enhanced_analytics
Create Date: 2024-12-23 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0067_user_notification_cursors'
down_revision: Union[str, None] = '0066_enhanced_analytics'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'user_notification_cursors',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('category', sa.String(length=40), nullable=False),
        sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'organization_id', 'category', name='uq_notification_cursor'),
    )
    op.create_index(op.f('ix_user_notification_cursors_user_id'), 'user_notification_cursors', ['user_id'], unique=False)
    op.create_index(op.f('ix_user_notification_cursors_organization_id'), 'user_notification_cursors', ['organization_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_user_notification_cursors_organization_id'), table_name='user_notification_cursors')
    op.drop_index(op.f('ix_user_notification_cursors_user_id'), table_name='user_notification_cursors')
    op.drop_table('user_notification_cursors')
