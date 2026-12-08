from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class TicketCreate(BaseModel):
    lead_id: str | None = None
    contact_email: str
    contact_name: str | None = None
    contact_phone: str | None = None
    subject: str
    description: str
    category: str = "technical"
    priority: str = "medium"  # low, medium, high, urgent
    product_affected: str | None = None


class PublicTicketSubmitRequest(BaseModel):
    contact_name: str
    contact_email: str
    contact_phone: str | None = None
    subject: str
    description: str
    category: str = "technical"
    priority: str = "medium"  # low, medium, high, urgent
    product_affected: str | None = None
    organization_id: str | None = None


class CSATSubmitRequest(BaseModel):
    ticket_number: str
    score: int = Field(5, ge=1, le=5)
    feedback: str | None = None


class TicketStatusUpdateRequest(BaseModel):
    status: str  # open, in_progress, pending, resolved, closed
    note: str | None = None


class TicketAssignRequest(BaseModel):
    assigned_to_id: str | None = None


class TicketStatsResponse(BaseModel):
    total_tickets: int
    open_tickets: int
    in_progress_tickets: int
    pending_tickets: int
    resolved_tickets: int
    closed_tickets: int
    urgent_tickets: int
    sla_breached_tickets: int
    avg_csat_score: float
    sla_compliance_pct: float


class TicketMessageCreate(BaseModel):
    body: str
    is_internal: bool = False


class TicketMessageResponse(BaseModel):
    id: str
    ticket_id: str
    sender_type: str
    sender_email: str
    body: str
    is_internal: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TicketResponse(BaseModel):
    id: str
    organization_id: str
    ticket_number: str
    lead_id: str | None
    contact_email: str
    contact_name: str | None = None
    contact_phone: str | None = None
    product_affected: str | None = None
    subject: str
    description: str
    category: str
    priority: str
    status: str
    assigned_to_id: str | None
    sla_due_at: datetime | None
    resolved_at: datetime | None
    csat_score: int | None
    created_at: datetime
    messages: list[TicketMessageResponse] = []

    model_config = ConfigDict(from_attributes=True)


class PublicTicketTrackResponse(BaseModel):
    ticket: TicketResponse
    sla_status: str  # on_track, breached, resolved
    sla_hours_remaining: float | None


class CustomerHealthUpdate(BaseModel):
    lead_id: str
    health_score: int = Field(100, ge=0, le=100)
    health_status: str = "healthy"  # healthy, at_risk, critical
    churn_risk_score: int = Field(0, ge=0, le=100)
    onboarding_pct: int = Field(0, ge=0, le=100)
    nps_score: int | None = None
    notes: str | None = None


class CustomerHealthResponse(BaseModel):
    id: str
    organization_id: str
    lead_id: str
    health_score: int
    health_status: str
    churn_risk_score: int
    onboarding_pct: int
    nps_score: int | None
    last_contact_at: datetime | None
    notes: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OnboardingTaskCreate(BaseModel):
    lead_id: str
    title: str
    description: str | None = None
    due_date: datetime | None = None
    sequence_order: int = 0


class OnboardingTaskResponse(BaseModel):
    id: str
    organization_id: str
    lead_id: str
    title: str
    description: str | None
    status: str
    sequence_order: int
    due_date: datetime | None
    completed_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PortalSessionCreate(BaseModel):
    lead_id: str
    customer_email: str


class PortalSessionResponse(BaseModel):
    id: str
    organization_id: str
    lead_id: str
    access_token: str
    customer_email: str
    is_active: bool
    expires_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
