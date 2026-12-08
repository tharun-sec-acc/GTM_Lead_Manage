"""Analytics & BI persistence models: Custom Reports and Drag-and-Drop Dashboard Widgets."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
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
