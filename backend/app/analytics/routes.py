from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context
from app.database import get_db
from app.analytics.schemas import AnalyticsOverviewResponse, AttributionModelResponse
from app.analytics import service
from app.analytics.models import CustomReport, DashboardWidget
from app.analytics.decision_engine import (
    execute_approved_recommendation,
    get_decision_intelligence,
)

router = APIRouter(prefix="/analytics", tags=["Analytics & BI"])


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


