from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class AgentExecuteRequest(BaseModel):
    agent_type: str = Field(..., description="research, enrichment, personalization, followup, data_quality")
    target_lead_id: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)


class AgentRunResponse(BaseModel):
    id: str
    organization_id: str
    agent_type: str
    target_entity_type: str
    target_entity_id: str | None
    status: str
    output_summary: str
    recommendations: list[str]
    confidence_score: float
    tokens_used: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class IcpScoreBreakdown(BaseModel):
    firmographic_score: int
    buying_signals_score: int
    engagement_score: int
    data_completeness_score: int
    total_score: int
    fit_tier: str  # Tier 1 - High ICP, Tier 2 - Moderate Fit, Tier 3 - Low Priority
    reasons: list[str]
    suggested_next_action: str
