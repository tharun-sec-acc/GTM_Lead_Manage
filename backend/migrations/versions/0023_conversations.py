"""Add omnichannel inbox: conversation_accounts, channel_consent, conversations, conversation_messages

Revision ID: 0023_conversations
Revises: 0022_advertising_lead_capture
Create Date: 2026-11-24 20:00:00.000000

Additive only: four new tables for omnichannel inbox.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0023_conversations'
down_revision = '0022_advertising_lead_capture'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'conversation_accounts',
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('organization_id', sa.String(length=36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('channel', sa.String(length=20), nullable=False),
        sa.Column('provider', sa.String(length=40), nullable=False),
        sa.Column('display_name', sa.String(length=200), nullable=True),
        sa.Column('sender_id', sa.String(length=120), nullable=True),
        sa.Column('status', sa.String(length=30), server_default='connected', nullable=False),
        sa.Column('credentials_encrypted', sa.LargeBinary(), nullable=True),
        sa.Column('config', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('organization_id', 'channel', 'sender_id', name='uq_conversation_account_sender'),
    )
    op.create_index('ix_conversation_accounts_organization_id', 'conversation_accounts', ['organization_id'])

    op.create_table(
        'channel_consent',
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('organization_id', sa.String(length=36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('channel', sa.String(length=20), nullable=False),
        sa.Column('address', sa.String(length=320), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('source', sa.String(length=60), nullable=True),
        sa.Column('lead_id', sa.String(length=36), sa.ForeignKey('leads.id', ondelete='SET NULL'), nullable=True),
        sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('organization_id', 'channel', 'address', name='uq_channel_consent'),
    )
    op.create_index('ix_channel_consent_organization_id', 'channel_consent', ['organization_id'])

    op.create_table(
        'conversations',
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('organization_id', sa.String(length=36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('channel', sa.String(length=20), nullable=False),
        sa.Column('subject', sa.String(length=300), nullable=True),
        sa.Column('lead_id', sa.String(length=36), sa.ForeignKey('leads.id', ondelete='SET NULL'), nullable=True),
        sa.Column('contact_id', sa.String(length=36), sa.ForeignKey('contacts.id', ondelete='SET NULL'), nullable=True),
        sa.Column('assignee_id', sa.String(length=36), nullable=True),
        sa.Column('team', sa.String(length=120), nullable=True),
        sa.Column('status', sa.String(length=20), server_default='open', nullable=False),
        sa.Column('priority', sa.String(length=20), server_default='normal', nullable=False),
        sa.Column('tags', sa.JSON(), server_default='[]', nullable=False),
        sa.Column('unread_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('external_thread_id', sa.String(length=200), nullable=True),
        sa.Column('channel_account_id', sa.String(length=36), sa.ForeignKey('conversation_accounts.id', ondelete='SET NULL'), nullable=True),
        sa.Column('first_response_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_message_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('organization_id', 'channel', 'external_thread_id', name='uq_conversation_thread'),
    )
    op.create_index('ix_conversations_organization_id', 'conversations', ['organization_id'])
    op.create_index('ix_conversations_lead_id', 'conversations', ['lead_id'])
    op.create_index('ix_conversations_contact_id', 'conversations', ['contact_id'])
    op.create_index('ix_conversations_assignee_id', 'conversations', ['assignee_id'])

    op.create_table(
        'conversation_messages',
        sa.Column('id', sa.String(length=36), primary_key=True, nullable=False),
        sa.Column('organization_id', sa.String(length=36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('conversation_id', sa.String(length=36), sa.ForeignKey('conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('direction', sa.String(length=12), nullable=False),
        sa.Column('channel', sa.String(length=20), nullable=False),
        sa.Column('author_user_id', sa.String(length=36), nullable=True),
        sa.Column('subject', sa.String(length=300), nullable=True),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=20), server_default='received', nullable=False),
        sa.Column('external_id', sa.String(length=200), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('provider_payload', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('conversation_id', 'external_id', name='uq_conversation_external_message'),
    )
    op.create_index('ix_conversation_messages_organization_id', 'conversation_messages', ['organization_id'])
    op.create_index('ix_conversation_messages_conversation_id', 'conversation_messages', ['conversation_id'])


def downgrade():
    op.drop_index('ix_conversation_messages_conversation_id', table_name='conversation_messages')
    op.drop_index('ix_conversation_messages_organization_id', table_name='conversation_messages')
    op.drop_table('conversation_messages')

    op.drop_index('ix_conversations_assignee_id', table_name='conversations')
    op.drop_index('ix_conversations_contact_id', table_name='conversations')
    op.drop_index('ix_conversations_lead_id', table_name='conversations')
    op.drop_index('ix_conversations_organization_id', table_name='conversations')
    op.drop_table('conversations')

    op.drop_index('ix_channel_consent_organization_id', table_name='channel_consent')
    op.drop_table('channel_consent')

    op.drop_index('ix_conversation_accounts_organization_id', table_name='conversation_accounts')
    op.drop_table('conversation_accounts')
