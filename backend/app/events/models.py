"""Customer Data Platform (CDP) and Behavioral Event Ingestion Models.

Captures append-only, tenant-isolated behavioral events (page views, form submits,
email clicks, demo requests, deal conversions) with idempotency and correlation tracking.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, event, text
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
        Index("ix_event_ingestion_cursor", "organization_id", "created_at", "id"),
        Index("ix_cust_event_org_time", "organization_id", "event_time"),
        Index("ix_cust_event_org_name", "organization_id", "event_name"),
        Index("uq_event_request", "organization_id", "idempotency_key", unique=True,
              postgresql_where=text("idempotency_key <> ''"), sqlite_where=text("idempotency_key <> ''")),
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


class WorkflowDelivery(Base):
    """Single-consumer outbox. The event is immutable and holds the payload."""
    __tablename__ = "workflow_deliveries"
    __table_args__ = (Index("ix_delivery_due", "status", "due_at"),)

    event_id: Mapped[str] = mapped_column(ForeignKey("customer_events.id", ondelete="CASCADE"), primary_key=True)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    version: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    attempts: Mapped[int] = mapped_column(default=0)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    lease: Mapped[str | None] = mapped_column(String(36))
    last_error: Mapped[str | None] = mapped_column(String(120))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


@event.listens_for(CustomerEvent, "after_insert")
def _enqueue_workflows(mapper, connection, target):
    if target.lead_id and target.source != "simulator":
        connection.execute(WorkflowDelivery.__table__.insert().values(
            event_id=target.id, organization_id=target.organization_id,
        ))
