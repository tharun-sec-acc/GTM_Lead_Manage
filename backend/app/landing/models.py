"""Landing Pages & Inbound Acquisition models.

A ``LandingPage`` is a tenant-owned, publicly renderable page composed of
ordered content sections plus an optional embedded lead-capture form. Public
``LandingPageEvent`` rows record views, CTA clicks and submissions so every
captured lead retains its acquisition context (UTM, referrer, page slug).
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
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class LandingPage(Base):
    """A hosted landing page with ordered sections and an optional capture form."""

    __tablename__ = "landing_pages"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_landing_page_slug"),
        Index("ix_landing_pages_org_status", "organization_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Globally unique so public URLs /p/<slug> resolve to exactly one tenant.
    slug: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    # draft | published | archived
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Ordered list of section dicts: {type, ...content}. See service.SECTION_TYPES.
    sections: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    seo_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    seo_description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    theme: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    # Optional embedded capture form from the lead-capture subsystem.
    form_id: Mapped[str | None] = mapped_column(
        ForeignKey("lead_capture_forms.id", ondelete="SET NULL"), nullable=True, index=True
    )
    requires_consent: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    success_message: Mapped[str | None] = mapped_column(String(300), nullable=True)
    redirect_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    view_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    submission_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class LandingPageEvent(Base):
    """A tracked interaction on a public landing page (view, cta_click, submit)."""

    __tablename__ = "landing_page_events"
    __table_args__ = (
        Index("ix_landing_events_page_type", "page_id", "event_type"),
        Index("ix_landing_events_org_created", "organization_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    page_id: Mapped[str] = mapped_column(
        ForeignKey("landing_pages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # view | cta_click | submit
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)
    label: Mapped[str | None] = mapped_column(String(300), nullable=True)
    utm: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    referrer: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
