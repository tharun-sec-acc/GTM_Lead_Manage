"""Enhanced Analytics service for funnels, retention, cohorts, and experiments."""

import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Optional

from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import Session

from app.analytics.enhanced_models import (
    AnalyticsFunnel,
    AnalyticsFunnelStep,
    AnalyticsFunnelResult,
    AnalyticsCohort,
    AnalyticsCohortRetention,
    AnalyticsExperiment,
    AnalyticsExperimentResult,
    AnalyticsCustomReport,
    AnalyticsReportResult,
)
from app.analytics.enhanced_schemas import (
    FunnelCreate,
    FunnelUpdate,
    CohortCreate,
    CohortUpdate,
    ExperimentCreate,
    ExperimentUpdate,
    CustomReportCreate,
    CustomReportUpdate,
)
from app.analytics.models import ProductAnalyticsEvent, ProductAnalyticsSession


def generate_id() -> str:
    return str(uuid.uuid4())


# Funnel Operations
def create_funnel(
    db: Session,
    org_id: str,
    user_id: str,
    data: FunnelCreate,
) -> AnalyticsFunnel:
    """Create a new analytics funnel."""
    # Check for duplicate funnel_key
    existing = db.scalar(
        select(AnalyticsFunnel).where(
            and_(
                AnalyticsFunnel.organization_id == org_id,
                AnalyticsFunnel.funnel_key == data.funnel_key,
            )
        )
    )
    if existing:
        raise ValueError(f"Funnel key '{data.funnel_key}' already exists")

    funnel = AnalyticsFunnel(
        id=generate_id(),
        organization_id=org_id,
        funnel_key=data.funnel_key,
        funnel_name=data.funnel_name,
        funnel_description=data.funnel_description,
        funnel_type=data.funnel_type,
        steps=[step.dict() for step in data.steps],
        is_active=True,
        is_system=False,
        created_by=user_id,
    )

    db.add(funnel)
    db.commit()
    db.refresh(funnel)
    return funnel


def get_funnel(
    db: Session,
    org_id: str,
    funnel_id: str,
) -> Optional[AnalyticsFunnel]:
    """Get a funnel by ID."""
    return db.scalar(
        select(AnalyticsFunnel).where(
            and_(
                AnalyticsFunnel.id == funnel_id,
                AnalyticsFunnel.organization_id == org_id,
            )
        )
    )


def list_funnels(
    db: Session,
    org_id: str,
    funnel_type: Optional[str] = None,
    is_active: Optional[bool] = None,
) -> list[AnalyticsFunnel]:
    """List funnels for an organization."""
    query = select(AnalyticsFunnel).where(
        AnalyticsFunnel.organization_id == org_id
    )

    if funnel_type:
        query = query.where(AnalyticsFunnel.funnel_type == funnel_type)

    if is_active is not None:
        query = query.where(AnalyticsFunnel.is_active == is_active)

    return list(db.scalars(query).all())


def update_funnel(
    db: Session,
    org_id: str,
    funnel_id: str,
    data: FunnelUpdate,
) -> AnalyticsFunnel:
    """Update a funnel."""
    funnel = get_funnel(db, org_id, funnel_id)
    if not funnel:
        raise ValueError("Funnel not found")

    update_data = data.dict(exclude_unset=True)
    for key, value in update_data.items():
        if key == "steps" and value is not None:
            setattr(funnel, key, [step.dict() if hasattr(step, 'dict') else step for step in value])
        else:
            setattr(funnel, key, value)

    funnel.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(funnel)
    return funnel


def delete_funnel(
    db: Session,
    org_id: str,
    funnel_id: str,
) -> bool:
    """Delete a funnel."""
    funnel = get_funnel(db, org_id, funnel_id)
    if not funnel:
        raise ValueError("Funnel not found")

    if funnel.is_system:
        raise ValueError("Cannot delete system funnels")

    db.delete(funnel)
    db.commit()
    return True


def calculate_funnel_results(
    db: Session,
    org_id: str,
    funnel_id: str,
    period_start: datetime,
    period_end: datetime,
) -> AnalyticsFunnelResult:
    """Calculate funnel results for a given period."""
    funnel = get_funnel(db, org_id, funnel_id)
    if not funnel:
        raise ValueError("Funnel not found")

    # Get events in the period
    events = db.scalars(
        select(ProductAnalyticsEvent).where(
            and_(
                ProductAnalyticsEvent.organization_id == org_id,
                ProductAnalyticsEvent.created_at >= period_start,
                ProductAnalyticsEvent.created_at <= period_end,
            )
        ).order_by(ProductAnalyticsEvent.created_at)
    ).all()

    # Group events by session
    sessions = {}
    for event in events:
        if event.session_id not in sessions:
            sessions[event.session_id] = []
        sessions[event.session_id].append(event)

    # Calculate step-by-step metrics
    step_metrics = []
    total_users_entered = 0
    total_users_completed = 0

    for i, step in enumerate(funnel.steps):
        step_users = set()
        step_conditions = step.get("conditions", [])

        for session_id, session_events in sessions.items():
            # Check if session matches step conditions
            matches = True
            for condition in step_conditions:
                event_type = condition.get("event_type")
                page = condition.get("page")
                component = condition.get("component")

                found = False
                for event in session_events:
                    if event_type and event.event_name != event_type:
                        continue
                    if page and event.page != page:
                        continue
                    if component and event.component != component:
                        continue
                    found = True
                    break

                if not found:
                    matches = False
                    break

            if matches:
                step_users.add(session_id)

        step_count = len(step_users)
        if i == 0:
            total_users_entered = step_count
        if i == len(funnel.steps) - 1:
            total_users_completed = step_count

        conversion_rate = (step_count / total_users_entered * 100) if total_users_entered > 0 else 0
        drop_off_rate = 100 - conversion_rate if i > 0 else 0

        step_metrics.append({
            "step_id": step.get("step_key"),
            "step_name": step.get("step_name"),
            "users": step_count,
            "conversion_rate": round(conversion_rate, 2),
            "drop_off_rate": round(drop_off_rate, 2),
        })

    overall_conversion_rate = (total_users_completed / total_users_entered * 100) if total_users_entered > 0 else 0

    # Create or update result
    result = AnalyticsFunnelResult(
        id=generate_id(),
        funnel_id=funnel_id,
        organization_id=org_id,
        period_start=period_start,
        period_end=period_end,
        step_metrics=step_metrics,
        total_users_entered=total_users_entered,
        total_users_completed=total_users_completed,
        overall_conversion_rate=overall_conversion_rate,
        calculated_at=datetime.now(timezone.utc),
    )

    db.add(result)
    db.commit()
    db.refresh(result)
    return result


# Cohort Operations
def create_cohort(
    db: Session,
    org_id: str,
    user_id: str,
    data: CohortCreate,
) -> AnalyticsCohort:
    """Create a new analytics cohort."""
    # Check for duplicate cohort_key
    existing = db.scalar(
        select(AnalyticsCohort).where(
            and_(
                AnalyticsCohort.organization_id == org_id,
                AnalyticsCohort.cohort_key == data.cohort_key,
            )
        )
    )
    if existing:
        raise ValueError(f"Cohort key '{data.cohort_key}' already exists")

    cohort = AnalyticsCohort(
        id=generate_id(),
        organization_id=org_id,
        cohort_key=data.cohort_key,
        cohort_name=data.cohort_name,
        cohort_description=data.cohort_description,
        cohort_criteria=data.cohort_criteria,
        cohort_type=data.cohort_type,
        is_active=True,
        is_system=False,
        created_by=user_id,
    )

    db.add(cohort)
    db.commit()
    db.refresh(cohort)
    return cohort


def get_cohort(
    db: Session,
    org_id: str,
    cohort_id: str,
) -> Optional[AnalyticsCohort]:
    """Get a cohort by ID."""
    return db.scalar(
        select(AnalyticsCohort).where(
            and_(
                AnalyticsCohort.id == cohort_id,
                AnalyticsCohort.organization_id == org_id,
            )
        )
    )


def list_cohorts(
    db: Session,
    org_id: str,
    cohort_type: Optional[str] = None,
    is_active: Optional[bool] = None,
) -> list[AnalyticsCohort]:
    """List cohorts for an organization."""
    query = select(AnalyticsCohort).where(
        AnalyticsCohort.organization_id == org_id
    )

    if cohort_type:
        query = query.where(AnalyticsCohort.cohort_type == cohort_type)

    if is_active is not None:
        query = query.where(AnalyticsCohort.is_active == is_active)

    return list(db.scalars(query).all())


def update_cohort(
    db: Session,
    org_id: str,
    cohort_id: str,
    data: CohortUpdate,
) -> AnalyticsCohort:
    """Update a cohort."""
    cohort = get_cohort(db, org_id, cohort_id)
    if not cohort:
        raise ValueError("Cohort not found")

    update_data = data.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(cohort, key, value)

    cohort.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(cohort)
    return cohort


def delete_cohort(
    db: Session,
    org_id: str,
    cohort_id: str,
) -> bool:
    """Delete a cohort."""
    cohort = get_cohort(db, org_id, cohort_id)
    if not cohort:
        raise ValueError("Cohort not found")

    if cohort.is_system:
        raise ValueError("Cannot delete system cohorts")

    db.delete(cohort)
    db.commit()
    return True


def calculate_cohort_retention(
    db: Session,
    org_id: str,
    cohort_id: str,
    period_start: datetime,
    period_end: datetime,
    retention_periods: int = 12,  # months
) -> AnalyticsCohortRetention:
    """Calculate retention metrics for a cohort."""
    cohort = get_cohort(db, org_id, cohort_id)
    if not cohort:
        raise ValueError("Cohort not found")

    # Get users in cohort
    cohort_users = db.scalars(
        select(ProductAnalyticsSession.user_id).where(
            and_(
                ProductAnalyticsSession.organization_id == org_id,
                ProductAnalyticsSession.user_id.isnot(None),
                ProductAnalyticsSession.started_at >= period_start,
                ProductAnalyticsSession.started_at <= period_end,
            )
        ).distinct()
    ).all()

    initial_cohort_size = len(cohort_users)
    retention_metrics = []

    # Calculate retention for each period
    for period in range(retention_periods):
        period_start_date = period_start + timedelta(days=period * 30)
        period_end_date = period_start_date + timedelta(days=30)

        retained_users = db.scalar(
            select(func.count(func.distinct(ProductAnalyticsSession.user_id))).where(
                and_(
                    ProductAnalyticsSession.organization_id == org_id,
                    ProductAnalyticsSession.user_id.in_(cohort_users),
                    ProductAnalyticsSession.started_at >= period_start_date,
                    ProductAnalyticsSession.started_at < period_end_date,
                )
            )
        ) or 0

        retention_rate = (retained_users / initial_cohort_size * 100) if initial_cohort_size > 0 else 0

        retention_metrics.append({
            "period": period,
            "period_start": period_start_date.isoformat(),
            "period_end": period_end_date.isoformat(),
            "retained_users": retained_users,
            "retention_rate": round(retention_rate, 2),
        })

    avg_retention_rate = sum(m["retention_rate"] for m in retention_metrics) / len(retention_metrics) if retention_metrics else 0

    # Create or update result
    result = AnalyticsCohortRetention(
        id=generate_id(),
        cohort_id=cohort_id,
        organization_id=org_id,
        period_start=period_start,
        period_end=period_end,
        retention_metrics=retention_metrics,
        initial_cohort_size=initial_cohort_size,
        avg_retention_rate=avg_retention_rate,
        calculated_at=datetime.now(timezone.utc),
    )

    db.add(result)
    db.commit()
    db.refresh(result)
    return result


# Experiment Operations
def create_experiment(
    db: Session,
    org_id: str,
    user_id: str,
    data: ExperimentCreate,
) -> AnalyticsExperiment:
    """Create a new analytics experiment."""
    # Check for duplicate experiment_key
    existing = db.scalar(
        select(AnalyticsExperiment).where(
            and_(
                AnalyticsExperiment.organization_id == org_id,
                AnalyticsExperiment.experiment_key == data.experiment_key,
            )
        )
    )
    if existing:
        raise ValueError(f"Experiment key '{data.experiment_key}' already exists")

    # Validate traffic allocation
    total_traffic = sum(v.traffic_percentage for v in data.variants)
    if abs(total_traffic - 100.0) > 0.01:
        raise ValueError(f"Total traffic allocation must be 100%, got {total_traffic}%")

    experiment = AnalyticsExperiment(
        id=generate_id(),
        organization_id=org_id,
        experiment_key=data.experiment_key,
        experiment_name=data.experiment_name,
        experiment_description=data.experiment_description,
        experiment_type=data.experiment_type,
        variants=[v.dict() for v in data.variants],
        traffic_allocation=data.traffic_allocation,
        target_criteria=data.target_criteria,
        success_metrics=data.success_metrics,
        status="draft",
        start_date=data.start_date,
        end_date=data.end_date,
        created_by=user_id,
    )

    db.add(experiment)
    db.commit()
    db.refresh(experiment)
    return experiment


def get_experiment(
    db: Session,
    org_id: str,
    experiment_id: str,
) -> Optional[AnalyticsExperiment]:
    """Get an experiment by ID."""
    return db.scalar(
        select(AnalyticsExperiment).where(
            and_(
                AnalyticsExperiment.id == experiment_id,
                AnalyticsExperiment.organization_id == org_id,
            )
        )
    )


def list_experiments(
    db: Session,
    org_id: str,
    status: Optional[str] = None,
    experiment_type: Optional[str] = None,
) -> list[AnalyticsExperiment]:
    """List experiments for an organization."""
    query = select(AnalyticsExperiment).where(
        AnalyticsExperiment.organization_id == org_id
    )

    if status:
        query = query.where(AnalyticsExperiment.status == status)

    if experiment_type:
        query = query.where(AnalyticsExperiment.experiment_type == experiment_type)

    return list(db.scalars(query).all())


def update_experiment(
    db: Session,
    org_id: str,
    experiment_id: str,
    data: ExperimentUpdate,
) -> AnalyticsExperiment:
    """Update an experiment."""
    experiment = get_experiment(db, org_id, experiment_id)
    if not experiment:
        raise ValueError("Experiment not found")

    update_data = data.dict(exclude_unset=True)
    for key, value in update_data.items():
        if key == "variants" and value is not None:
            setattr(experiment, key, [v.dict() if hasattr(v, 'dict') else v for v in value])
        else:
            setattr(experiment, key, value)

    experiment.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(experiment)
    return experiment


def delete_experiment(
    db: Session,
    org_id: str,
    experiment_id: str,
) -> bool:
    """Delete an experiment."""
    experiment = get_experiment(db, org_id, experiment_id)
    if not experiment:
        raise ValueError("Experiment not found")

    db.delete(experiment)
    db.commit()
    return True


def calculate_experiment_results(
    db: Session,
    org_id: str,
    experiment_id: str,
    period_start: datetime,
    period_end: datetime,
) -> AnalyticsExperimentResult:
    """Calculate experiment results for a given period."""
    experiment = get_experiment(db, org_id, experiment_id)
    if not experiment:
        raise ValueError("Experiment not found")

    # Get events in the period
    events = db.scalars(
        select(ProductAnalyticsEvent).where(
            and_(
                ProductAnalyticsEvent.organization_id == org_id,
                ProductAnalyticsEvent.created_at >= period_start,
                ProductAnalyticsEvent.created_at <= period_end,
            )
        )
    ).all()

    # Group events by variant (simplified - in real implementation, would use actual variant assignment)
    variant_metrics = []
    for variant in experiment.variants:
        variant_id = variant.get("variant_id")
        variant_name = variant.get("variant_name")
        traffic_percentage = variant.get("traffic_percentage", 0)

        # Simplified: assume equal distribution for now
        variant_users = len(events) * (traffic_percentage / 100)
        variant_conversions = variant_users * 0.1  # placeholder conversion rate
        conversion_rate = (variant_conversions / variant_users * 100) if variant_users > 0 else 0

        variant_metrics.append({
            "variant_id": variant_id,
            "variant_name": variant_name,
            "users": int(variant_users),
            "conversions": int(variant_conversions),
            "conversion_rate": round(conversion_rate, 2),
            "statistical_significance": 0.95,  # placeholder
        })

    # Determine winner (simplified)
    winner_variant_id = None
    confidence_level = None
    is_significant = False

    if variant_metrics:
        best_variant = max(variant_metrics, key=lambda x: x["conversion_rate"])
        winner_variant_id = best_variant["variant_id"]
        confidence_level = 0.95
        is_significant = True  # placeholder

    # Create or update result
    result = AnalyticsExperimentResult(
        id=generate_id(),
        experiment_id=experiment_id,
        organization_id=org_id,
        period_start=period_start,
        period_end=period_end,
        variant_metrics=variant_metrics,
        winner_variant_id=winner_variant_id,
        confidence_level=confidence_level,
        is_significant=is_significant,
        calculated_at=datetime.now(timezone.utc),
    )

    db.add(result)
    db.commit()
    db.refresh(result)
    return result


# Custom Report Operations
def create_custom_report(
    db: Session,
    org_id: str,
    user_id: str,
    data: CustomReportCreate,
) -> AnalyticsCustomReport:
    """Create a new custom report."""
    # Check for duplicate report_key
    existing = db.scalar(
        select(AnalyticsCustomReport).where(
            and_(
                AnalyticsCustomReport.organization_id == org_id,
                AnalyticsCustomReport.report_key == data.report_key,
            )
        )
    )
    if existing:
        raise ValueError(f"Report key '{data.report_key}' already exists")

    report = AnalyticsCustomReport(
        id=generate_id(),
        organization_id=org_id,
        report_key=data.report_key,
        report_name=data.report_name,
        report_description=data.report_description,
        report_type=data.report_type,
        configuration=data.configuration,
        is_scheduled=data.is_scheduled,
        schedule_cron=data.schedule_cron,
        is_active=True,
        is_public=data.is_public,
        created_by=user_id,
    )

    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def get_custom_report(
    db: Session,
    org_id: str,
    report_id: str,
) -> Optional[AnalyticsCustomReport]:
    """Get a custom report by ID."""
    return db.scalar(
        select(AnalyticsCustomReport).where(
            and_(
                AnalyticsCustomReport.id == report_id,
                AnalyticsCustomReport.organization_id == org_id,
            )
        )
    )


def list_custom_reports(
    db: Session,
    org_id: str,
    report_type: Optional[str] = None,
    is_active: Optional[bool] = None,
    is_public: Optional[bool] = None,
) -> list[AnalyticsCustomReport]:
    """List custom reports for an organization."""
    query = select(AnalyticsCustomReport).where(
        AnalyticsCustomReport.organization_id == org_id
    )

    if report_type:
        query = query.where(AnalyticsCustomReport.report_type == report_type)

    if is_active is not None:
        query = query.where(AnalyticsCustomReport.is_active == is_active)

    if is_public is not None:
        query = query.where(AnalyticsCustomReport.is_public == is_public)

    return list(db.scalars(query).all())


def update_custom_report(
    db: Session,
    org_id: str,
    report_id: str,
    data: CustomReportUpdate,
) -> AnalyticsCustomReport:
    """Update a custom report."""
    report = get_custom_report(db, org_id, report_id)
    if not report:
        raise ValueError("Custom report not found")

    update_data = data.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(report, key, value)

    report.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(report)
    return report


def delete_custom_report(
    db: Session,
    org_id: str,
    report_id: str,
) -> bool:
    """Delete a custom report."""
    report = get_custom_report(db, org_id, report_id)
    if not report:
        raise ValueError("Custom report not found")

    db.delete(report)
    db.commit()
    return True


def execute_custom_report(
    db: Session,
    org_id: str,
    report_id: str,
) -> AnalyticsReportResult:
    """Execute a custom report and store results."""
    report = get_custom_report(db, org_id, report_id)
    if not report:
        raise ValueError("Custom report not found")

    start_time = datetime.now(timezone.utc)

    try:
        # Execute report based on type
        if report.report_type == "funnel":
            # Placeholder - would integrate with funnel calculation
            result_data = {"type": "funnel", "data": "funnel analysis results"}
        elif report.report_type == "cohort":
            # Placeholder - would integrate with cohort retention
            result_data = {"type": "cohort", "data": "cohort retention results"}
        elif report.report_type == "experiment":
            # Placeholder - would integrate with experiment results
            result_data = {"type": "experiment", "data": "experiment results"}
        else:
            # Custom query
            result_data = {"type": "custom", "data": "custom query results"}

        execution_time = int((datetime.now(timezone.utc) - start_time).total_seconds() * 1000)

        result = AnalyticsReportResult(
            id=generate_id(),
            report_id=report_id,
            organization_id=org_id,
            result_data=result_data,
            result_metadata={"execution_time_ms": execution_time},
            executed_at=datetime.now(timezone.utc),
            execution_time_ms=execution_time,
            status="success",
        )

        # Update report last_run_at
        report.last_run_at = datetime.now(timezone.utc)

    except Exception as e:
        execution_time = int((datetime.now(timezone.utc) - start_time).total_seconds() * 1000)
        result = AnalyticsReportResult(
            id=generate_id(),
            report_id=report_id,
            organization_id=org_id,
            result_data={},
            result_metadata={"execution_time_ms": execution_time},
            executed_at=datetime.now(timezone.utc),
            execution_time_ms=execution_time,
            status="failed",
            error_message=str(e),
        )

    db.add(result)
    db.commit()
    db.refresh(result)
    return result
