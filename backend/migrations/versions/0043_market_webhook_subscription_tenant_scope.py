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
    with op.batch_alter_table('market_webhook_subscriptions') as batch_op:
        batch_op.add_column(sa.Column('organization_id', sa.String(length=36), nullable=True))
        batch_op.create_index('ix_market_webhook_subscriptions_organization_id', ['organization_id'])
        batch_op.create_foreign_key(
            'fk_market_webhook_subscriptions_organization_id',
            'organizations',
            ['organization_id'], ['id'],
            ondelete='CASCADE',
        )


def downgrade() -> None:
    with op.batch_alter_table('market_webhook_subscriptions') as batch_op:
        batch_op.drop_constraint('fk_market_webhook_subscriptions_organization_id', type_='foreignkey')
        batch_op.drop_index('ix_market_webhook_subscriptions_organization_id')
        batch_op.drop_column('organization_id')
