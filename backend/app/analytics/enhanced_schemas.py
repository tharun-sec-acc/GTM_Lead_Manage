"""Enhanced Analytics schemas for funnels, retention, cohorts, and experiments."""

from pydantic import BaseModel, Field
from typing import Any, Optional
from datetime import datetime


# Funnel Schemas
class FunnelStepCreate(BaseModel):
    step_order: int
    step_name: str
    step_key: str
    conditions: list[dict[str, Any]]
    description: Optional[str] = None


class FunnelCreate(BaseModel):
    funnel_key: str = Field(..., min_length=1, max_length=100)
    funnel_name: str = Field(..., min_length=1, max_length=255)
    funnel_description: Optional[str] = None
    funnel_type: str = Field(..., description="user_journey, conversion, activation, retention")
    steps: list[FunnelStepCreate]


class FunnelUpdate(BaseModel):
    funnel_name: Optional[str] = None
    funnel_description: Optional[str] = None
    steps: Optional[list[FunnelStepCreate]] = None
    is_active: Optional[bool] = None


class FunnelResponse(BaseModel):
    id: str
    organization_id: str
    funnel_key: str
    funnel_name: str
    funnel_description: Optional[str]
    funnel_type: str
    steps: list[dict[str, Any]]
    is_active: bool
    is_system: bool
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class FunnelResultResponse(BaseModel):
    id: str
    funnel_id: str
    organization_id: str
    period_start: datetime
    period_end: datetime
    step_metrics: list[dict[str, Any]]
    total_users_entered: int
    total_users_completed: int
    overall_conversion_rate: float
    calculated_at: datetime

    class Config:
        from_attributes = True


# Cohort Schemas
class CohortCreate(BaseModel):
    cohort_key: str = Field(..., min_length=1, max_length=100)
    cohort_name: str = Field(..., min_length=1, max_length=255)
    cohort_description: Optional[str] = None
    cohort_criteria: dict[str, Any]
    cohort_type: str = Field(..., description="user_signup, first_purchase, feature_adoption, etc.")


class CohortUpdate(BaseModel):
    cohort_name: Optional[str] = None
    cohort_description: Optional[str] = None
    cohort_criteria: Optional[dict[str, Any]] = None
    is_active: Optional[bool] = None


class CohortResponse(BaseModel):
    id: str
    organization_id: str
    cohort_key: str
    cohort_name: str
    cohort_description: Optional[str]
    cohort_criteria: dict[str, Any]
    cohort_type: str
    is_active: bool
    is_system: bool
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class CohortRetentionResponse(BaseModel):
    id: str
    cohort_id: str
    organization_id: str
    period_start: datetime
    period_end: datetime
    retention_metrics: list[dict[str, Any]]
    initial_cohort_size: int
    avg_retention_rate: float
    calculated_at: datetime

    class Config:
        from_attributes = True


# Experiment Schemas
class ExperimentVariantCreate(BaseModel):
    variant_id: str
    variant_name: str
    variant_config: dict[str, Any]
    traffic_percentage: float = Field(..., ge=0, le=100)


class ExperimentCreate(BaseModel):
    experiment_key: str = Field(..., min_length=1, max_length=100)
    experiment_name: str = Field(..., min_length=1, max_length=255)
    experiment_description: Optional[str] = None
    experiment_type: str = Field(..., description="ab_test, multivariate, feature_flag")
    variants: list[ExperimentVariantCreate]
    traffic_allocation: Optional[dict[str, float]] = None
    target_criteria: Optional[dict[str, Any]] = None
    success_metrics: Optional[list[dict[str, Any]]] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class ExperimentUpdate(BaseModel):
    experiment_name: Optional[str] = None
    experiment_description: Optional[str] = None
    variants: Optional[list[ExperimentVariantCreate]] = None
    traffic_allocation: Optional[dict[str, float]] = None
    target_criteria: Optional[dict[str, Any]] = None
    success_metrics: Optional[list[dict[str, Any]]] = None
    status: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class ExperimentResponse(BaseModel):
    id: str
    organization_id: str
    experiment_key: str
    experiment_name: str
    experiment_description: Optional[str]
    experiment_type: str
    variants: list[dict[str, Any]]
    traffic_allocation: Optional[dict[str, float]]
    target_criteria: Optional[dict[str, Any]]
    status: str
    start_date: Optional[datetime]
    end_date: Optional[datetime]
    success_metrics: Optional[list[dict[str, Any]]]
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ExperimentResultResponse(BaseModel):
    id: str
    experiment_id: str
    organization_id: str
    period_start: datetime
    period_end: datetime
    variant_metrics: list[dict[str, Any]]
    winner_variant_id: Optional[str]
    confidence_level: Optional[float]
    is_significant: Optional[bool]
    calculated_at: datetime

    class Config:
        from_attributes = True


# Custom Report Schemas
class CustomReportCreate(BaseModel):
    report_key: str = Field(..., min_length=1, max_length=100)
    report_name: str = Field(..., min_length=1, max_length=255)
    report_description: Optional[str] = None
    report_type: str = Field(..., description="funnel, cohort, experiment, custom_query")
    configuration: dict[str, Any]
    is_scheduled: bool = False
    schedule_cron: Optional[str] = None
    is_public: bool = False


class CustomReportUpdate(BaseModel):
    report_name: Optional[str] = None
    report_description: Optional[str] = None
    configuration: Optional[dict[str, Any]] = None
    is_scheduled: Optional[bool] = None
    schedule_cron: Optional[str] = None
    is_active: Optional[bool] = None
    is_public: Optional[bool] = None


class CustomReportResponse(BaseModel):
    id: str
    organization_id: str
    report_key: str
    report_name: str
    report_description: Optional[str]
    report_type: str
    configuration: dict[str, Any]
    is_scheduled: bool
    schedule_cron: Optional[str]
    last_run_at: Optional[datetime]
    next_run_at: Optional[datetime]
    is_active: bool
    is_public: bool
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ReportResultResponse(BaseModel):
    id: str
    report_id: str
    organization_id: str
    result_data: dict[str, Any]
    result_metadata: Optional[dict[str, Any]]
    executed_at: datetime
    execution_time_ms: Optional[int]
    status: str
    error_message: Optional[str]

    class Config:
        from_attributes = True
