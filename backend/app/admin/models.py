"""Enterprise SaaS Administration models: Org Hierarchy, Custom RBAC, Security Policies, White-Label, Resellers & Retention."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, false, true
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class OrgUnit(Base):
    """Organization hierarchy unit: subsidiary, branch, or department."""

    __tablename__ = "admin_org_units"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_unit_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    unit_type: Mapped[str] = mapped_column(String(30), default="department", server_default="department", nullable=False)  # subsidiary | branch | department
    region: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)


class CustomRole(Base):
    """Custom RBAC role with module, field-level, and record-level permissions."""

    __tablename__ = "admin_custom_roles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    record_scope: Mapped[str] = mapped_column(String(20), default="team", server_default="team", nullable=False)  # all | team | own
    permissions: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    field_policies: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)


class OrganizationSecurityPolicy(Base):
    """Authentication & session security policy per tenant."""

    __tablename__ = "admin_security_policies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    mfa_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    sso_enforced: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    sso_provider: Mapped[str | None] = mapped_column(String(60), nullable=True)
    min_password_length: Mapped[int] = mapped_column(Integer, default=10, server_default="10", nullable=False)
    session_timeout_minutes: Mapped[int] = mapped_column(Integer, default=480, server_default="480", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now, nullable=False)


class WhiteLabelConfig(Base):
    """Tenant white-labeling configuration (custom domain, logo, brand colors, email branding)."""

    __tablename__ = "admin_white_label_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    custom_domain: Mapped[str | None] = mapped_column(String(253), nullable=True)
    logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    primary_color: Mapped[str] = mapped_column(String(20), default="#4f46e5", server_default="#4f46e5", nullable=False)
    email_from_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now, nullable=False)


class ResellerAccount(Base):
    """Reseller / agency partner account with customer provisioning and commission tracking."""

    __tablename__ = "admin_reseller_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False)
    partner_email: Mapped[str] = mapped_column(String(200), nullable=False)
    commission_pct: Mapped[float] = mapped_column(Float, default=15.0, server_default="15.0", nullable=False)
    provisioned_orgs_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="active", server_default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)


class DataRetentionPolicy(Base):
    """Data retention & backup policy per tenant."""

    __tablename__ = "admin_data_retention_policies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    retention_days: Mapped[int] = mapped_column(Integer, default=365, server_default="365", nullable=False)
    auto_archive: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now, nullable=False)
