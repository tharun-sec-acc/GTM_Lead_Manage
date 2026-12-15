"""Analytics & BI persistence models: Custom Reports and Drag-and-Drop Dashboard Widgets."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class CustomReport(Base):
    """Saved custom BI report definition with entity, dimensions, metrics, and date filters."""

    __tablename__ = "analytics_custom_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    entity: Mapped[str] = mapped_column(String(40), default="opportunities", nullable=False)  # leads | opportunities | invoices | tickets
    metrics: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    dimensions: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    filters: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    schedule_cron: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)


class DashboardWidget(Base):
    """Persisted drag-and-drop widget layout for tenant/user BI dashboards."""

    __tablename__ = "analytics_dashboard_widgets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    widget_type: Mapped[str] = mapped_column(String(40), default="kpi", nullable=False)  # kpi | bar | line | table | funnel
    metric_key: Mapped[str] = mapped_column(String(80), nullable=False)
    position_x: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    position_y: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    width: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    height: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    config: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)


# ============================================================================
# User Behavior Analytics Models
# ============================================================================

class ProductAnalyticsEvent(Base):
    """Individual user interaction events."""
    __tablename__ = "product_analytics_events"
    __table_args__ = (
        UniqueConstraint("session_id", "event_id", name="uq_analytics_session_event"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(String(128), nullable=False)  # Client-generated ID for idempotency
    user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    organization_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    event_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    page: Mapped[str | None] = mapped_column(String(500), nullable=True)
    component: Mapped[str | None] = mapped_column(String(200), nullable=True)
    metadata: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class ProductAnalyticsSession(Base):
    """User session tracking for analytics."""
    __tablename__ = "product_analytics_sessions"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)  # Session ID from client
    user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    organization_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    last_active_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    active_duration: Mapped[int] = mapped_column(Integer, default=0)  # Seconds of active time
    device_type: Mapped[str | None] = mapped_column(String(50), nullable=True)  # desktop, mobile, tablet
    browser: Mapped[str | None] = mapped_column(String(100), nullable=True)
    operating_system: Mapped[str | None] = mapped_column(String(100), nullable=True)
    screen_width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    screen_height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    entry_page: Mapped[str | None] = mapped_column(String(500), nullable=True)
    exit_page: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_returning: Mapped[bool] = mapped_column(Boolean, default=False)
    page_views: Mapped[int] = mapped_column(Integer, default=0)
    interactions: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[int] = mapped_column(Integer, default=0)


class ProductAnalyticsDaily(Base):
    """Daily aggregated analytics for dashboard queries."""
    __tablename__ = "product_analytics_daily"
    __table_args__ = (
        UniqueConstraint("date", "page", "organization_id", name="uq_analytics_daily_page_org"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    page: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    organization_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    total_views: Mapped[int] = mapped_column(Integer, default=0)
    unique_users: Mapped[int] = mapped_column(Integer, default=0)
    total_interactions: Mapped[int] = mapped_column(Integer, default=0)
    average_engagement: Mapped[float] = mapped_column(Integer, default=0)  # Average active duration in seconds
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class ProductAnalyticsPreferences(Base):
    """User privacy preferences for analytics."""
    __tablename__ = "product_analytics_preferences"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_analytics_preferences_user"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    analytics_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    replay_enabled: Mapped[bool] = mapped_column(Boolean, default=False)  # Session replay opt-in
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class ProductAnalyticsHeatmap(Base):
    """Heatmap data for click and scroll tracking."""
    __tablename__ = "product_analytics_heatmaps"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    page: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    element_selector: Mapped[str | None] = mapped_column(String(500), nullable=True)
    x_position: Mapped[int] = mapped_column(Integer, nullable=False)  # Click X position
    y_position: Mapped[int] = mapped_column(Integer, nullable=False)  # Click Y position
    scroll_depth: Mapped[int | None] = mapped_column(Integer, nullable=True)  # Scroll depth percentage
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)  # click, scroll, rage_click, dead_click
    session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    organization_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class ProductAnalyticsFormAbandonment(Base):
    """Track form abandonment events."""
    __tablename__ = "product_analytics_form_abandonment"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    form_id: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    form_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    page: Mapped[str] = mapped_column(String(500), nullable=False)
    session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    organization_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    fields_completed: Mapped[int] = mapped_column(Integer, default=0)
    total_fields: Mapped[int] = mapped_column(Integer, default=0)
    time_spent: Mapped[int] = mapped_column(Integer, default=0)  # Seconds
    abandonment_point: Mapped[str | None] = mapped_column(String(200), nullable=True)  # Field where user stopped
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class ProductAnalyticsSessionReplay(Base):
    """Session replay data (optional, privacy-compliant)."""
    __tablename__ = "product_analytics_session_replays"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    organization_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    replay_data: Mapped[dict] = mapped_column(JSON, nullable=False)  # Encrypted replay data
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    interaction_count: Mapped[int] = mapped_column(Integer, default=0)
    masked_sensitive_data: Mapped[bool] = mapped_column(Boolean, default=True)  # Always true for privacy
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)  # TTL for replay data
