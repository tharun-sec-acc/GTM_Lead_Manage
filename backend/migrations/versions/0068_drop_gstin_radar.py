"""Drop GSTIN radar config table (feature removed)

Revision ID: 0068_drop_gstin_radar
Revises: 0067_user_notification_cursors
Create Date: 2024-12-24 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0068_drop_gstin_radar'
down_revision: Union[str, None] = '0067_user_notification_cursors'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_table('gstin_radar_configs')


def downgrade() -> None:
    op.create_table(
        'gstin_radar_configs',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organization_id', sa.String(length=36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False, unique=True, index=True),
        sa.Column('is_auto_reach_enabled', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('default_tone', sa.String(length=40), server_default='consultative', nullable=False),
        sa.Column('default_channel', sa.String(length=40), server_default='all', nullable=False),
        sa.Column('matched_product_id', sa.String(length=36), nullable=True),
        sa.Column('target_states', sa.JSON(), server_default='[]', nullable=False),
        sa.Column('min_fit_score', sa.Integer(), server_default='85', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
