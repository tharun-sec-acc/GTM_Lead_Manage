"""Prospecting & Business Intelligence persistence models: Saved Searches, Lead Lists, Enrichment History, Account Monitors."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, String, Text, true
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class ProspectSavedSearch(Base):
    """Saved prospecting search query & filter configuration."""

    __tablename__ = "prospecting_saved_searches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), default="apollo", server_default="apollo", nullable=False)
    query_params: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)


class ProspectLeadList(Base):
    """Curated lead list for outbound campaigns and territory routing."""

    __tablename__ = "prospecting_lead_lists"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    lead_ids: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)


class EnrichmentHistory(Base):
    """Source-tracked enrichment log distinguishing verified vs inferred data."""

    __tablename__ = "prospecting_enrichment_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lead_id: Mapped[str] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_name: Mapped[str] = mapped_column(String(80), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(20), default="inferred", server_default="inferred", nullable=False)  # verified | inferred
    confidence_score: Mapped[float] = mapped_column(Float, default=0.7, server_default="0.7", nullable=False)
    enriched_fields: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    enriched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)


class AccountMonitor(Base):
    """Continuous account monitoring watchlist for buying signals and website/hiring changes."""

    __tablename__ = "prospecting_account_monitors"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lead_id: Mapped[str | None] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    domain: Mapped[str] = mapped_column(String(253), nullable=False)
    watch_signals: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)
