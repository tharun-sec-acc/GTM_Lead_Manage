"""market_webhook_subscriptions tenant scoping

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0043'
down_revision: Union[str, Sequence[str], None] = '0042'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('market_webhook_subscriptions', sa.Column('organization_id', sa.String(length=36), nullable=True))
    op.create_index(op.f('ix_market_webhook_subscriptions_organization_id'), 'market_webhook_subscriptions', ['organization_id'], unique=False)
    op.create_foreign_key(
        'fk_market_webhook_subscriptions_organization_id',
        'market_webhook_subscriptions',
        'organizations',
        ['organization_id'], ['id'],
        ondelete='CASCADE',
    )


def downgrade() -> None:
    op.drop_constraint('fk_market_webhook_subscriptions_organization_id', 'market_webhook_subscriptions', type_='foreignkey')
    op.drop_index(op.f('ix_market_webhook_subscriptions_organization_id'), table_name='market_webhook_subscriptions')
    op.drop_column('market_webhook_subscriptions', 'organization_id')
