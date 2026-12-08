from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class SendingDomainCreate(BaseModel):
    domain: str = Field(..., min_length=3, max_length=253)


class SendingDomainResponse(BaseModel):
    id: str
    organization_id: str
    domain: str
    status: str
    spf_host: str
    spf_value: str
    spf_verified: bool
    dkim_host: str
    dkim_value: str
    dkim_verified: bool
    dmarc_host: str
    dmarc_value: str
    dmarc_verified: bool
    verified_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DeliverabilityOverview(BaseModel):
    reputation_score: float
    sending_health: str
    total_sent: int
    delivery_rate_pct: float
    bounce_rate_pct: float
    complaint_rate_pct: float
    active_domains_count: int
    suppressed_count: int
