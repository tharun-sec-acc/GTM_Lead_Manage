"""Data models for OmniBot & Template Studio, Document OCR, and Tenant Integrations."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class WhatsAppTemplate(Base):
    """Meta Cloud API approved WhatsApp message template."""

    __tablename__ = "whatsapp_templates"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_whatsapp_template_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="MARKETING", server_default="MARKETING", nullable=False)  # MARKETING, UTILITY, AUTHENTICATION
    language: Mapped[str] = mapped_column(String(20), default="en_US", server_default="en_US", nullable=False)
    header_type: Mapped[str] = mapped_column(String(20), default="NONE", server_default="NONE", nullable=False)  # NONE, TEXT, IMAGE, DOCUMENT, VIDEO
    header_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    footer_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    buttons: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    meta_status: Mapped[str] = mapped_column(String(30), default="draft", server_default="draft", nullable=False)  # draft, approved, in_review, rejected
    meta_template_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    quality_rating: Mapped[str] = mapped_column(String(30), default="GREEN", server_default="GREEN", nullable=False)  # GREEN, YELLOW, RED, UNKNOWN
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    @property
    def linked_to_meta(self) -> bool:
        return bool(self.meta_template_id and self.meta_template_id.isascii() and self.meta_template_id.isdecimal())


class CustomEmailTemplate(Base):
    """Visual drag & drop custom email template with block hierarchy."""

    __tablename__ = "custom_email_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    subject: Mapped[str] = mapped_column(String(500), nullable=False)
    preheader: Mapped[str | None] = mapped_column(String(300), nullable=True)
    category: Mapped[str] = mapped_column(String(50), default="outreach", server_default="outreach", nullable=False)
    blocks: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    html_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class PulseBotFlow(Base):
    """Conversational bot flow graph (alternative to NotBot) with state transitions & lead captures."""

    __tablename__ = "pulsebot_flows"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    trigger_keyword: Mapped[str] = mapped_column(String(100), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(50), default="keyword", server_default="keyword", nullable=False)  # keyword, new_lead, button_click, gstin_alert
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    nodes: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    total_conversations: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    resolved_by_bot: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    transferred_to_human: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class LeadDocumentOCR(Base):
    """OCR extracted document and invoice record for an SME lead."""

    __tablename__ = "lead_documents_ocr"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lead_id: Mapped[str] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    document_type: Mapped[str] = mapped_column(String(50), default="invoice", server_default="invoice", nullable=False)  # invoice, ledger, gst_certificate, purchase_order
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    extracted_data: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    ocr_confidence: Mapped[float] = mapped_column(Float, default=0.95, server_default="0.95", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="processed", server_default="processed", nullable=False)  # processed, failed, pending
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class TenantIntegrationCredential(Base):
    """Encrypted tenant-specific integration secrets for multi-tenant BYO credentials."""

    __tablename__ = "tenant_integration_credentials"
    __table_args__ = (
        UniqueConstraint("organization_id", "provider", name="uq_tenant_provider_credentials"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)  # razorpay, sarvam_ai, apollo, meta_ads, google_ads, whatsapp
    credentials_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    settings_json: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class DeliveryTaskComment(Base):
    """ClickUp-style real-time task comment thread."""

    __tablename__ = "delivery_task_comments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    task_id: Mapped[str] = mapped_column(
        ForeignKey("delivery_tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    author_name: Mapped[str] = mapped_column(String(120), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    attachments: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
