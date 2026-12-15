"""Enhanced Analytics API routes for funnels, retention, cohorts, and experiments."""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime

from app.auth.dependencies import TenantContext, get_tenant_context
from app.database import get_db
from app.analytics import enhanced_service
from app.analytics.enhanced_schemas import (
    FunnelCreate,
    FunnelUpdate,
    FunnelResponse,
    FunnelResultResponse,
    CohortCreate,
    CohortUpdate,
    CohortResponse,
    CohortRetentionResponse,
    ExperimentCreate,
    ExperimentUpdate,
    ExperimentResponse,
    ExperimentResultResponse,
    CustomReportCreate,
    CustomReportUpdate,
    CustomReportResponse,
    ReportResultResponse,
)

router = APIRouter(prefix="/api/analytics/enhanced", tags=["Enhanced Analytics"])


# Funnel Routes
@router.post("/funnels", response_model=FunnelResponse, status_code=status.HTTP_201_CREATED)
def create_funnel(
    data: FunnelCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Create a new analytics funnel."""
    try:
        return enhanced_service.create_funnel(db, tenant.organization_id, tenant.user_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/funnels", response_model=list[FunnelResponse])
def list_funnels(
    funnel_type: Optional[str] = Query(None, description="Filter by funnel type"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """List funnels for the organization."""
    return enhanced_service.list_funnels(db, tenant.organization_id, funnel_type, is_active)


@router.get("/funnels/{funnel_id}", response_model=FunnelResponse)
def get_funnel(
    funnel_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get a funnel by ID."""
    funnel = enhanced_service.get_funnel(db, tenant.organization_id, funnel_id)
    if not funnel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Funnel not found")
    return funnel


@router.put("/funnels/{funnel_id}", response_model=FunnelResponse)
def update_funnel(
    funnel_id: str,
    data: FunnelUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Update a funnel."""
    try:
        return enhanced_service.update_funnel(db, tenant.organization_id, funnel_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/funnels/{funnel_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_funnel(
    funnel_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Delete a funnel."""
    try:
        enhanced_service.delete_funnel(db, tenant.organization_id, funnel_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/funnels/{funnel_id}/calculate", response_model=FunnelResultResponse)
def calculate_funnel_results(
    funnel_id: str,
    period_start: datetime = Query(..., description="Period start"),
    period_end: datetime = Query(..., description="Period end"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Calculate funnel results for a given period."""
    try:
        return enhanced_service.calculate_funnel_results(db, tenant.organization_id, funnel_id, period_start, period_end)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# Cohort Routes
@router.post("/cohorts", response_model=CohortResponse, status_code=status.HTTP_201_CREATED)
def create_cohort(
    data: CohortCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Create a new analytics cohort."""
    try:
        return enhanced_service.create_cohort(db, tenant.organization_id, tenant.user_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/cohorts", response_model=list[CohortResponse])
def list_cohorts(
    cohort_type: Optional[str] = Query(None, description="Filter by cohort type"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """List cohorts for the organization."""
    return enhanced_service.list_cohorts(db, tenant.organization_id, cohort_type, is_active)


@router.get("/cohorts/{cohort_id}", response_model=CohortResponse)
def get_cohort(
    cohort_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get a cohort by ID."""
    cohort = enhanced_service.get_cohort(db, tenant.organization_id, cohort_id)
    if not cohort:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cohort not found")
    return cohort


@router.put("/cohorts/{cohort_id}", response_model=CohortResponse)
def update_cohort(
    cohort_id: str,
    data: CohortUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Update a cohort."""
    try:
        return enhanced_service.update_cohort(db, tenant.organization_id, cohort_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/cohorts/{cohort_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_cohort(
    cohort_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Delete a cohort."""
    try:
        enhanced_service.delete_cohort(db, tenant.organization_id, cohort_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/cohorts/{cohort_id}/calculate-retention", response_model=CohortRetentionResponse)
def calculate_cohort_retention(
    cohort_id: str,
    period_start: datetime = Query(..., description="Period start"),
    period_end: datetime = Query(..., description="Period end"),
    retention_periods: int = Query(12, ge=1, le=24, description="Number of retention periods"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Calculate retention metrics for a cohort."""
    try:
        return enhanced_service.calculate_cohort_retention(db, tenant.organization_id, cohort_id, period_start, period_end, retention_periods)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# Experiment Routes
@router.post("/experiments", response_model=ExperimentResponse, status_code=status.HTTP_201_CREATED)
def create_experiment(
    data: ExperimentCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Create a new analytics experiment."""
    try:
        return enhanced_service.create_experiment(db, tenant.organization_id, tenant.user_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/experiments", response_model=list[ExperimentResponse])
def list_experiments(
    status: Optional[str] = Query(None, description="Filter by status"),
    experiment_type: Optional[str] = Query(None, description="Filter by experiment type"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """List experiments for the organization."""
    return enhanced_service.list_experiments(db, tenant.organization_id, status, experiment_type)


@router.get("/experiments/{experiment_id}", response_model=ExperimentResponse)
def get_experiment(
    experiment_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get an experiment by ID."""
    experiment = enhanced_service.get_experiment(db, tenant.organization_id, experiment_id)
    if not experiment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found")
    return experiment


@router.put("/experiments/{experiment_id}", response_model=ExperimentResponse)
def update_experiment(
    experiment_id: str,
    data: ExperimentUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Update an experiment."""
    try:
        return enhanced_service.update_experiment(db, tenant.organization_id, experiment_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/experiments/{experiment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_experiment(
    experiment_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Delete an experiment."""
    try:
        enhanced_service.delete_experiment(db, tenant.organization_id, experiment_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/experiments/{experiment_id}/calculate", response_model=ExperimentResultResponse)
def calculate_experiment_results(
    experiment_id: str,
    period_start: datetime = Query(..., description="Period start"),
    period_end: datetime = Query(..., description="Period end"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Calculate experiment results for a given period."""
    try:
        return enhanced_service.calculate_experiment_results(db, tenant.organization_id, experiment_id, period_start, period_end)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# Custom Report Routes
@router.post("/reports", response_model=CustomReportResponse, status_code=status.HTTP_201_CREATED)
def create_custom_report(
    data: CustomReportCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Create a new custom report."""
    try:
        return enhanced_service.create_custom_report(db, tenant.organization_id, tenant.user_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/reports", response_model=list[CustomReportResponse])
def list_custom_reports(
    report_type: Optional[str] = Query(None, description="Filter by report type"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    is_public: Optional[bool] = Query(None, description="Filter by public status"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """List custom reports for the organization."""
    return enhanced_service.list_custom_reports(db, tenant.organization_id, report_type, is_active, is_public)


@router.get("/reports/{report_id}", response_model=CustomReportResponse)
def get_custom_report(
    report_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get a custom report by ID."""
    report = enhanced_service.get_custom_report(db, tenant.organization_id, report_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Custom report not found")
    return report


@router.put("/reports/{report_id}", response_model=CustomReportResponse)
def update_custom_report(
    report_id: str,
    data: CustomReportUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Update a custom report."""
    try:
        return enhanced_service.update_custom_report(db, tenant.organization_id, report_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/reports/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_custom_report(
    report_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Delete a custom report."""
    try:
        enhanced_service.delete_custom_report(db, tenant.organization_id, report_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/reports/{report_id}/execute", response_model=ReportResultResponse)
def execute_custom_report(
    report_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Execute a custom report."""
    try:
        return enhanced_service.execute_custom_report(db, tenant.organization_id, report_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
