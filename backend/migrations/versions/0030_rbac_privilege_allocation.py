"""add permissions and data_scope to organization_members for central rbac

Revision ID: 0030_rbac_privilege_allocation
Revises: 0029_signals_deal_rooms_and_renewals
Create Date: 2026-11-27 11:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0030_rbac_privilege_allocation'
down_revision: Union[str, Sequence[str], None] = '0029_signals_deal_rooms_and_renewals'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'organization_members',
        sa.Column('permissions', sa.JSON(), server_default='{}', nullable=False)
    )
    op.add_column(
        'organization_members',
        sa.Column('data_scope', sa.String(length=50), server_default='org_wide', nullable=False)
    )


def downgrade() -> None:
    op.drop_column('organization_members', 'data_scope')
    op.drop_column('organization_members', 'permissions')
