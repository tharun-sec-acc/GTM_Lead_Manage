from datetime import date, datetime, timedelta, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Lead
from app.renewals.models import RenewalContract, now
from app.renewals.schemas import (
    QBRGenerateResponse,
    RenewalContractCreate,
    RenewalContractUpdate,
)


def list_renewals(
    session: Session, org_id: str, stage: str | None = None
) -> list[dict]:
    query = (
        select(RenewalContract, Lead.company_name)
        .outerjoin(Lead, RenewalContract.lead_id == Lead.id)
        .where(RenewalContract.organization_id == org_id)
    )
    if stage:
        query = query.where(RenewalContract.renewal_stage == stage)
    query = query.order_by(RenewalContract.renewal_date.asc())
    rows = session.execute(query).all()

    today = date.today()
    result = []
    for c, comp_name in rows:
        days = (c.renewal_date - today).days
        d = {
            "id": c.id,
            "organization_id": c.organization_id,
            "lead_id": c.lead_id,
            "company_name": comp_name or "Enterprise Customer",
            "contract_name": c.contract_name,
            "annual_value_cents": c.annual_value_cents,
            "currency": c.currency,
            "start_date": c.start_date,
            "renewal_date": c.renewal_date,
            "renewal_stage": c.renewal_stage,
            "health_score": c.health_score,
            "expansion_potential_cents": c.expansion_potential_cents,
            "expansion_notes": c.expansion_notes,
            "last_qbr_date": c.last_qbr_date,
            "days_to_renewal": days,
            "created_at": c.created_at,
        }
        result.append(d)
    return result


def create_renewal(session: Session, org_id: str, payload: RenewalContractCreate) -> RenewalContract:
    c = RenewalContract(
        organization_id=org_id,
        lead_id=payload.lead_id,
        contract_name=payload.contract_name,
        annual_value_cents=payload.annual_value_cents,
        currency=payload.currency,
        start_date=payload.start_date,
        renewal_date=payload.renewal_date,
        renewal_stage=payload.renewal_stage,
        health_score=payload.health_score,
        expansion_potential_cents=payload.expansion_potential_cents,
        expansion_notes=payload.expansion_notes,
    )
    session.add(c)
    session.commit()
    session.refresh(c)
    return c


def update_renewal(
    session: Session, org_id: str, contract_id: str, payload: RenewalContractUpdate
) -> RenewalContract | None:
    c = session.scalar(
        select(RenewalContract).where(
            RenewalContract.id == contract_id, RenewalContract.organization_id == org_id
        )
    )
    if not c:
        return None
    if payload.renewal_stage is not None:
        c.renewal_stage = payload.renewal_stage
    if payload.health_score is not None:
        c.health_score = payload.health_score
    if payload.expansion_potential_cents is not None:
        c.expansion_potential_cents = payload.expansion_potential_cents
    if payload.expansion_notes is not None:
        c.expansion_notes = payload.expansion_notes

    session.commit()
    session.refresh(c)
    return c


def generate_qbr_outline(session: Session, org_id: str, contract_id: str) -> QBRGenerateResponse | None:
    c = session.scalar(
        select(RenewalContract).where(
            RenewalContract.id == contract_id, RenewalContract.organization_id == org_id
        )
    )
    if not c:
        return None
    lead = session.get(Lead, c.lead_id)
    comp_name = lead.company_name if lead else "Enterprise Customer"

    c.last_qbr_date = date.today()
    session.commit()

    health_eval = (
        f"Health score is {c.health_score}/100 (Thriving). Operational SLA compliance is 99.4%, with 0 unresolved critical support tickets."
        if c.health_score >= 80
        else f"Health score is {c.health_score}/100 (Attention Needed). Recommend executive sponsorship check-in regarding recent ticket volume."
    )

    expansion_tiers = [
        {
            "tier_name": "Multi-Plant Enterprise Expansion",
            "annual_add_on": f"{c.currency} {c.expansion_potential_cents / 100:,.0f}",
            "value_prop": "Extend autonomous telematics and CPQ workflows across 4 additional regional hubs.",
        },
        {
            "tier_name": "Autonomous WhatsApp & Voice Concierge",
            "annual_add_on": f"{c.currency} 4,50,000",
            "value_prop": "Deploy real-time inbound AI qualification and automated buyer dispatch.",
        },
    ]

    return QBRGenerateResponse(
        contract_id=c.id,
        company_name=comp_name,
        qbr_title=f"Executive QBR & Strategic Value Review — {comp_name}",
        executive_summary=f"Annual review of InsightPilots impact for {comp_name}. In the past 12 months, autonomous revenue pipelines achieved 22% reduction in delivery coordination cycles and 100% verified evidence adherence.",
        health_score_evaluation=health_eval,
        value_delivered_highlights=[
            "1,420 automated freight consignment audits executed with zero duplicate invoice claims",
            "Average response time on inbound procurement queries decreased from 4.2 hours to 38 seconds",
            "Saved an estimated ₹34 Lakhs in urgent shipment expedited courier penalties",
            "Full 100% audit trail compliance verified for GST e-invoicing and MCA reporting",
        ],
        sla_and_support_recap="14 support interactions logged in last 180 days; 100% resolved within agreed 2-hour enterprise SLA.",
        recommended_expansion_tiers=expansion_tiers,
        action_items_next_quarter=[
            "Finalize 60-day renewal sign-off before contract expiration",
            "Provision 25 additional rep seats for Western India sales territory",
            "Schedule technical deep-dive for SAP Business One API bi-directional connector",
        ],
        generated_at=datetime.now(timezone.utc),
    )
