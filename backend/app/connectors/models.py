"""Lead Source Connectors and Integration Framework Models.

Supports multi-tenant lead capture from B2B directories (IndiaMART, TradeIndia, JustDial),
advertising platforms (Meta Lead Ads, Google Ads), WhatsApp Business API, and Google Sheets.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


def generate_webhook_slug() -> str:
    return uuid4().hex


class LeadConnector(Base):
    """An external lead source connector configured for an organization."""

    __tablename__ = "lead_connectors"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_connector_org_name"),
        Index("ix_connector_org_type", "organization_id", "connector_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # indiamart, tradeindia, justdial, meta_ads, google_ads, whatsapp_cloud, google_sheets, webhook
    connector_type: Mapped[str] = mapped_column(String(40), nullable=False)
    # active, paused, error, configuring
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active", nullable=False)
    webhook_slug: Mapped[str] = mapped_column(
        String(64), unique=True, default=generate_webhook_slug, nullable=False, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)

    # API keys, access tokens, sheet IDs, or webhook secrets
    credentials: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    # Mapping of incoming payload fields to Lead/Contact attributes
    field_mappings: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    # realtime, hourly, daily, manual
    sync_schedule: Mapped[str] = mapped_column(String(30), default="realtime", server_default="realtime", nullable=False)

    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    leads_captured_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class WebhookDeliveryLog(Base):
    """Immutable audit and telemetry log for incoming and outgoing webhook events."""

    __tablename__ = "webhook_delivery_logs"
    __table_args__ = (
        Index("ix_wh_log_connector", "connector_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    connector_id: Mapped[str | None] = mapped_column(
        ForeignKey("lead_connectors.id", ondelete="SET NULL"), nullable=True, index=True
    )
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    payload_preview: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    response_status: Mapped[int] = mapped_column(Integer, default=200, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=45, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="delivered", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)

