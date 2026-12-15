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


class AgentDefinitionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9][a-z0-9-]*$")
    agent_type: str = Field(default="custom", max_length=50)
    description: str | None = Field(default=None, max_length=4000)
    system_prompt: str | None = Field(default=None, max_length=12000)
    tools: list[str] = Field(default_factory=list)
    provider: str = Field(default="auto", max_length=30)
    requires_approval: bool = False
    max_steps: int = Field(default=3, ge=1, le=10)
    is_active: bool = True


class AgentDefinitionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    agent_type: str | None = Field(default=None, max_length=50)
    description: str | None = Field(default=None, max_length=4000)
    system_prompt: str | None = Field(default=None, max_length=12000)
    tools: list[str] | None = None
    provider: str | None = Field(default=None, max_length=30)
    requires_approval: bool | None = None
    max_steps: int | None = Field(default=None, ge=1, le=10)
    is_active: bool | None = None


class AgentActionStep(BaseModel):
    action: str = Field(min_length=1, max_length=50)
    parameters: dict[str, Any] = Field(default_factory=dict)


class AgentDefinitionRunRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=8000)
    target_lead_id: str | None = None
    actions: list[AgentActionStep] = Field(default_factory=list)
    action: str | None = Field(default=None, max_length=50)
    parameters: dict[str, Any] = Field(default_factory=dict)


class AgentApprovalDecision(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class IcpScoreBreakdown(BaseModel):
    firmographic_score: int
    buying_signals_score: int
    engagement_score: int
    data_completeness_score: int
    total_score: int
    fit_tier: str  # Tier 1 - High ICP, Tier 2 - Moderate Fit, Tier 3 - Low Priority
    reasons: list[str]
    suggested_next_action: str
