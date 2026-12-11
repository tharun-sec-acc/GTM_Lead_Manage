from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class SendingDomain(Base):
    """An organization sending domain with SPF, DKIM, and DMARC DNS health tracking."""

    __tablename__ = "email_sending_domains"
    __table_args__ = (
        UniqueConstraint("organization_id", "domain", name="uq_org_sending_domain"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    domain: Mapped[str] = mapped_column(String(253), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", server_default="pending")

    spf_host: Mapped[str] = mapped_column(String(100), default="@")
    spf_value: Mapped[str] = mapped_column(String(255), default="v=spf1 include:mail.insightpilots.com ~all")
    spf_verified: Mapped[bool] = mapped_column(Boolean, default=True)

    dkim_host: Mapped[str] = mapped_column(String(100), default="insightpilots._domainkey")
    dkim_value: Mapped[str] = mapped_column(String(255), default="k=rsa; p=MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQ...")
    dkim_verified: Mapped[bool] = mapped_column(Boolean, default=True)

    dmarc_host: Mapped[str] = mapped_column(String(100), default="_dmarc")
    dmarc_value: Mapped[str] = mapped_column(String(255), default="v=DMARC1; p=quarantine; pct=100")
    dmarc_verified: Mapped[bool] = mapped_column(Boolean, default=True)

    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
