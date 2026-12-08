from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class EventIngest(BaseModel):
    event_name: str = Field(..., min_length=2, max_length=100)
    actor_id: str | None = Field(None, max_length=320)
    actor_type: str = Field("contact", max_length=30)
    lead_id: str | None = None
    contact_id: str | None = None
    campaign_id: str | None = None
    workflow_id: str | None = None
    source: str = Field("web", max_length=60)
    properties: dict[str, Any] = Field(default_factory=dict)
    correlation_id: str | None = Field(None, max_length=120)
    idempotency_key: str | None = Field(None, max_length=120)
    event_time: datetime | None = None


class EventBatchIngest(BaseModel):
    events: list[EventIngest] = Field(..., min_length=1, max_length=100)


class CustomerEventResponse(BaseModel):
    id: str
    organization_id: str
    event_name: str
    event_time: datetime
    actor_type: str
    actor_id: str | None
    lead_id: str | None
    contact_id: str | None
    campaign_id: str | None
    workflow_id: str | None
    source: str
    properties: dict[str, Any]
    correlation_id: str | None
    idempotency_key: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EventTypeMetric(BaseModel):
    event_name: str
    count: int
    last_seen_at: datetime | None = None


class EventStreamResponse(BaseModel):
    events: list[CustomerEventResponse]
    total: int
    offset: int
    limit: int
