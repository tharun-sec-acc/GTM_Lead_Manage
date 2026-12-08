"""Customer Data Platform (CDP) and Behavioral Event Ingestion Models.

Captures append-only, tenant-isolated behavioral events (page views, form submits,
email clicks, demo requests, deal conversions) with idempotency and correlation tracking.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class CustomerEvent(Base):
    """An immutable behavioral event captured across marketing, sales, web, or product activity."""

    __tablename__ = "customer_events"
    __table_args__ = (
        Index("ix_cust_event_org_time", "organization_id", "event_time"),
        Index("ix_cust_event_org_name", "organization_id", "event_name"),
        Index("ix_cust_event_org_idempotency", "organization_id", "idempotency_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)

    actor_type: Mapped[str] = mapped_column(String(30), default="contact", server_default="contact")
    actor_id: Mapped[str | None] = mapped_column(String(320), nullable=True, index=True)

    lead_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    contact_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    campaign_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    workflow_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("automation_workflows.id", ondelete="SET NULL"), nullable=True, index=True
    )

    source: Mapped[str] = mapped_column(String(60), default="api", server_default="api")
    properties: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    correlation_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
