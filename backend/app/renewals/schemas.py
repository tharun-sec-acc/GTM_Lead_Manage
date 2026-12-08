from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field


class RenewalContractCreate(BaseModel):
    lead_id: str
    contract_name: str
    annual_value_cents: int
    currency: str = "INR"
    start_date: date
    renewal_date: date
    renewal_stage: str = Field("90_days", description="90_days, 60_days, 30_days, renewed, churn_risk, lost")
    health_score: float = 85.0
    expansion_potential_cents: int = 0
    expansion_notes: str | None = None


class RenewalContractUpdate(BaseModel):
    renewal_stage: str | None = None
    health_score: float | None = None
    expansion_potential_cents: int | None = None
    expansion_notes: str | None = None


class RenewalContractOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    lead_id: str
    company_name: str | None = None
    contract_name: str
    annual_value_cents: int
    currency: str
    start_date: date
    renewal_date: date
    renewal_stage: str
    health_score: float
    expansion_potential_cents: int
    expansion_notes: str | None = None
    last_qbr_date: date | None = None
    days_to_renewal: int = 0
    created_at: datetime


class QBRGenerateResponse(BaseModel):
    contract_id: str
    company_name: str
    qbr_title: str
    executive_summary: str
    health_score_evaluation: str
    value_delivered_highlights: list[str]
    sla_and_support_recap: str
    recommended_expansion_tiers: list[dict]
    action_items_next_quarter: list[str]
    generated_at: datetime
