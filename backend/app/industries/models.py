"""Tenant industry edition configuration."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class IndustryEditionConfig(Base):
    """The industry edition selected by one organization."""

    __tablename__ = "industry_edition_configs"
    __table_args__ = (
        UniqueConstraint("organization_id", "edition_key", name="uq_industry_edition_org_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    edition_key: Mapped[str] = mapped_column(String(60), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    terminology: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    pipeline_stages: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    qualification_fields: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    enabled_modules: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    dashboard_widgets: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    pipeline_id: Mapped[str | None] = mapped_column(
        ForeignKey("crm_pipelines.id", ondelete="SET NULL"), nullable=True
    )
    applied_by_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now, onupdate=now, nullable=True)
