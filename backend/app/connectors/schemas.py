"""Pydantic schemas for the Lead Connectors framework."""
from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


ConnectorType = Literal[
    "indiamart",
    "tradeindia",
    "justdial",
    "meta_ads",
    "google_ads",
    "whatsapp_cloud",
    "google_sheets",
    "webhook",
]

ConnectorStatus = Literal["active", "paused", "error", "configuring"]


class LeadConnectorBase(BaseModel):
    name: str = Field(..., max_length=120)
    connector_type: ConnectorType
    is_active: bool = True
    credentials: dict[str, Any] = Field(default_factory=dict)
    field_mappings: dict[str, str] = Field(default_factory=dict)
    sync_schedule: str = "realtime"


class LeadConnectorCreate(LeadConnectorBase):
    pass


class LeadConnectorUpdate(BaseModel):
    name: str | None = None
    is_active: bool | None = None
    status: ConnectorStatus | None = None
    credentials: dict[str, Any] | None = None
    field_mappings: dict[str, str] | None = None
    sync_schedule: str | None = None


class LeadConnectorResponse(LeadConnectorBase):
    id: str
    organization_id: str
    status: ConnectorStatus
    webhook_slug: str
    webhook_url: str | None = None
    last_synced_at: datetime | None = None
    leads_captured_count: int
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InboundLeadPayload(BaseModel):
    """Generic payload for incoming lead webhooks or sync requests."""
    company_name: str | None = None
    contact_name: str | None = None
    email: str | None = None
    phone: str | None = None
    requirement: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = "India"
    budget: str | None = None
    source_identifier: str | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class InboundLeadResult(BaseModel):
    success: bool
    lead_id: str
    contact_id: str | None = None
    is_duplicate: bool
    message: str


class WhatsAppSendRequest(BaseModel):
    recipient_phone: str
    template_name: str = "lead_welcome"
    parameters: list[str] = Field(default_factory=list)
    lead_id: str | None = None


class WhatsAppSendResponse(BaseModel):
    success: bool
    message_id: str
    status: str
    recipient: str
