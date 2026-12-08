"""Deal Rooms, Mutual Action Plans (MAPs), and Buyer Engagement Telemetry Models.

Provides interactive digital sales rooms with collaborative buyer/seller milestones,
e-signatures, proposal document inspection, and dwell-time tracking.
"""
from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


def generate_deal_room_slug() -> str:
    return f"room-{uuid4().hex[:12]}"


class DealRoom(Base):
    """An interactive Digital Sales Room for an opportunity and proposal."""

    __tablename__ = "deal_rooms"
    __table_args__ = (
        Index("ix_deal_room_org_status", "organization_id", "status"),
        Index("ix_deal_room_slug", "slug", unique=True),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    opportunity_id: Mapped[str | None] = mapped_column(
        ForeignKey("crm_opportunities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    lead_id: Mapped[str] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    slug: Mapped[str] = mapped_column(String(64), unique=True, default=generate_deal_room_slug, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    target_go_live_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # draft, active, in_review, signed, completed
    status: Mapped[str] = mapped_column(String(30), default="active", server_default="active", nullable=False)
    # pending, signed, rejected
    e_signature_status: Mapped[str] = mapped_column(String(30), default="pending", server_default="pending", nullable=False)
    signer_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    signer_email: Mapped[str | None] = mapped_column(String(150), nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    contract_value_cents: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", server_default="INR", nullable=False)
    welcome_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    proposal_document_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    custom_terms: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now, nullable=False)

    milestones: Mapped[list["DealRoomMilestone"]] = relationship(
        "DealRoomMilestone",
        back_populates="deal_room",
        cascade="all, delete-orphan",
        order_by="DealRoomMilestone.sort_order",
    )
    telemetry: Mapped[list["DealRoomTelemetry"]] = relationship(
        "DealRoomTelemetry",
        back_populates="deal_room",
        cascade="all, delete-orphan",
        order_by="DealRoomTelemetry.created_at.desc()",
    )


class DealRoomMilestone(Base):
    """A milestone in the Mutual Action Plan (MAP)."""

    __tablename__ = "deal_room_milestones"
    __table_args__ = (
        Index("ix_map_milestone_room", "deal_room_id", "sort_order"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    deal_room_id: Mapped[str] = mapped_column(
        ForeignKey("deal_rooms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # buyer, seller, shared
    owner_type: Mapped[str] = mapped_column(String(20), default="seller", nullable=False)
    owner_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)

    deal_room: Mapped["DealRoom"] = relationship("DealRoom", back_populates="milestones")


class DealRoomTelemetry(Base):
    """Tracks buyer engagement: dwell time on pricing, document downloads, forwards."""

    __tablename__ = "deal_room_telemetry"
    __table_args__ = (
        Index("ix_telemetry_room_event", "deal_room_id", "event_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    deal_room_id: Mapped[str] = mapped_column(
        ForeignKey("deal_rooms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    stakeholder_email: Mapped[str | None] = mapped_column(String(150), nullable=True)
    # view, pricing_view, legal_view, download, forward, signature_attempt
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    dwell_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    page_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)

    deal_room: Mapped["DealRoom"] = relationship("DealRoom", back_populates="telemetry")
