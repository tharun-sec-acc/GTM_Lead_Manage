"""Enhanced domain event envelope and delivery system.

This module extends the existing CustomerEvent system with a more comprehensive
event envelope that includes additional metadata for better observability,
tracing, and debugging.
"""

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4

from pydantic import BaseModel, Field
from sqlalchemy import Column, DateTime, ForeignKey, Index, String, Text, event, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class DomainEventEnvelope(BaseModel):
    """Standardized domain event envelope for cross-module communication."""
    
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: str = Field(..., description="Domain event type (e.g., 'lead.created', 'deal.won')")
    event_version: int = Field(default=1, description="Schema version for backward compatibility")
    organization_id: str = Field(..., description="Tenant/organization ID")
    aggregate_type: str = Field(..., description="Type of aggregate (e.g., 'lead', 'opportunity', 'invoice')")
    aggregate_id: str = Field(..., description="ID of the aggregate root")
    aggregate_version: int = Field(default=1, description="Version of the aggregate for ordering")
    actor_id: Optional[str] = Field(None, description="User or service that triggered the event")
    actor_type: str = Field(default="user", description="Type of actor (user, service, system)")
    correlation_id: Optional[str] = Field(None, description="Correlation ID for tracing")
    causation_id: Optional[str] = Field(None, description="ID of the event/command that caused this event")
    occurred_at: datetime = Field(default_factory=now, description="When the event occurred")
    payload: dict[str, Any] = Field(default_factory=dict, description="Event-specific data")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Additional metadata")


class DomainEventDelivery(Base):
    """Transactional outbox for domain events with enhanced delivery tracking."""
    
    __tablename__ = "domain_event_deliveries"
    __table_args__ = (
        Index("ix_domain_event_due", "status", "due_at"),
        Index("ix_domain_event_org_type", "organization_id", "event_type"),
        Index("ix_domain_event_aggregate", "aggregate_type", "aggregate_id"),
    )
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    event_version: Mapped[int] = mapped_column(default=1)
    aggregate_type: Mapped[str] = mapped_column(String(50), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(36), nullable=False)
    aggregate_version: Mapped[int] = mapped_column(default=1)
    
    # Event payload and metadata
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    metadata: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    
    # Delivery tracking
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    attempts: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int] = mapped_column(default=8)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    lease: Mapped[str | None] = mapped_column(String(36))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    
    # Timing
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    
    # Correlation and causation
    correlation_id: Mapped[str | None] = mapped_column(String(120), index=True)
    causation_id: Mapped[str | None] = mapped_column(String(36))


class DomainEventConsumer(Base):
    """Tracks consumer processing state for idempotency and observability."""
    
    __tablename__ = "domain_event_consumers"
    __table_args__ = (
        Index("ix_event_consumer_lookup", "event_id", "consumer_name"),
    )
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("domain_event_deliveries.event_id", ondelete="CASCADE"), nullable=False
    )
    consumer_name: Mapped[str] = mapped_column(String(100), nullable=False)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    
    # Processing state
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)
    retry_count: Mapped[int] = mapped_column(default=0)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


def publish_domain_event(session, envelope: DomainEventEnvelope) -> DomainEventDelivery:
    """Publish a domain event to the transactional outbox.
    
    This function should be called within the same transaction as the business
    mutation to ensure atomicity.
    """
    from app.tenancy import bind_tenant
    
    # Bind tenant context if not already bound
    if "tenant_id" not in session.info:
        bind_tenant(session, envelope.organization_id)
    
    delivery = DomainEventDelivery(
        event_id=envelope.event_id,
        organization_id=envelope.organization_id,
        event_type=envelope.event_type,
        event_version=envelope.event_version,
        aggregate_type=envelope.aggregate_type,
        aggregate_id=envelope.aggregate_id,
        aggregate_version=envelope.aggregate_version,
        payload=envelope.payload,
        metadata=envelope.metadata,
        correlation_id=envelope.correlation_id,
        causation_id=envelope.causation_id,
    )
    
    session.add(delivery)
    session.flush()
    
    return delivery


def record_event_consumption(
    session,
    event_id: str,
    consumer_name: str,
    organization_id: str,
    status: str = "processed",
    error_message: str | None = None,
) -> DomainEventConsumer:
    """Record consumer processing state for idempotency tracking."""
    
    # Check if already processed (idempotency)
    existing = session.scalar(
        select(DomainEventConsumer).where(
            DomainEventConsumer.event_id == event_id,
            DomainEventConsumer.consumer_name == consumer_name,
        )
    )
    
    if existing:
        if existing.status == "processed":
            return existing  # Already processed, return existing record
        # Update existing record
        existing.status = status
        existing.processed_at = now() if status == "processed" else None
        existing.error_message = error_message
        existing.retry_count += 1
        existing.updated_at = now()
        return existing
    
    # Create new consumer record
    consumer = DomainEventConsumer(
        event_id=event_id,
        consumer_name=consumer_name,
        organization_id=organization_id,
        status=status,
        processed_at=now() if status == "processed" else None,
        error_message=error_message,
    )
    
    session.add(consumer)
    session.flush()
    
    return consumer
