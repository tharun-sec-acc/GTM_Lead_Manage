"""Account Signals and Market Trigger Surveillance Models.

Enables 24/7 background surveillance across target accounts and closed-lost deals.
Monitors leadership changes, MCA/GST filings, RFQs, patent grants, and competitor triggers.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class GSTINRadarConfig(Base):
    """Configuration for autonomous GSTIN surveillance and product auto-reach."""

    __tablename__ = "gstin_radar_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    is_auto_reach_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_tone: Mapped[str] = mapped_column(String(40), default="consultative", nullable=False)  # executive, consultative, promotional, vernacular
    default_channel: Mapped[str] = mapped_column(String(40), default="all", nullable=False)  # sarvam_voice, whatsapp, email, all
    matched_product_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    target_states: Mapped[list] = mapped_column(JSON, default=list)
    min_fit_score: Mapped[int] = mapped_column(Integer, default=85, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now, nullable=False)


class AccountSignal(Base):
    """An autonomous market signal or trigger event detected for an account."""

    __tablename__ = "account_signals"
    __table_args__ = (
        Index("ix_signal_org_status", "organization_id", "status"),
        Index("ix_signal_org_type", "organization_id", "signal_type"),
        Index("ix_signal_detected_at", "detected_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lead_id: Mapped[str] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # leadership_change, rfq_filing, mca_gst_change, patent_grant, competitor_renewal, competitor_review, funding_round
    signal_type: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(120), nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    # new, actioned, dismissed, resurrected
    status: Mapped[str] = mapped_column(String(30), default="new", server_default="new", nullable=False)
    action_taken: Mapped[str | None] = mapped_column(String(120), nullable=True)
    metadata_payload: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now, nullable=False)


class SignalAlertRule(Base):
    """Configurable alert rule for high-priority buying signals."""

    __tablename__ = "signal_alert_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    signal_types: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    min_confidence: Mapped[float] = mapped_column(Float, default=0.6, server_default="0.6", nullable=False)
    notify_channel: Mapped[str] = mapped_column(String(30), default="in_app", server_default="in_app", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)
