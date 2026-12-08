from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field


class MilestoneCreate(BaseModel):
    title: str
    description: str | None = None
    owner_type: str = Field("seller", description="buyer, seller, shared")
    owner_name: str | None = None
    due_date: date | None = None
    sort_order: int = 0


class MilestoneUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    is_completed: bool | None = None
    due_date: date | None = None


class MilestoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    deal_room_id: str
    title: str
    description: str | None = None
    owner_type: str
    owner_name: str | None = None
    due_date: date | None = None
    is_completed: bool
    completed_at: datetime | None = None
    sort_order: int


class TelemetryEvent(BaseModel):
    stakeholder_email: str | None = None
    event_type: str = Field(..., description="view, pricing_view, legal_view, download, forward, signature_attempt")
    dwell_seconds: int = 0
    page_name: str | None = "pricing"


class TelemetryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    deal_room_id: str
    stakeholder_email: str | None = None
    event_type: str
    dwell_seconds: int
    page_name: str | None = None
    created_at: datetime


class SignDealRoomRequest(BaseModel):
    signer_name: str
    signer_email: str
    notes: str | None = None


class DealRoomCreate(BaseModel):
    opportunity_id: str | None = None
    lead_id: str
    title: str
    target_go_live_date: date | None = None
    contract_value_cents: int = 0
    currency: str = "INR"
    welcome_message: str | None = None
    proposal_document_url: str | None = None
    milestones: list[MilestoneCreate] = Field(default_factory=list)


class DealRoomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    opportunity_id: str | None = None
    lead_id: str
    company_name: str | None = None
    slug: str
    title: str
    target_go_live_date: date | None = None
    status: str
    e_signature_status: str
    signer_name: str | None = None
    signer_email: str | None = None
    signed_at: datetime | None = None
    contract_value_cents: int
    currency: str
    welcome_message: str | None = None
    proposal_document_url: str | None = None
    created_at: datetime
    updated_at: datetime
    milestones: list[MilestoneOut] = Field(default_factory=list)
    total_telemetry_events: int = 0
    pricing_dwell_seconds: int = 0
