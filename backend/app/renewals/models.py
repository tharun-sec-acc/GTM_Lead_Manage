"""Automated Renewals Pipeline, Expansion Triggers, and QBR Generator Models.

Supports 90/60/30-day renewal tracking, upsell triggers (seat saturation, high health score),
and automated executive Quarterly Business Review (QBR) outlines.
"""
from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class RenewalContract(Base):
    """An active customer contract in the automated renewal and expansion pipeline."""

    __tablename__ = "renewal_contracts"
    __table_args__ = (
        Index("ix_renewal_org_stage", "organization_id", "renewal_stage"),
        Index("ix_renewal_date", "renewal_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lead_id: Mapped[str] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contract_name: Mapped[str] = mapped_column(String(200), nullable=False)
    annual_value_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", server_default="INR", nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    renewal_date: Mapped[date] = mapped_column(Date, nullable=False)
    # 90_days, 60_days, 30_days, renewed, churn_risk, lost
    renewal_stage: Mapped[str] = mapped_column(String(30), default="90_days", server_default="90_days", nullable=False)
    health_score: Mapped[float] = mapped_column(Float, default=85.0, nullable=False)
    expansion_potential_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expansion_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_qbr_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    metadata_payload: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now, nullable=False)


class SuccessPlanObjective(Base):
    """Customer success plan goal, target metric, and progress tracking."""

    __tablename__ = "renewal_success_objectives"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lead_id: Mapped[str] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contract_id: Mapped[str | None] = mapped_column(
        ForeignKey("renewal_contracts.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    target_metric: Mapped[str | None] = mapped_column(String(120), nullable=True)
    current_value: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="on_track", server_default="on_track", nullable=False)  # on_track | at_risk | achieved
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)


class CustomerCheckIn(Base):
    """Automated or manual customer success check-in log."""

    __tablename__ = "renewal_customer_checkins"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lead_id: Mapped[str] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contract_id: Mapped[str | None] = mapped_column(
        ForeignKey("renewal_contracts.id", ondelete="SET NULL"), nullable=True
    )
    check_in_type: Mapped[str] = mapped_column(String(20), default="manual", server_default="manual", nullable=False)  # manual | automated
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    sentiment: Mapped[str] = mapped_column(String(20), default="positive", server_default="positive", nullable=False)  # positive | neutral | at_risk
    created_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)
