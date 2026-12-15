"""Customer-context persistence models (migration 0051)."""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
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


IDENTITY_CHANNELS = ("email", "whatsapp", "sms", "messenger", "instagram",
                     "web_chat", "voice", "linkedin")
IDENTITY_STATUS = ("unresolved", "linked", "ambiguous", "merged")
FACT_STATUS = ("ai_inferred", "human_confirmed", "disputed", "superseded")


class CommunicationIdentity(Base):
    """One channel address → optional CRM link, per organization.

    ``address`` is normalized: E.164 for phone channels, lowercase for
    email, raw provider id for messaging surfaces.
    """

    __tablename__ = "communication_identities"
    __table_args__ = (
        UniqueConstraint("organization_id", "channel", "address",
                         name="uq_comm_identity_address"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(20), nullable=False)
    address: Mapped[str] = mapped_column(String(320), nullable=False)
    lead_id: Mapped[str | None] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True)
    contact_id: Mapped[str | None] = mapped_column(
        ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default="unresolved", server_default="unresolved",
        nullable=False)
    verified: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    provenance: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)
    first_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=now, nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=now, onupdate=now, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=now, nullable=True)


class CustomerFact(Base):
    """Structured customer knowledge with provenance.

    AI-extracted facts are ``ai_inferred`` until a human confirms them;
    confirmed facts are never silently overwritten — contradictions set the
    old row ``superseded`` and keep both for audit.
    """

    __tablename__ = "customer_facts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False, index=True)
    lead_id: Mapped[str | None] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"), nullable=True, index=True)
    contact_id: Mapped[str | None] = mapped_column(
        ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True)
    fact_type: Mapped[str] = mapped_column(String(60), nullable=False)
    # requirement, objection, commitment, budget, timeline, preference,
    # competitor, question, promise_us, promise_them, next_action, other
    fact_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # conversation_message, call_record, activity, manual, ai_briefing
    source_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default="ai_inferred", server_default="ai_inferred",
        nullable=False)
    confirmed_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    superseded_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=now, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=now, onupdate=now, nullable=True)


class CustomerBriefing(Base):
    """Versioned, cached AI/deterministic customer briefing."""

    __tablename__ = "customer_briefings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False, index=True)
    lead_id: Mapped[str] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(nullable=False, default=1)
    content: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)
    source_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    generated_by: Mapped[str] = mapped_column(
        String(20), default="deterministic", server_default="deterministic",
        nullable=False)  # deterministic | ai
    status: Mapped[str] = mapped_column(
        String(20), default="ready", server_default="ready", nullable=False)
    # ready | generating | failed
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=now, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=now, nullable=True)


class IdentityMergeAudit(Base):
    """Append-only audit of identity link/merge/unmerge operations."""

    __tablename__ = "identity_merge_audit"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False, index=True)
    identity_id: Mapped[str] = mapped_column(String(36), nullable=False)
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    # linked, unlinked, merged, unmerged, verified
    actor_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    detail: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=now, nullable=True)
