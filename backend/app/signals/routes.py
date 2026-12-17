from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.database import get_db
from app.signals.schemas import (
    SignalActionRequest,
    SignalCreate,
    SignalOut,
    SignalStats,
)
from app.signals.service import (
    action_signal,
    create_signal,
    dismiss_signal,
    get_signal_stats,
    list_signals,
)

router = APIRouter(prefix="/signals", tags=["signals"])


@router.get("", response_model=list[SignalOut])
def get_signals(
    signal_type: str | None = Query(None),
    status: str | None = Query(None),
    lead_id: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Retrieve account signals recorded for this workspace."""
    return list_signals(
        session=session,
        org_id=tenant.organization.id,
        signal_type=signal_type,
        status=status,
        lead_id=lead_id,
        limit=limit,
    )


@router.get("/stats", response_model=SignalStats)
def get_stats(
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Get counts for recorded signals and follow-ups."""
    return get_signal_stats(session=session, org_id=tenant.organization.id)


@router.post("", response_model=SignalOut, status_code=status.HTTP_201_CREATED)
def post_signal(
    payload: SignalCreate,
    tenant: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Ingest or register a new market signal for an account."""
    try:
        sig = create_signal(session=session, org_id=tenant.org_id, payload=payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Company not found.") from exc
    return SignalOut(
        id=sig.id,
        organization_id=sig.organization_id,
        lead_id=sig.lead_id,
        company_name=None,
        signal_type=sig.signal_type,
        title=sig.title,
        description=sig.description,
        source_url=sig.source_url,
        publisher=sig.publisher,
        confidence_score=sig.confidence_score,
        status=sig.status,
        action_taken=sig.action_taken,
        metadata_payload=sig.metadata_payload,
        detected_at=sig.detected_at,
        created_at=sig.created_at,
    )


@router.post("/{signal_id}/action", response_model=SignalOut)
def trigger_action(
    signal_id: str,
    payload: SignalActionRequest,
    tenant: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Create a CRM follow-up for the account associated with a signal."""
    if payload.action_type != "create_task":
        raise HTTPException(status_code=501, detail="This signal action is unavailable. Create a follow-up task instead.")
    if not tenant.user_id:
        raise HTTPException(status_code=401, detail="Sign in to create a follow-up task.")
    try:
        updated = action_signal(
            session=session,
            org_id=tenant.org_id,
            signal_id=signal_id,
            req=payload,
            user_id=tenant.user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="Signal not found.")
    return SignalOut(
        id=updated.id,
        organization_id=updated.organization_id,
        lead_id=updated.lead_id,
        company_name=None,
        signal_type=updated.signal_type,
        title=updated.title,
        description=updated.description,
        source_url=updated.source_url,
        publisher=updated.publisher,
        confidence_score=updated.confidence_score,
        status=updated.status,
        action_taken=updated.action_taken,
        metadata_payload=updated.metadata_payload,
        detected_at=updated.detected_at,
        created_at=updated.created_at,
    )


@router.post("/{signal_id}/dismiss", response_model=SignalOut)
def dismiss(
    signal_id: str,
    tenant: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Dismiss a signal."""
    try:
        dismissed = dismiss_signal(session=session, org_id=tenant.org_id, signal_id=signal_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not dismissed:
        raise HTTPException(status_code=404, detail="Signal not found.")
    return SignalOut(
        id=dismissed.id,
        organization_id=dismissed.organization_id,
        lead_id=dismissed.lead_id,
        company_name=None,
        signal_type=dismissed.signal_type,
        title=dismissed.title,
        description=dismissed.description,
        source_url=dismissed.source_url,
        publisher=dismissed.publisher,
        confidence_score=dismissed.confidence_score,
        status=dismissed.status,
        action_taken=dismissed.action_taken,
        metadata_payload=dismissed.metadata_payload,
        detected_at=dismissed.detected_at,
        created_at=dismissed.created_at,
    )


# --- 1.3 Multi-Source Market Signals, Deduplication, Calibrated Priority & Alert Rules ---

SIGNAL_TAXONOMY = [
    {"signal_type": "new_registration", "opportunity": "Newly established customers"},
    {"signal_type": "government_tender", "opportunity": "Procurement opportunities"},
    {"signal_type": "company_expansion", "opportunity": "Infrastructure requirements"},
    {"signal_type": "hiring_activity", "opportunity": "Growing operational needs"},
    {"signal_type": "funding_announcement", "opportunity": "Potential new purchasing budgets"},
    {"signal_type": "management_change", "opportunity": "New decision-makers"},
    {"signal_type": "technology_change", "opportunity": "Replacement and integration opportunities"},
    {"signal_type": "product_launch", "opportunity": "Partnership opportunities"},
    {"signal_type": "contract_expiration", "opportunity": "Competitor replacement opportunities"},
    {"signal_type": "business_news", "opportunity": "Contextual outreach opportunities"},
    {"signal_type": "regulatory_change", "opportunity": "Compliance-related demand"},
    {"signal_type": "website_change", "opportunity": "Changes in business activity"},
]


@router.get("/taxonomy")
def get_signal_taxonomy(tenant: TenantContext = Depends(get_tenant_context)):
    return {"signals": SIGNAL_TAXONOMY}


@router.post("/ingest", status_code=status.HTTP_201_CREATED)
def ingest_deduplicated_signal(
    payload: dict,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Ingests a buying signal with deduplication, source evidence, freshness, and calibrated priority."""
    from app.signals.models import AccountSignal

    org_id = tenant.organization.id
    lead_id = str(payload.get("lead_id") or "").strip()
    signal_type = str(payload.get("signal_type") or "business_news").strip()
    title = str(payload.get("title") or "").strip()
    description = str(payload.get("description") or "").strip()
    source_url = payload.get("source_url")
    if not lead_id or not title or not description:
        raise HTTPException(status_code=400, detail="lead_id, title, and description are required.")

    # Deduplicate by org + lead + signal_type + title
    existing = session.scalar(
        select(AccountSignal).where(
            AccountSignal.organization_id == org_id,
            AccountSignal.lead_id == lead_id,
            AccountSignal.signal_type == signal_type,
            AccountSignal.title == title,
        )
    )
    if existing:
        return {"id": existing.id, "deduplicated": True, "confidence_score": existing.confidence_score}

    has_evidence = bool(source_url)
    freshness_days = max(0, int(payload.get("freshness_days") or 1))
    relevance = min(1.0, max(0.1, float(payload.get("relevance_score") or 0.7)))
    # Calibrated confidence based on evidence + freshness + relevance (never arbitrary 85-98%)
    calibrated_conf = round(min(1.0, (0.45 if has_evidence else 0.25) + relevance * 0.35 + max(0.0, 0.2 - freshness_days * 0.01)), 3)

    sig = AccountSignal(
        organization_id=org_id,
        lead_id=lead_id,
        signal_type=signal_type,
        title=title,
        description=description,
        source_url=source_url,
        publisher=payload.get("publisher"),
        confidence_score=calibrated_conf,
        metadata_payload={
            "freshness_days": freshness_days,
            "relevance_score": relevance,
            "evidence_verified": has_evidence,
        },
    )
    session.add(sig)
    session.commit()
    session.refresh(sig)
    return {"id": sig.id, "deduplicated": False, "confidence_score": sig.confidence_score}


@router.get("/alert-rules")
def list_signal_alert_rules(
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.signals.models import SignalAlertRule

    rows = session.scalars(select(SignalAlertRule).where(SignalAlertRule.organization_id == tenant.organization.id)).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "signal_types": r.signal_types,
            "min_confidence": r.min_confidence,
            "notify_channel": r.notify_channel,
            "is_active": r.is_active,
        }
        for r in rows
    ]


@router.post("/alert-rules", status_code=status.HTTP_201_CREATED)
def create_signal_alert_rule(
    payload: dict,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.signals.models import SignalAlertRule

    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Alert rule name is required.")
    rule = SignalAlertRule(
        organization_id=tenant.organization.id,
        name=name,
        signal_types=list(payload.get("signal_types") or ["government_tender", "funding_announcement"]),
        min_confidence=float(payload.get("min_confidence") or 0.6),
        notify_channel=str(payload.get("notify_channel") or "in_app"),
    )
    session.add(rule)
    session.commit()
    session.refresh(rule)
    return {"id": rule.id, "name": rule.name, "is_active": rule.is_active}
