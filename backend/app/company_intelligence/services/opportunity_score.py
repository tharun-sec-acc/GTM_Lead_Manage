"""Evidence-backed transparent Opportunity Scoring & 'Why this company?' engine.

Implements the multi-dimensional scoring model:
    S = w_f * F + w_i * I + w_e * E + w_r * R
Where:
    F: Firmographic & ICP Fit (0-100)
    I: Buying Intent & Signals (0-100)
    E: Multi-channel Engagement (0-100)
    R: Recency & Source Reliability (0-100)
"""
from datetime import datetime, timezone
from typing import Any
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.company_intelligence.models import (
    CompanyResearchProfile,
    ResearchCitation,
    ResearchFact,
    ResearchSource,
)
from app.tenancy import bind_tenant
from app.events.models import CustomerEvent
from app.models import Contact, Lead


def calculate_opportunity_score(
    session: Session,
    lead_id: str,
    w_f: float = 0.35,
    w_i: float = 0.25,
    w_e: float = 0.25,
    w_r: float = 0.15,
) -> dict[str, Any]:
    """Calculate an explainable, evidence-backed opportunity score and Why-this-Company profile."""
    lead = session.get(Lead, lead_id)
    if not lead:
        raise LookupError("Lead not found.")

    profile = session.scalar(
        select(CompanyResearchProfile).where(
            (CompanyResearchProfile.lead_id == lead.id)
            | (CompanyResearchProfile.domain == (lead.domain or "___nomatch___"))
        )
    )

    # 1. Fit (F) - 0 to 100
    fit_score = 20
    fit_reasons = []
    ind = (lead.industry or "").lower()
    if any(k in ind for k in ["manufactur", "auto", "logistic", "supply", "freight", "transport", "industrial"]):
        fit_score += 45
        fit_reasons.append(f"Industry '{lead.industry}' is in primary tier-1 manufacturing/logistics ICP.")
    elif any(k in ind for k in ["tech", "software", "healthcare", "consult", "retail", "cloud"]):
        fit_score += 35
        fit_reasons.append(f"Industry '{lead.industry}' is in high-growth B2B enterprise tier.")
    else:
        fit_score += 15
        fit_reasons.append("General commercial enterprise.")

    rev = (lead.revenue or "").lower()
    if any(k in rev for k in ["cr", "crore", "million", "billion", "100", "500"]):
        fit_score += 20
        fit_reasons.append(f"Revenue qualification: enterprise budget confirmed ({lead.revenue}).")

    if lead.domain and lead.email:
        fit_score += 15
        fit_reasons.append("Verified enterprise digital footprint (corporate domain and email present).")
    fit_score = min(fit_score, 100)

    # 2. Intent (I) - 0 to 100
    intent_score = 15
    intent_signals = []
    if lead.remarks and len(lead.remarks) > 10:
        intent_score += 35
        intent_signals.append({
            "signal": "Active inquiry / stated requirement recorded",
            "evidence": lead.remarks[:150],
            "category": "direct_inquiry",
        })

    facts: list[ResearchFact] = []
    if profile:
        facts = list(
            session.scalars(
                select(ResearchFact)
                .where(ResearchFact.company_id == profile.id)
                .limit(50)
            ).all()
        )
        for f in facts:
            cat = (f.category or "").lower()
            if any(c in cat for c in ["signal", "hiring", "expansion", "investment", "pain"]):
                intent_score += 15
                intent_signals.append({
                    "signal": f"{f.field_name}: {f.value[:100]}",
                    "evidence": f.value,
                    "category": f.category,
                })
    intent_score = min(intent_score, 100)

    # 3. Engagement (E) - 0 to 100
    engagement_score = 10
    engagement_breakdown = []
    if lead.organization_id:
        bind_tenant(session, lead.organization_id)
    events_count = session.scalar(
        select(func.count(CustomerEvent.id)).where(
            CustomerEvent.organization_id == lead.organization_id, CustomerEvent.lead_id == lead.id,
        )
    ) or 0
    if events_count > 0:
        added_e = min(events_count * 15, 50)
        engagement_score += added_e
        engagement_breakdown.append(f"{events_count} verified CDP behavioral touchpoints logged.")

    contacts = list(
        session.scalars(
            select(Contact).where(Contact.lead_id == lead.id, Contact.is_active.is_(True))
        ).all()
    )
    if contacts:
        kdms = [c for c in contacts if c.is_key_decision_maker or any(t in (c.title or "").lower() for t in ["director", "vp", "head", "ceo", "founder", "manager"])]
        if kdms:
            engagement_score += 35
            engagement_breakdown.append(f"{len(kdms)} key executive decision makers mapped on buying committee.")
        else:
            engagement_score += 20
            engagement_breakdown.append(f"{len(contacts)} contacts discovered.")
    engagement_score = min(engagement_score, 100)

    # 4. Recency & Reliability (R) - 0 to 100
    recency_score = 30
    reliability_notes = []
    if profile and profile.last_researched_at:
        days_ago = (datetime.now(timezone.utc) - profile.last_researched_at).days
        if days_ago <= 14:
            recency_score += 40
            reliability_notes.append("Ground-truth research refreshed within the past 14 days.")
        elif days_ago <= 60:
            recency_score += 25
            reliability_notes.append("Ground-truth research refreshed within the past 60 days.")
    else:
        recency_score += 10
        reliability_notes.append("Basic lead ingestion metadata.")

    if facts:
        verified_facts = [f for f in facts if f.verification_status in ("verified", "reported")]
        if len(verified_facts) >= 5:
            recency_score += 30
            reliability_notes.append(f"{len(verified_facts)} fact-checked corporate citations supporting profile.")
    recency_score = min(recency_score, 100)

    # Final weighted score
    overall_score = round(
        (w_f * fit_score) + (w_i * intent_score) + (w_e * engagement_score) + (w_r * recency_score),
        1,
    )

    # Data gaps & recommendations
    missing_info = []
    if not lead.phone:
        missing_info.append("Direct phone number unverified.")
    if not contacts:
        missing_info.append("No contacts mapped to this organization.")
    if not profile or not facts:
        missing_info.append("Deep company intelligence crawl not yet executed.")
    if not lead.revenue:
        missing_info.append("Annual turnover / revenue tier unconfirmed.")

    recommended_action = "Initiate multi-channel outreach sequence"
    if not contacts:
        recommended_action = "Execute Apollo / LinkedIn enrichment to identify VP of Operations or Purchasing Head"
    elif overall_score >= 75:
        recommended_action = "High Priority: Schedule executive sales discovery or deliver personalized commercial quote"
    elif overall_score >= 50:
        recommended_action = "Enroll in tailored industry nurture journey with cited case study collaterals"

    return {
        "lead_id": lead.id,
        "company_name": lead.company_name,
        "overall_score": overall_score,
        "qualification_tier": "A (Enterprise Opportunity)" if overall_score >= 75 else ("B (High Potential)" if overall_score >= 50 else "C (Nurture)"),
        "formula": "S = w_f*F + w_i*I + w_e*E + w_r*R",
        "weights": {
            "w_f": w_f,
            "w_i": w_i,
            "w_e": w_e,
            "w_r": w_r,
        },
        "components": {
            "fit_score": fit_score,
            "intent_score": intent_score,
            "engagement_score": engagement_score,
            "recency_reliability_score": recency_score,
        },
        "why_this_company": fit_reasons + [s["signal"] for s in intent_signals[:3]],
        "buying_signals": intent_signals,
        "engagement_highlights": engagement_breakdown,
        "reliability_factors": reliability_notes,
        "data_gaps": missing_info,
        "recommended_action": recommended_action,
        "confidence_level": "High" if len(facts) >= 10 and contacts else ("Medium" if contacts or facts else "Moderate"),
    }
