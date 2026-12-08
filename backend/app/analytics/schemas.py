from pydantic import BaseModel


class ExecutiveKpis(BaseModel):
    mrr: float
    arr: float
    pipeline_value: float
    weighted_pipeline: float
    won_revenue: float
    open_deals_count: int
    active_customers_count: int
    open_tickets_count: int
    total_calls_count: int
    average_health_score: float


class FunnelStageMetric(BaseModel):
    stage_name: str
    deal_count: int
    total_value: float


class RevenueBySource(BaseModel):
    source: str
    lead_count: int
    won_value: float


class AnalyticsOverviewResponse(BaseModel):
    kpis: ExecutiveKpis
    sales_funnel: list[FunnelStageMetric]
    lead_sources: list[RevenueBySource]
    health_distribution: dict[str, int]


class AttributionChannelMetric(BaseModel):
    channel: str
    attributed_revenue: float
    percentage: float
    touchpoints_count: int


class AttributionModelResponse(BaseModel):
    model: str
    total_revenue: float
    channels: list[AttributionChannelMetric]

