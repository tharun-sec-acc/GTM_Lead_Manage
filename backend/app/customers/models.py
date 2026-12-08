from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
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


class SupportTicket(Base):
    """Customer support ticket with SLA, priority, and CRM linkage."""

    __tablename__ = "customers_tickets"
    __table_args__ = (
        UniqueConstraint("organization_id", "ticket_number", name="uq_customers_ticket_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ticket_number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    lead_id: Mapped[str | None] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    contact_email: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    contact_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    product_affected: Mapped[str | None] = mapped_column(String(120), nullable=True)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="technical", server_default="technical", nullable=False)
    priority: Mapped[str] = mapped_column(String(32), default="medium", server_default="medium", nullable=False)  # low, medium, high, urgent
    status: Mapped[str] = mapped_column(String(32), default="open", server_default="open", nullable=False)  # open, pending, resolved, closed
    assigned_to_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    sla_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    csat_score: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1 to 5
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    messages: Mapped[list["TicketMessage"]] = relationship(
        "TicketMessage", back_populates="ticket", cascade="all, delete-orphan", order_by="TicketMessage.created_at"
    )


class TicketMessage(Base):
    """Conversation thread item inside a support ticket."""

    __tablename__ = "customers_ticket_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    ticket_id: Mapped[str] = mapped_column(
        ForeignKey("customers_tickets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_type: Mapped[str] = mapped_column(String(32), default="agent", nullable=False)  # agent, customer, ai
    sender_email: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_internal: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    ticket: Mapped["SupportTicket"] = relationship("SupportTicket", back_populates="messages")


class CustomerHealthRecord(Base):
    """Customer health radar, onboarding progress, and churn risk scoring."""

    __tablename__ = "customers_health_records"
    __table_args__ = (
        UniqueConstraint("organization_id", "lead_id", name="uq_customers_health_lead"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lead_id: Mapped[str] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    health_score: Mapped[int] = mapped_column(Integer, default=100, server_default="100", nullable=False)  # 0 to 100
    health_status: Mapped[str] = mapped_column(String(32), default="healthy", server_default="healthy", nullable=False)  # healthy, at_risk, critical
    churn_risk_score: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)  # 0 to 100
    onboarding_pct: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)  # 0 to 100
    nps_score: Mapped[int | None] = mapped_column(Integer, nullable=True)  # -100 to 100
    last_contact_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class OnboardingTask(Base):
    """Onboarding milestone checklist for newly acquired accounts."""

    __tablename__ = "customers_onboarding_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lead_id: Mapped[str] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", server_default="pending", nullable=False)  # pending, in_progress, completed
    sequence_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CustomerPortalSession(Base):
    """Secure customer portal authorization token for external client views."""

    __tablename__ = "customers_portal_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lead_id: Mapped[str] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    access_token: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    customer_email: Mapped[str] = mapped_column(String(160), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class KnowledgeArticle(Base):
    """Public help-centre and internal troubleshooting knowledge base article."""

    __tablename__ = "customers_knowledge_articles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    slug: Mapped[str] = mapped_column(String(220), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(80), default="general", server_default="general", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    visibility: Mapped[str] = mapped_column(String(20), default="public", server_default="public", nullable=False)  # public | internal
    is_published: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    view_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    helpful_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class SupportIncident(Base):
    """Major incident tracking and affected customer impact."""

    __tablename__ = "customers_incidents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="sev2", server_default="sev2", nullable=False)  # sev1 | sev2 | sev3
    status: Mapped[str] = mapped_column(String(30), default="investigating", server_default="investigating", nullable=False)  # investigating | identified | monitoring | resolved
    affected_customers_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProductFeedback(Base):
    """Customer feature requests, voting, and product roadmap tracking."""

    __tablename__ = "customers_product_feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lead_id: Mapped[str | None] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(80), default="feature", server_default="feature", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="under_review", server_default="under_review", nullable=False)  # under_review | planned | in_progress | shipped
    votes_count: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SupportSLAConfig(Base):
    """Tenant SLA rules with business hours and escalation targets."""

    __tablename__ = "customers_sla_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    priority: Mapped[str] = mapped_column(String(32), default="high", server_default="high", nullable=False)
    first_response_minutes: Mapped[int] = mapped_column(Integer, default=60, server_default="60", nullable=False)
    resolution_minutes: Mapped[int] = mapped_column(Integer, default=480, server_default="480", nullable=False)
    business_hours_only: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    escalation_target_role: Mapped[str] = mapped_column(String(40), default="manager", server_default="manager", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
