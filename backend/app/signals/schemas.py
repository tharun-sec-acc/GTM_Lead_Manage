from datetime import datetime
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator


class SignalCreate(BaseModel):
    lead_id: str
    signal_type: str = Field(min_length=1, max_length=50, description="leadership_change, rfq_filing, mca_gst_change, patent_grant, competitor_renewal, competitor_review, funding_round")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
    source_url: str | None = Field(default=None, max_length=500)
    publisher: str | None = Field(default=None, max_length=120)
    confidence_score: float = Field(default=0.0, ge=0, le=1)
    metadata_payload: dict = Field(default_factory=dict)

    @field_validator("source_url")
    @classmethod
    def validate_source_link(cls, value: str | None) -> str | None:
        if not value:
            return None
        value = value.strip()
        if not value:
            return None
        if any(character.isspace() for character in value) or "\\" in value:
            raise ValueError("Enter a valid source link without spaces or backslashes.")
        url = urlsplit(value)
        if url.scheme not in {"http", "https"} or not url.hostname or url.username is not None:
            raise ValueError("Enter a source link beginning with https:// or http://.")
        return value


class SignalActionRequest(BaseModel):
    action_type: str = Field("create_task", description="create_task")
    notes: str | None = Field(default=None, max_length=5000)


class SignalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    lead_id: str
    company_name: str | None = None
    signal_type: str
    title: str
    description: str
    source_url: str | None = None
    publisher: str | None = None
    confidence_score: float
    status: str
    action_taken: str | None = None
    metadata_payload: dict
    detected_at: datetime
    created_at: datetime


class SignalStats(BaseModel):
    total_signals: int
    new_signals: int
    resurrected_deals: int
    followup_tasks: int
    leadership_triggers: int
    filing_triggers: int
    competitor_triggers: int


