from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context
from app.database import get_db
from app.renewals.schemas import (
    QBRGenerateResponse,
    RenewalContractCreate,
    RenewalContractOut,
    RenewalContractUpdate,
)
from app.renewals.service import (
    create_renewal,
    generate_qbr_outline,
    list_renewals,
    update_renewal,
)

router = APIRouter(prefix="/renewals", tags=["renewals"])


@router.get("", response_model=list[RenewalContractOut])
def get_renewals(
    stage: str | None = Query(None),
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Retrieve active contracts in the 90/60/30-day renewal pipeline."""
    return list_renewals(session=session, org_id=tenant.organization.id, stage=stage)


@router.post("", response_model=RenewalContractOut, status_code=status.HTTP_201_CREATED)
def post_renewal(
    payload: RenewalContractCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Register a contract for automated renewal tracking and expansion triggers."""
    c = create_renewal(session=session, org_id=tenant.organization.id, payload=payload)
    return RenewalContractOut(
        id=c.id,
        organization_id=c.organization_id,
        lead_id=c.lead_id,
        company_name=None,
        contract_name=c.contract_name,
        annual_value_cents=c.annual_value_cents,
        currency=c.currency,
        start_date=c.start_date,
        renewal_date=c.renewal_date,
        renewal_stage=c.renewal_stage,
        health_score=c.health_score,
        expansion_potential_cents=c.expansion_potential_cents,
        expansion_notes=c.expansion_notes,
        last_qbr_date=c.last_qbr_date,
        days_to_renewal=0,
        created_at=c.created_at,
    )


@router.patch("/{contract_id}", response_model=RenewalContractOut)
def patch_renewal(
    contract_id: str,
    payload: RenewalContractUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Update renewal stage, health score, or expansion opportunity values."""
    c = update_renewal(
        session=session,
        org_id=tenant.organization.id,
        contract_id=contract_id,
        payload=payload,
    )
    if not c:
        raise HTTPException(status_code=404, detail="Renewal contract not found.")
    return RenewalContractOut(
        id=c.id,
        organization_id=c.organization_id,
        lead_id=c.lead_id,
        company_name=None,
        contract_name=c.contract_name,
        annual_value_cents=c.annual_value_cents,
        currency=c.currency,
        start_date=c.start_date,
        renewal_date=c.renewal_date,
        renewal_stage=c.renewal_stage,
        health_score=c.health_score,
        expansion_potential_cents=c.expansion_potential_cents,
        expansion_notes=c.expansion_notes,
        last_qbr_date=c.last_qbr_date,
        days_to_renewal=0,
        created_at=c.created_at,
    )


@router.post("/{contract_id}/generate-qbr", response_model=QBRGenerateResponse)
def post_generate_qbr(
    contract_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Generate an automated Executive QBR deck outline grounded in SLA and health metrics."""
    res = generate_qbr_outline(session=session, org_id=tenant.organization.id, contract_id=contract_id)
    if not res:
        raise HTTPException(status_code=404, detail="Renewal contract not found.")
    return res


@router.get("/health-score/{lead_id}")
def compute_customer_health_score(
    lead_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Computes real multi-signal Customer Health Score from Support, Onboarding, Engagement & Financial activity."""
    from app.commerce.models import Invoice
    from app.customers.models import OnboardingTask, SupportTicket
    from app.events.models import CustomerEvent
    from app.models import Lead

    org_id = tenant.organization.id
    lead = session.scalar(select(Lead).where(Lead.id == lead_id, Lead.organization_id == org_id))
    if not lead:
        raise HTTPException(status_code=404, detail="Customer lead not found.")

    tickets = session.scalars(
        select(SupportTicket).where(SupportTicket.organization_id == org_id, SupportTicket.lead_id == lead_id)
    ).all()
    open_tickets = [t for t in tickets if t.status in ("open", "pending", "in_progress")]
    urgent_tickets = [t for t in open_tickets if t.priority == "urgent"]

    onboarding = session.scalars(
        select(OnboardingTask).where(OnboardingTask.organization_id == org_id, OnboardingTask.lead_id == lead_id)
    ).all()
    onboarding_pct = (
        round((sum(1 for o in onboarding if o.status == "completed") / len(onboarding)) * 100.0, 2)
        if onboarding
        else 100.0
    )

    events_count = len(
        session.scalars(
            select(CustomerEvent).where(CustomerEvent.organization_id == org_id, CustomerEvent.lead_id == lead_id)
        ).all()
    )

    overdue_invoices = session.scalars(
        select(Invoice).where(
            Invoice.organization_id == org_id,
            Invoice.customer_email == (lead.email or ""),
            Invoice.status == "overdue",
        )
    ).all()

    score = 100
    score -= min(len(open_tickets) * 8, 25)
    score -= min(len(urgent_tickets) * 15, 30)
    score -= min(len(overdue_invoices) * 20, 30)
    if onboarding and onboarding_pct < 50:
        score -= 15
    if events_count > 0:
        score = min(100, score + 5)
    score = max(0, min(100, score))

    band = "healthy" if score >= 75 else ("watch" if score >= 50 else "churn_risk")
    return {
        "lead_id": lead_id,
        "health_score": score,
        "health_band": band,
        "signals": {
            "open_tickets": len(open_tickets),
            "urgent_tickets": len(urgent_tickets),
            "onboarding_completion_pct": onboarding_pct,
            "product_events_count": events_count,
            "overdue_invoices": len(overdue_invoices),
        },
    }


@router.get("/revenue-analytics")
def get_renewal_revenue_analytics(
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Observed ARR, MRR, expansion pipeline, at-risk revenue, churned revenue, and NRR %."""
    from app.renewals.models import RenewalContract

    contracts = session.scalars(
        select(RenewalContract).where(RenewalContract.organization_id == tenant.organization.id)
    ).all()

    active = [c for c in contracts if c.renewal_stage != "lost"]
    arr_cents = sum(int(c.annual_value_cents or 0) for c in active)
    expansion_cents = sum(int(c.expansion_potential_cents or 0) for c in active)
    at_risk_cents = sum(
        int(c.annual_value_cents or 0)
        for c in active
        if c.renewal_stage == "churn_risk" or (c.health_score or 0) < 60
    )
    churned_cents = sum(int(c.annual_value_cents or 0) for c in contracts if c.renewal_stage == "lost")
    base_cents = arr_cents + churned_cents
    nrr_pct = round(((arr_cents + expansion_cents - churned_cents) / base_cents) * 100.0, 2) if base_cents > 0 else 100.0

    return {
        "active_contracts": len(active),
        "arr": round(arr_cents / 100.0, 2),
        "mrr": round((arr_cents / 12.0) / 100.0, 2),
        "expansion_pipeline": round(expansion_cents / 100.0, 2),
        "at_risk_revenue": round(at_risk_cents / 100.0, 2),
        "churned_revenue": round(churned_cents / 100.0, 2),
        "net_revenue_retention_pct": nrr_pct,
    }


@router.get("/segments")
def get_customer_segments(
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Customer segmentation by health band and annual revenue tier."""
    from app.renewals.models import RenewalContract

    contracts = session.scalars(
        select(RenewalContract).where(RenewalContract.organization_id == tenant.organization.id)
    ).all()
    by_health = {"healthy": 0, "watch": 0, "churn_risk": 0}
    by_tier = {"enterprise": 0, "mid_market": 0, "smb": 0}
    for c in contracts:
        hs = c.health_score or 0
        if hs >= 75:
            by_health["healthy"] += 1
        elif hs >= 50:
            by_health["watch"] += 1
        else:
            by_health["churn_risk"] += 1

        arr = (c.annual_value_cents or 0) / 100.0
        if arr >= 500000:
            by_tier["enterprise"] += 1
        elif arr >= 100000:
            by_tier["mid_market"] += 1
        else:
            by_tier["smb"] += 1

    return {"total_contracts": len(contracts), "by_health": by_health, "by_revenue_tier": by_tier}


@router.get("/success-plans")
def list_success_plans(
    lead_id: str | None = None,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.renewals.models import SuccessPlanObjective

    stmt = select(SuccessPlanObjective).where(SuccessPlanObjective.organization_id == tenant.organization.id)
    if lead_id:
        stmt = stmt.where(SuccessPlanObjective.lead_id == lead_id)
    rows = session.scalars(stmt.order_by(SuccessPlanObjective.created_at.desc())).all()
    return [
        {
            "id": r.id,
            "lead_id": r.lead_id,
            "contract_id": r.contract_id,
            "title": r.title,
            "target_metric": r.target_metric,
            "current_value": r.current_value,
            "status": r.status,
            "due_date": r.due_date,
        }
        for r in rows
    ]


@router.post("/success-plans", status_code=status.HTTP_201_CREATED)
def create_success_plan(
    payload: dict,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.renewals.models import SuccessPlanObjective

    lead_id = str(payload.get("lead_id") or "").strip()
    title = str(payload.get("title") or "").strip()
    if not lead_id or not title:
        raise HTTPException(status_code=400, detail="lead_id and title are required.")
    obj = SuccessPlanObjective(
        organization_id=tenant.organization.id,
        lead_id=lead_id,
        contract_id=payload.get("contract_id"),
        title=title,
        target_metric=payload.get("target_metric"),
        current_value=payload.get("current_value"),
        status=str(payload.get("status") or "on_track"),
    )
    session.add(obj)
    session.commit()
    session.refresh(obj)
    return {"id": obj.id, "lead_id": obj.lead_id, "title": obj.title, "status": obj.status}


@router.get("/check-ins")
def list_check_ins(
    lead_id: str | None = None,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.renewals.models import CustomerCheckIn

    stmt = select(CustomerCheckIn).where(CustomerCheckIn.organization_id == tenant.organization.id)
    if lead_id:
        stmt = stmt.where(CustomerCheckIn.lead_id == lead_id)
    rows = session.scalars(stmt.order_by(CustomerCheckIn.created_at.desc())).all()
    return [
        {
            "id": r.id,
            "lead_id": r.lead_id,
            "check_in_type": r.check_in_type,
            "summary": r.summary,
            "sentiment": r.sentiment,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/check-ins", status_code=status.HTTP_201_CREATED)
def create_check_in(
    payload: dict,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.renewals.models import CustomerCheckIn

    lead_id = str(payload.get("lead_id") or "").strip()
    summary = str(payload.get("summary") or "").strip()
    if not lead_id or not summary:
        raise HTTPException(status_code=400, detail="lead_id and summary are required.")
    ci = CustomerCheckIn(
        organization_id=tenant.organization.id,
        lead_id=lead_id,
        contract_id=payload.get("contract_id"),
        check_in_type=str(payload.get("check_in_type") or "manual"),
        summary=summary,
        sentiment=str(payload.get("sentiment") or "positive"),
        created_by_user_id=tenant.user.id if tenant.user else None,
    )
    session.add(ci)
    session.commit()
    session.refresh(ci)
    return {"id": ci.id, "lead_id": ci.lead_id, "check_in_type": ci.check_in_type, "sentiment": ci.sentiment}
