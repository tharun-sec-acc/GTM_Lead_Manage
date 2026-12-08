from datetime import datetime, timezone
import uuid
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, JSON, String
from app.database import Base


class DsarRequest(Base):
    __tablename__ = "dsar_requests"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    request_type = Column(String(32), nullable=False)  # export, delete, rectify
    subject_email = Column(String(255), nullable=False)
    status = Column(String(32), nullable=False, default="completed")  # pending, completed, rejected
    requester_ip = Column(String(64), nullable=True)
    export_data = Column(JSON, nullable=True)
    audit_notes = Column(String(512), nullable=True)
    completed_at = Column(DateTime, nullable=True, default=lambda: datetime.now(timezone.utc))
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_dsar_org_subject", "organization_id", "subject_email"),
    )


class CommunicationPreference(Base):
    __tablename__ = "communication_preferences"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    email = Column(String(255), nullable=False)
    token = Column(String(64), unique=True, nullable=False, default=lambda: uuid.uuid4().hex)
    marketing_emails = Column(Boolean, nullable=False, default=True)
    product_updates = Column(Boolean, nullable=False, default=True)
    sales_outreach = Column(Boolean, nullable=False, default=True)
    sms_alerts = Column(Boolean, nullable=False, default=False)
    unsubscribed_all = Column(Boolean, nullable=False, default=False)
    updated_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_comm_pref_org_email", "organization_id", "email"),
    )
