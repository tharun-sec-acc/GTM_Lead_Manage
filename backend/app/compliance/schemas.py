from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class DsarActionRequest(BaseModel):
    subject_email: EmailStr
    reason: str | None = Field(default="GDPR/CCPA Data Subject Access Request")


class DsarResponse(BaseModel):
    id: str
    organization_id: str
    request_type: str
    subject_email: str
    status: str
    audit_notes: str | None
    export_data: dict[str, Any] | None = None
    completed_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CommunicationPreferenceResponse(BaseModel):
    email: str
    token: str
    marketing_emails: bool
    product_updates: bool
    sales_outreach: bool
    sms_alerts: bool
    unsubscribed_all: bool
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CommunicationPreferenceUpdate(BaseModel):
    marketing_emails: bool | None = None
    product_updates: bool | None = None
    sales_outreach: bool | None = None
    sms_alerts: bool | None = None
    unsubscribed_all: bool | None = None
