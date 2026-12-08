"""Add Studio templates, PulseBot flows, Document OCR, and Tenant BYO credentials.

Revision ID: 0031_studio_bots_and_advanced_os
Revises: 0030_rbac_privilege_allocation
Create Date: 2026-11-27 12:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0031_studio_bots_and_advanced_os'
down_revision: Union[str, Sequence[str], None] = '0030_rbac_privilege_allocation'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. WhatsApp Templates
    op.create_table(
        'whatsapp_templates',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organization_id', sa.String(length=36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('name', sa.String(length=150), nullable=False),
        sa.Column('category', sa.String(length=50), server_default='MARKETING', nullable=False),
        sa.Column('language', sa.String(length=20), server_default='en_US', nullable=False),
        sa.Column('header_type', sa.String(length=20), server_default='NONE', nullable=False),
        sa.Column('header_content', sa.Text(), nullable=True),
        sa.Column('body_text', sa.Text(), nullable=False),
        sa.Column('footer_text', sa.String(length=255), nullable=True),
        sa.Column('buttons', sa.JSON(), server_default='[]', nullable=False),
        sa.Column('meta_status', sa.String(length=30), server_default='draft', nullable=False),
        sa.Column('meta_template_id', sa.String(length=100), nullable=True),
        sa.Column('quality_rating', sa.String(length=30), server_default='GREEN', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('organization_id', 'name', name='uq_whatsapp_template_name'),
    )

    # 2. Custom Visual Email Templates
    op.create_table(
        'custom_email_templates',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organization_id', sa.String(length=36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('subject', sa.String(length=500), nullable=False),
        sa.Column('preheader', sa.String(length=300), nullable=True),
        sa.Column('category', sa.String(length=50), server_default='outreach', nullable=False),
        sa.Column('blocks', sa.JSON(), server_default='[]', nullable=False),
        sa.Column('html_content', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )

    # 3. PulseBot Flow Engine (Chatbots)
    op.create_table(
        'pulsebot_flows',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organization_id', sa.String(length=36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('trigger_keyword', sa.String(length=100), nullable=False),
        sa.Column('trigger_type', sa.String(length=50), server_default='keyword', nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('nodes', sa.JSON(), server_default='[]', nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('total_conversations', sa.Integer(), server_default='0', nullable=False),
        sa.Column('resolved_by_bot', sa.Integer(), server_default='0', nullable=False),
        sa.Column('transferred_to_human', sa.Integer(), server_default='0', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )

    # 4. Lead Document OCR & Financials
    op.create_table(
        'lead_documents_ocr',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organization_id', sa.String(length=36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('lead_id', sa.String(length=36), sa.ForeignKey('leads.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('filename', sa.String(length=255), nullable=False),
        sa.Column('document_type', sa.String(length=50), server_default='invoice', nullable=False),
        sa.Column('raw_text', sa.Text(), nullable=True),
        sa.Column('extracted_data', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('ocr_confidence', sa.Float(), server_default='0.95', nullable=False),
        sa.Column('status', sa.String(length=30), server_default='processed', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )

    # 5. Tenant Integration BYO Credentials
    op.create_table(
        'tenant_integration_credentials',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organization_id', sa.String(length=36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('provider', sa.String(length=50), nullable=False),
        sa.Column('credentials_encrypted', sa.LargeBinary(), nullable=True),
        sa.Column('settings_json', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('last_tested_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('organization_id', 'provider', name='uq_tenant_provider_credentials'),
    )

    # 6. ClickUp-Style Project Task Comments / Chat
    op.create_table(
        'delivery_task_comments',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('task_id', sa.String(length=36), sa.ForeignKey('delivery_tasks.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('author_id', sa.String(length=36), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('author_name', sa.String(length=120), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('attachments', sa.JSON(), server_default='[]', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('delivery_task_comments')
    op.drop_table('tenant_integration_credentials')
    op.drop_table('lead_documents_ocr')
    op.drop_table('pulsebot_flows')
    op.drop_table('custom_email_templates')
    op.drop_table('whatsapp_templates')
