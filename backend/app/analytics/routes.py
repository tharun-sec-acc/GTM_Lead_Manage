from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import Response
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Any
import logging

from app.auth.dependencies import TenantContext, get_tenant_context
from app.database import get_db
from app.analytics.schemas import AnalyticsOverviewResponse, AttributionModelResponse
from app.analytics import service
from app.analytics.models import CustomReport, DashboardWidget
from app.analytics.decision_engine import (
    execute_approved_recommendation,
    get_decision_intelligence,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/analytics", tags=["Analytics & BI"])


# ============================================================================
# User Behavior Analytics - Request Models
# ============================================================================

class AnalyticsEvent(BaseModel):
    event_id: str = Field(..., description="Client-generated event ID for idempotency")
    event_name: str = Field(..., description="Event name (page_view, button_click, etc.)")
    page: str | None = Field(None, description="Page path")
    component: str | None = Field(None, description="Component/feature name")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Additional event data")
    timestamp: str | None = Field(None, description="Event timestamp")


class AnalyticsSessionUpdate(BaseModel):
    session_id: str = Field(..., description="Session ID")
    page_views: int | None = Field(None, description="Number of page views")
    interactions: int | None = Field(None, description="Number of interactions")
    errors: int | None = Field(None, description="Number of errors")
    active_duration: int | None = Field(None, description="Active duration in seconds")
    device_type: str | None = Field(None, description="Device type")
    browser: str | None = Field(None, description="Browser name")
    operating_system: str | None = Field(None, description="OS name")
    screen_width: int | None = Field(None, description="Screen width")
    screen_height: int | None = Field(None, description="Screen height")
    entry_page: str | None = Field(None, description="Entry page")
    exit_page: str | None = Field(None, description="Exit page")
    is_returning: bool | None = Field(None, description="Whether user is returning")


class AnalyticsBatchRequest(BaseModel):
    session_id: str = Field(..., description="Session ID")
    events: list[AnalyticsEvent] = Field(..., description="List of events to track")
    session_update: AnalyticsSessionUpdate | None = Field(None, description="Session update data")


class AnalyticsPreferencesUpdate(BaseModel):
    analytics_enabled: bool | None = Field(None, description="Enable/disable analytics")
    replay_enabled: bool | None = Field(None, description="Enable/disable session replay")


@router.get("/overview", response_model=AnalyticsOverviewResponse)
def get_analytics_overview(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.get_analytics_overview(db, tenant.organization_id)


@router.get("/communications")
def get_communication_analytics(
    days: int = 30,
    channel: str | None = None,
    agent_id: str | None = None,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Omnichannel + voice analytics. Simulated calls are excluded from
    PSTN metrics and reported separately."""
    from app.analytics import comms
    return comms.communication_analytics(
        db, tenant.organization_id, days=min(max(days, 1), 365),
        channel=channel, agent_id=agent_id)


@router.get("/attribution", response_model=AttributionModelResponse)
def get_revenue_attribution(
    model: str = "first_touch",
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Multi-touch revenue attribution across first-touch, last-touch, linear, position-based, and time-decay."""
    return service.calculate_revenue_attribution(db, tenant.organization_id, model=model)


@router.post("/ask-insightpilots")
@router.post("/ask-insightpilots", include_in_schema=False)
def post_ask_insightpilots(
    payload: dict,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Natural Language 'Ask InsightPilots' RevOps Analyst for pipeline queries, diagnostics, and QBR outlines."""
    prompt = payload.get("prompt", "")
    return service.ask_insightpilots_revops_analyst(db, tenant.organization_id, prompt)


@router.get("/decision-intelligence")
def get_central_decision_intelligence(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Central Business Intelligence Engine separating observed facts from AI recommendations."""
    return get_decision_intelligence(db, tenant.organization_id)


@router.post("/decision-intelligence/execute")
def execute_central_decision_action(
    payload: dict,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Execute a human-approved Next Best Action recommended by the Decision Intelligence Engine."""
    try:
        return execute_approved_recommendation(db, tenant.organization_id, tenant.user_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- 1.17 Custom Report Builder, Drag-and-Drop Widgets, Cohorts, Team Comparisons & CSV Exports ---


def _execute_custom_report(db: Session, org_id: str, report: CustomReport) -> dict:
    from app.commerce.models import Invoice
    from app.crm.models import Opportunity
    from app.customers.models import SupportTicket
    from app.models import Lead

    entity = report.entity
    rows: list[dict] = []
    if entity == "leads":
        items = db.scalars(select(Lead).where(Lead.organization_id == org_id)).all()
        rows = [
            {
                "id": l.id,
                "company_name": l.company_name,
                "source": l.source,
                "lifecycle_stage": l.lifecycle_stage,
                "score": l.score or 0,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in items
        ]
    elif entity == "invoices":
        items = db.scalars(select(Invoice).where(Invoice.organization_id == org_id)).all()
        rows = [
            {
                "id": i.id,
                "invoice_number": i.invoice_number,
                "customer_name": i.customer_name,
                "status": i.status,
                "amount": float(i.amount or 0),
                "currency": i.currency,
            }
            for i in items
        ]
    elif entity == "tickets":
        items = db.scalars(select(SupportTicket).where(SupportTicket.organization_id == org_id)).all()
        rows = [
            {
                "id": t.id,
                "ticket_number": t.ticket_number,
                "subject": t.subject,
                "priority": t.priority,
                "status": t.status,
                "csat_score": t.csat_score,
            }
            for t in items
        ]
    else:
        items = db.scalars(select(Opportunity).where(Opportunity.organization_id == org_id)).all()
        rows = [
            {
                "id": o.id,
                "title": o.title,
                "status": o.status,
                "amount": float(o.amount or 0),
                "probability": o.probability or 0,
                "is_won": bool(o.is_won),
            }
            for o in items
        ]

    total_amount = sum(float(r.get("amount") or 0) for r in rows)
    return {
        "report_id": report.id,
        "name": report.name,
        "entity": entity,
        "row_count": len(rows),
        "summary": {"total_rows": len(rows), "total_amount": round(total_amount, 2)},
        "rows": rows,
    }


@router.get("/reports")
def list_custom_reports(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(CustomReport)
        .where(CustomReport.organization_id == tenant.organization_id)
        .order_by(CustomReport.created_at.desc())
    ).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "entity": r.entity,
            "metrics": r.metrics,
            "dimensions": r.dimensions,
            "filters": r.filters,
            "schedule_cron": r.schedule_cron,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/reports", status_code=status.HTTP_201_CREATED)
def create_custom_report(
    payload: dict,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Report name is required.")
    report = CustomReport(
        organization_id=tenant.organization_id,
        created_by_user_id=tenant.user_id,
        name=name,
        entity=str(payload.get("entity") or "opportunities"),
        metrics=list(payload.get("metrics") or ["count"]),
        dimensions=list(payload.get("dimensions") or ["status"]),
        filters=dict(payload.get("filters") or {}),
        schedule_cron=payload.get("schedule_cron"),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return {"id": report.id, "name": report.name, "entity": report.entity}


@router.post("/reports/{report_id}/run")
def run_custom_report(
    report_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    report = db.scalar(
        select(CustomReport).where(
            CustomReport.id == report_id,
            CustomReport.organization_id == tenant.organization_id,
        )
    )
    if not report:
        raise HTTPException(status_code=404, detail="Custom report not found.")
    return _execute_custom_report(db, tenant.organization_id, report)


@router.get("/reports/{report_id}/export.csv")
def export_custom_report_csv(
    report_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    import csv
    import io

    report = db.scalar(
        select(CustomReport).where(
            CustomReport.id == report_id,
            CustomReport.organization_id == tenant.organization_id,
        )
    )
    if not report:
        raise HTTPException(status_code=404, detail="Custom report not found.")
    result = _execute_custom_report(db, tenant.organization_id, report)
    rows = result["rows"]
    buf = io.StringIO()
    if rows:
        writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    else:
        buf.write("empty\n")
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="report_{report.id}.csv"'},
    )


@router.get("/widgets")
def list_dashboard_widgets(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(DashboardWidget)
        .where(DashboardWidget.organization_id == tenant.organization_id)
        .order_by(DashboardWidget.position_y.asc(), DashboardWidget.position_x.asc())
    ).all()
    return [
        {
            "id": w.id,
            "title": w.title,
            "widget_type": w.widget_type,
            "metric_key": w.metric_key,
            "position_x": w.position_x,
            "position_y": w.position_y,
            "width": w.width,
            "height": w.height,
            "config": w.config,
        }
        for w in rows
    ]


@router.post("/widgets", status_code=status.HTTP_201_CREATED)
def save_dashboard_widget(
    payload: dict,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    title = str(payload.get("title") or "").strip()
    metric_key = str(payload.get("metric_key") or "").strip()
    if not title or not metric_key:
        raise HTTPException(status_code=400, detail="title and metric_key are required.")
    widget = DashboardWidget(
        organization_id=tenant.organization_id,
        user_id=tenant.user_id,
        title=title,
        widget_type=str(payload.get("widget_type") or "kpi"),
        metric_key=metric_key,
        position_x=int(payload.get("position_x") or 0),
        position_y=int(payload.get("position_y") or 0),
        width=int(payload.get("width") or 4),
        height=int(payload.get("height") or 2),
        config=dict(payload.get("config") or {}),
    )
    db.add(widget)
    db.commit()
    db.refresh(widget)
    return {"id": widget.id, "title": widget.title, "metric_key": widget.metric_key}


@router.get("/cohorts")
def get_cohort_analysis(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Monthly lead acquisition-to-customer conversion cohort analysis."""
    from app.models import Lead

    leads = db.scalars(select(Lead).where(Lead.organization_id == tenant.organization_id)).all()
    cohorts: dict[str, dict] = {}
    for lead in leads:
        month = lead.created_at.strftime("%Y-%m") if lead.created_at else "unknown"
        bucket = cohorts.setdefault(month, {"cohort_month": month, "acquired": 0, "qualified": 0, "converted": 0})
        bucket["acquired"] += 1
        if lead.lifecycle_stage in ("qualified", "opportunity", "customer"):
            bucket["qualified"] += 1
        if lead.lifecycle_stage == "customer":
            bucket["converted"] += 1

    result = []
    for bucket in sorted(cohorts.values(), key=lambda x: x["cohort_month"]):
        acq = bucket["acquired"]
        bucket["conversion_rate_pct"] = round((bucket["converted"] / acq) * 100.0, 2) if acq else 0.0
        result.append(bucket)
    return {"cohorts": result}


@router.get("/team-comparison")
def get_team_comparison(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Compare sales reps across open pipeline, closed-won revenue, and opportunity counts."""
    from app.crm.models import Opportunity
    from app.models import OrganizationMember, User

    users = {
        u.id: u.full_name or u.email
        for u in db.scalars(
            select(User)
            .join(OrganizationMember, OrganizationMember.user_id == User.id)
            .where(OrganizationMember.organization_id == tenant.organization_id)
        ).all()
    }
    opps = db.scalars(select(Opportunity).where(Opportunity.organization_id == tenant.organization_id)).all()
    by_owner: dict[str, dict] = {}
    for o in opps:
        uid = o.owner_id or "unassigned"
        row = by_owner.setdefault(
            uid,
            {
                "owner_id": uid,
                "owner_name": users.get(uid, "Unassigned"),
                "open_pipeline": 0.0,
                "won_revenue": 0.0,
                "total_deals": 0,
            },
        )
        row["total_deals"] += 1
        if o.is_won:
            row["won_revenue"] += float(o.amount or 0)
        elif o.status == "open":
            row["open_pipeline"] += float(o.amount or 0)

    return {"reps": list(by_owner.values())}


# ============================================================================
# User Behavior Analytics - Event Tracking Endpoints
# ============================================================================

@router.post("/track", status_code=status.HTTP_201_CREATED)
def track_events(
    request: AnalyticsBatchRequest,
    db: Session = Depends(get_db),
):
    """Track analytics events (public endpoint for frontend tracking)."""
    try:
        # Convert events to dict format for service
        events_data = [
            {
                "event_id": event.event_id,
                "event_name": event.event_name,
                "page": event.page,
                "component": event.component,
                "metadata": event.metadata,
                "session_id": request.session_id,
            }
            for event in request.events
        ]
        
        # Track events (no user/org context for public tracking)
        tracked_events = service.track_batch_events(db, events_data)
        
        # Update session if provided
        if request.session_update:
            session_data = request.session_update.model_dump(exclude={"session_id"})
            session_data["session_id"] = request.session_id
            service.update_session(db, request.session_id, session_data)
        else:
            service.update_session(db, request.session_id)
        
        db.commit()
        
        return {
            "status": "success",
            "tracked": len(tracked_events),
            "session_id": request.session_id,
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to track events: {str(e)}")


@router.get("/preferences")
def get_preferences(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get user's analytics preferences."""
    from app.analytics.models import ProductAnalyticsPreferences
    
    prefs = db.scalar(
        select(ProductAnalyticsPreferences).where(
            ProductAnalyticsPreferences.user_id == tenant.user_id
        )
    )
    
    if not prefs:
        return {
            "analytics_enabled": True,
            "replay_enabled": False,
        }
    
    return {
        "analytics_enabled": prefs.analytics_enabled,
        "replay_enabled": prefs.replay_enabled,
    }


@router.put("/preferences")
def update_preferences(
    request: AnalyticsPreferencesUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Update user's analytics preferences."""
    from app.analytics.models import ProductAnalyticsPreferences
    
    prefs = db.scalar(
        select(ProductAnalyticsPreferences).where(
            ProductAnalyticsPreferences.user_id == tenant.user_id
        )
    )
    
    if not prefs:
        prefs = ProductAnalyticsPreferences(user_id=tenant.user_id)
        db.add(prefs)
    
    if request.analytics_enabled is not None:
        prefs.analytics_enabled = request.analytics_enabled
    if request.replay_enabled is not None:
        prefs.replay_enabled = request.replay_enabled
    
    db.commit()
    
    return {
        "status": "success",
        "analytics_enabled": prefs.analytics_enabled,
        "replay_enabled": prefs.replay_enabled,
    }


# ============================================================================
# User Behavior Analytics - Dashboard Endpoints (Admin Only)
# ============================================================================

@router.get("/dashboard")
def get_product_analytics_dashboard(
    days: int = Query(7, ge=1, le=90, description="Number of days to analyze"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get product analytics dashboard overview (admin only)."""
    # Check if user is admin
    if tenant.role not in ["admin", "owner"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    # Try cache first
    from app.analytics import cache
    cached_data = cache.get_cached_dashboard(days)
    if cached_data:
        return cached_data
    
    # Fetch from database
    data = service.get_dashboard_overview(db, tenant.organization_id, days)
    
    # Cache the result
    cache.set_cached_dashboard(days, data)
    
    return data


@router.get("/pages")
def get_product_analytics_pages(
    days: int = Query(30, ge=1, le=90, description="Number of days to analyze"),
    limit: int = Query(20, ge=1, le=100, description="Number of pages to return"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get top pages analytics (admin only)."""
    if tenant.role not in ["admin", "owner"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    # Try cache first
    from app.analytics import cache
    cached_data = cache.get_cached_pages(days, limit)
    if cached_data:
        return cached_data
    
    # Fetch from database
    result = {
        "pages": service.get_top_pages(db, tenant.organization_id, days, limit),
        "components": service.get_top_components(db, tenant.organization_id, days, limit),
    }
    
    # Cache the result
    cache.set_cached_pages(days, limit, result)
    
    return result


@router.get("/sessions")
def get_product_analytics_sessions(
    days: int = Query(30, ge=1, le=90, description="Number of days to analyze"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get session statistics (admin only)."""
    if tenant.role not in ["admin", "owner"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    # Try cache first
    from app.analytics import cache
    cached_data = cache.get_cached_sessions(days)
    if cached_data:
        return cached_data
    
    # Fetch from database
    data = service.get_session_stats(db, tenant.organization_id, days)
    
    # Cache the result
    cache.set_cached_sessions(days, data)
    
    return data


@router.get("/errors")
def get_product_analytics_errors(
    days: int = Query(30, ge=1, le=90, description="Number of days to analyze"),
    limit: int = Query(50, ge=1, le=200, description="Number of errors to return"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get error events (admin only)."""
    if tenant.role not in ["admin", "owner"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    # Try cache first
    from app.analytics import cache
    cached_data = cache.get_cached_errors(days, limit)
    if cached_data:
        return cached_data
    
    # Fetch from database
    result = {
        "errors": service.get_error_events(db, tenant.organization_id, days, limit),
    }
    
    # Cache the result
    cache.set_cached_errors(days, limit, result)
    
    return result


@router.get("/forms")
def get_product_analytics_forms(
    days: int = Query(30, ge=1, le=90, description="Number of days to analyze"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get form abandonment statistics (admin only)."""
    if tenant.role not in ["admin", "owner"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    return {
        "forms": service.get_form_abandonment_stats(db, tenant.organization_id, days),
    }


@router.post("/aggregate")
def trigger_aggregation(
    target_date: str | None = None,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Manually trigger daily aggregation (admin only)."""
    if tenant.role not in ["admin", "owner"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    pages_aggregated = service.aggregate_daily_stats(db, target_date)
    
    # Invalidate cache after aggregation
    from app.analytics import cache
    cache.invalidate_dashboard_cache()
    
    return {
        "status": "success",
        "pages_aggregated": pages_aggregated,
        "target_date": target_date or "today",
    }


@router.post("/cleanup")
def trigger_cleanup(
    retention_days: int = Query(90, ge=7, le=365, description="Retention period in days"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Manually trigger data cleanup (admin only)."""
    if tenant.role not in ["admin", "owner"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    deleted_count = service.cleanup_old_events(db, retention_days)
    
    return {
        "status": "success",
        "deleted_records": deleted_count,
        "retention_days": retention_days,
    }


# ============================================================================
# Heatmap & Session Replay Endpoints
# ============================================================================

@router.post("/heatmap")
def track_heatmap_event(
    request: dict,
    db: Session = Depends(get_db),
):
    """Track heatmap events (clicks and scrolls)."""
    try:
        heatmap = service.track_heatmap_event(
            db=db,
            page=request.get("page"),
            x_position=request.get("x_position"),
            y_position=request.get("y_position"),
            event_type=request.get("event_type"),
            session_id=request.get("session_id"),
            org_id=request.get("organization_id"),
            element_selector=request.get("element_selector"),
            scroll_depth=request.get("scroll_depth"),
        )
        
        return {
            "status": "success",
            "heatmap_id": heatmap.id,
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to track heatmap event: {str(e)}")


@router.get("/heatmap/{page}")
def get_heatmap_data(
    page: str,
    days: int = Query(30, ge=1, le=90, description="Number of days to analyze"),
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get heatmap data for a specific page (admin only)."""
    if tenant.role not in ["admin", "owner"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    data = service.get_heatmap_data(db, page, days)
    
    return {
        "page": page,
        "days": days,
        "data": data,
    }


@router.post("/replay")
def store_session_replay(
    request: dict,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Store session replay data (opt-in only)."""
    # Check if user has replay enabled
    from app.analytics.models import ProductAnalyticsPreferences
    
    prefs = db.scalar(
        select(ProductAnalyticsPreferences).where(
            ProductAnalyticsPreferences.user_id == tenant.user_id
        )
    )
    
    if not prefs or not prefs.replay_enabled:
        raise HTTPException(status_code=403, detail="Session replay is not enabled for this user")
    
    try:
        replay = service.store_session_replay(
            db=db,
            session_id=request.get("session_id"),
            user_id=tenant.user_id,
            org_id=tenant.organization_id,
            replay_data=request.get("replay_data"),
            duration_seconds=request.get("duration_seconds"),
            page_count=request.get("page_count"),
            interaction_count=request.get("interaction_count"),
        )
        
        return {
            "status": "success",
            "replay_id": replay.id,
            "expires_at": replay.expires_at.isoformat(),
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to store session replay: {str(e)}")


@router.get("/replay/{session_id}")
def get_session_replay(
    session_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get session replay data (admin only)."""
    if tenant.role not in ["admin", "owner"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    replay = service.get_session_replay(db, session_id)
    
    if not replay:
        raise HTTPException(status_code=404, detail="Session replay not found or expired")
    
    return {
        "session_id": replay.session_id,
        "duration_seconds": replay.duration_seconds,
        "page_count": replay.page_count,
        "interaction_count": replay.interaction_count,
        "masked_sensitive_data": replay.masked_sensitive_data,
        "created_at": replay.created_at.isoformat(),
        "replay_data": replay.replay_data,
    }


# ============================================================================
# AI-Powered Improvement Insights
# ============================================================================

@router.get("/insights/weekly")
def get_weekly_insights(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get AI-generated weekly UX improvement insights (admin only)."""
    if tenant.role not in ["admin", "owner"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    # Try cache first
    from app.analytics import insights as insights_module
    cached_insights = insights_module.get_cached_insights(db, tenant.organization_id)
    if cached_insights:
        return cached_insights
    
    # Generate new insights
    try:
        insights_data = insights_module.generate_weekly_insights(db, tenant.organization_id)
        
        # Cache the results
        insights_module.cache_insights(insights_data, tenant.organization_id)
        
        return insights_data
    except Exception as e:
        logger.error(f"Failed to generate weekly insights: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to generate insights: {str(e)}")


@router.post("/insights/generate")
def generate_insights_now(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Manually trigger insight generation (admin only)."""
    if tenant.role not in ["admin", "owner"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    try:
        from app.analytics import insights as insights_module
        insights_data = insights_module.generate_weekly_insights(db, tenant.organization_id)
        
        # Cache the results
        insights_module.cache_insights(insights_data, tenant.organization_id)
        
        return {
            "status": "success",
            "insights": insights_data,
        }
    except Exception as e:
        logger.error(f"Failed to generate insights: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to generate insights: {str(e)}")


# ============================================================================
# Analytics Health & Metrics
# ============================================================================

@router.get("/health")
def analytics_health_check(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Check analytics system health (admin only)."""
    if tenant.role not in ["admin", "owner"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    from app.analytics import cache
    
    health_status = {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": {},
    }
    
    # Check database connectivity
    try:
        from app.analytics.models import ProductAnalyticsEvent
        db.scalar(select(func.count(ProductAnalyticsEvent.id)).limit(1))
        health_status["checks"]["database"] = "ok"
    except Exception as e:
        health_status["checks"]["database"] = f"error: {str(e)}"
        health_status["status"] = "degraded"
    
    # Check Redis connectivity
    try:
        r = cache.get_redis()
        r.ping()
        health_status["checks"]["redis"] = "ok"
    except Exception as e:
        health_status["checks"]["redis"] = f"error: {str(e)}"
        health_status["status"] = "degraded"
    
    # Get cache metrics
    try:
        metrics = cache.get_analytics_metrics()
        health_status["checks"]["cache_metrics"] = metrics
    except Exception as e:
        health_status["checks"]["cache_metrics"] = f"error: {str(e)}"
    
    return health_status


