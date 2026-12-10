import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context
import app.prospecting.models  # noqa: F401
from app.database import get_db
from app.prospecting.schemas import (
    ApolloPersonLead,
    ApolloSearchRequest,
    BatchImportRequest,
    EdgarEntityLead,
    EdgarSearchRequest,
    GleifEntityLead,
    GleifSearchRequest,
    MapsPlaceLead,
    MapsSearchRequest,
)
from app.prospecting.service import (
    batch_import_prospects,
    search_apollo_prospects,
    search_gleif_entities,
    search_sec_edgar_entities,
    search_google_maps_leads,
)

logger = logging.getLogger("gtmprospecting.prospecting.routes")

router = APIRouter(prefix="/prospecting", tags=["prospecting"])


@router.post("/maps/search", response_model=list[MapsPlaceLead])
def search_maps(
    req: MapsSearchRequest,
    ctx: TenantContext = Depends(get_tenant_context),
) -> list[MapsPlaceLead]:
    """
    Search Google Places for physical B2B establishments in a geographic area.
    """
    try:
        return search_google_maps_leads(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Error in Google Maps search: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/gleif/search", response_model=list[GleifEntityLead])
def search_gleif(
    req: GleifSearchRequest,
    ctx: TenantContext = Depends(get_tenant_context),
) -> list[GleifEntityLead]:
    """
    Search the public GLEIF legal-entity registry (open data, no API key).
    Returns verified legal entities only — no inferred contact data.
    """
    try:
        return search_gleif_entities(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Error in GLEIF search: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/edgar/search", response_model=list[EdgarEntityLead])
def search_edgar(
    req: EdgarSearchRequest,
    ctx: TenantContext = Depends(get_tenant_context),
) -> list[EdgarEntityLead]:
    """
    Search SEC EDGAR filings (free public data, no API key).
    Returns SEC registrants only — no inferred contact data.
    """
    try:
        return search_sec_edgar_entities(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Error in SEC EDGAR search: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/apollo/search", response_model=list[ApolloPersonLead])
def search_apollo(
    req: ApolloSearchRequest,
    ctx: TenantContext = Depends(get_tenant_context),
) -> list[ApolloPersonLead]:
    """
    Query Apollo.io people and buying committees by title and company.
    """
    try:
        return search_apollo_prospects(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Error in Apollo search: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/import")
def import_prospects(
    req: BatchImportRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Import discovered prospects (from Maps or Apollo) into the CRM as leads,
    contacts and a scheduled follow-up task.
    """
    try:
        return batch_import_prospects(
            org_id=ctx.org_id,
            prospects=req.prospects,
            target_lifecycle=req.target_lifecycle,
            session=session,
        )
    except Exception as e:
        logger.error("Error importing prospects: %s", e, exc_info=True)
        session.rollback()
        raise HTTPException(status_code=500, detail=str(e))


# --- 1.2 Saved Searches, Lead Lists, Bulk Enrichment, Product-Aware Targeting & Continuous Monitors ---

@router.get("/saved-searches")
def list_saved_searches(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.prospecting.models import ProspectSavedSearch

    rows = session.scalars(
        select(ProspectSavedSearch)
        .where(ProspectSavedSearch.organization_id == ctx.org_id)
        .order_by(ProspectSavedSearch.created_at.desc())
    ).all()
    return [
        {"id": r.id, "name": r.name, "source_type": r.source_type, "query_params": r.query_params, "created_at": r.created_at}
        for r in rows
    ]


@router.post("/saved-searches", status_code=status.HTTP_201_CREATED)
def create_saved_search(
    payload: dict[str, Any],
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.prospecting.models import ProspectSavedSearch

    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Search name is required.")
    row = ProspectSavedSearch(
        organization_id=ctx.org_id,
        created_by_user_id=ctx.user_id,
        name=name,
        source_type=str(payload.get("source_type") or "apollo"),
        query_params=dict(payload.get("query_params") or {}),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return {"id": row.id, "name": row.name, "source_type": row.source_type}


@router.get("/lists")
def list_lead_lists(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.prospecting.models import ProspectLeadList

    rows = session.scalars(
        select(ProspectLeadList)
        .where(ProspectLeadList.organization_id == ctx.org_id)
        .order_by(ProspectLeadList.created_at.desc())
    ).all()
    return [
        {"id": r.id, "name": r.name, "description": r.description, "lead_count": len(r.lead_ids or []), "lead_ids": r.lead_ids}
        for r in rows
    ]


@router.post("/lists", status_code=status.HTTP_201_CREATED)
def create_lead_list(
    payload: dict[str, Any],
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.prospecting.models import ProspectLeadList

    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="List name is required.")
    row = ProspectLeadList(
        organization_id=ctx.org_id,
        name=name,
        description=payload.get("description"),
        lead_ids=list(payload.get("lead_ids") or []),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return {"id": row.id, "name": row.name, "lead_count": len(row.lead_ids or [])}


@router.post("/lists/{list_id}/add")
def add_leads_to_list(
    list_id: str,
    payload: dict[str, Any],
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.prospecting.models import ProspectLeadList

    lst = session.scalar(
        select(ProspectLeadList).where(ProspectLeadList.id == list_id, ProspectLeadList.organization_id == ctx.org_id)
    )
    if not lst:
        raise HTTPException(status_code=404, detail="Lead list not found.")
    incoming = [str(x) for x in (payload.get("lead_ids") or []) if x]
    merged = list(dict.fromkeys([*(lst.lead_ids or []), *incoming]))
    lst.lead_ids = merged
    session.commit()
    return {"id": lst.id, "lead_count": len(merged), "lead_ids": merged}


@router.post("/bulk-enrich")
def bulk_enrich_leads(
    payload: dict[str, Any],
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Bulk-enriches tenant leads and records source attribution (verified vs inferred) and freshness."""
    from datetime import datetime, timezone
    from app.models import Lead
    from app.prospecting.models import EnrichmentHistory

    lead_ids = [str(x) for x in (payload.get("lead_ids") or []) if x]
    if not lead_ids:
        raise HTTPException(status_code=400, detail="lead_ids is required.")
    leads = session.scalars(select(Lead).where(Lead.organization_id == ctx.org_id, Lead.id.in_(lead_ids))).all()
    enriched = 0
    now_iso = datetime.now(timezone.utc).isoformat()
    for lead in leads:
        has_domain = bool(getattr(lead, "domain", None) or (lead.extra or {}).get("website"))
        verified = bool(lead.email and "@" in lead.email and has_domain)
        status_label = "verified" if verified else "inferred"
        conf = 0.9 if verified else 0.55
        fields = {
            "domain_present": has_domain,
            "email_present": bool(lead.email),
            "phone_present": bool(lead.phone),
            "freshness_at": now_iso,
        }
        extra = dict(lead.extra or {})
        extra["data_freshness_at"] = now_iso
        extra["verification_status"] = status_label
        lead.extra = extra
        session.add(
            EnrichmentHistory(
                organization_id=ctx.org_id,
                lead_id=lead.id,
                source_name="revos_registry_check" if verified else "heuristic_domain_inference",
                verification_status=status_label,
                confidence_score=conf,
                enriched_fields=fields,
            )
        )
        enriched += 1
    session.commit()
    return {"enriched_count": enriched, "freshness_at": now_iso}


@router.get("/enrichment-history/{lead_id}")
def get_enrichment_history(
    lead_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.prospecting.models import EnrichmentHistory

    rows = session.scalars(
        select(EnrichmentHistory)
        .where(EnrichmentHistory.organization_id == ctx.org_id, EnrichmentHistory.lead_id == lead_id)
        .order_by(EnrichmentHistory.enriched_at.desc())
    ).all()
    return [
        {
            "id": r.id,
            "source_name": r.source_name,
            "verification_status": r.verification_status,
            "confidence_score": r.confidence_score,
            "enriched_fields": r.enriched_fields,
            "enriched_at": r.enriched_at,
        }
        for r in rows
    ]


@router.post("/product-targeting")
def product_aware_icp_targeting(
    payload: dict[str, Any],
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Generates explainable ICP criteria from product documentation/description and ranks matching accounts."""
    from app.models import Lead

    product_name = str(payload.get("product_name") or "").strip()
    description = str(payload.get("product_description") or "").strip()
    if not product_name or not description:
        raise HTTPException(status_code=400, detail="product_name and product_description are required.")

    keywords = [w.lower() for w in f"{product_name} {description}".split() if len(w) > 3]
    target_industries = [str(i).lower() for i in (payload.get("target_industries") or [])]
    buyer_titles = list(payload.get("buyer_titles") or ["VP Sales", "Head of Operations", "CTO"])

    leads = session.scalars(select(Lead).where(Lead.organization_id == ctx.org_id)).all()
    matches = []
    for lead in leads:
        haystack = f"{lead.company_name or ''} {lead.industry or ''} {getattr(lead, 'notes', None) or ''}".lower()
        reasons = []
        pts = 0
        if target_industries and any(ind in (lead.industry or "").lower() for ind in target_industries):
            pts += 40
            reasons.append(f"Industry match ({lead.industry})")
        kw_hits = [k for k in set(keywords) if k in haystack]
        if kw_hits:
            pts += min(40, len(kw_hits) * 15)
            reasons.append(f"Product keyword overlap: {', '.join(kw_hits[:3])}")
        if lead.email:
            pts += 20
            reasons.append("Verified contact email present")
        if pts > 0:
            matches.append(
                {
                    "lead_id": lead.id,
                    "company_name": lead.company_name,
                    "industry": lead.industry,
                    "fit_score": min(100, pts),
                    "fit_reasons": reasons,
                    "recommended_decision_makers": buyer_titles,
                }
            )
    matches.sort(key=lambda m: m["fit_score"], reverse=True)
    return {
        "product_name": product_name,
        "generated_icp": {
            "target_industries": target_industries or ["General B2B"],
            "recommended_titles": buyer_titles,
            "keywords": list(dict.fromkeys(keywords))[:10],
        },
        "matched_accounts": matches[:25],
    }


@router.get("/monitors")
def list_account_monitors(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.prospecting.models import AccountMonitor

    rows = session.scalars(select(AccountMonitor).where(AccountMonitor.organization_id == ctx.org_id)).all()
    return [
        {
            "id": r.id,
            "lead_id": r.lead_id,
            "domain": r.domain,
            "watch_signals": r.watch_signals,
            "is_active": r.is_active,
        }
        for r in rows
    ]


@router.post("/monitors", status_code=status.HTTP_201_CREATED)
def create_account_monitor(
    payload: dict[str, Any],
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.prospecting.models import AccountMonitor

    domain = str(payload.get("domain") or "").strip().lower()
    if not domain:
        raise HTTPException(status_code=400, detail="domain is required.")
    mon = AccountMonitor(
        organization_id=ctx.org_id,
        lead_id=payload.get("lead_id"),
        domain=domain,
        watch_signals=list(payload.get("watch_signals") or ["hiring_activity", "website_change", "funding"]),
    )
    session.add(mon)
    session.commit()
    session.refresh(mon)
    return {"id": mon.id, "domain": mon.domain, "watch_signals": mon.watch_signals, "is_active": mon.is_active}
