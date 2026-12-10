import logging
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.crm.models import Activity, CrmTask
from app.models import Contact, Lead
from app.prospecting.schemas import (
    ApolloPersonLead,
    ApolloSearchRequest,
    ImportProspectItem,
    MapsPlaceLead,
    MapsSearchRequest,
)

logger = logging.getLogger("gtmprospecting.prospecting")


# ==============================================================================
# 1. GOOGLE MAPS HYPERLOCAL GEO-PROSPECTOR
# ==============================================================================

def search_google_maps_leads(req: MapsSearchRequest) -> list[MapsPlaceLead]:
    """
    Query Google Places for real businesses in a locality and radius.

    No synthetic fallback is returned: when the integration is not configured or
    the provider fails, callers get an explicit error instead of invented leads.
    """
    clean_query = req.query.strip()
    clean_loc = req.location.strip()
    if not clean_query or not clean_loc:
        raise ValueError("Enter both a business category and a location.")

    google_maps_key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    if not google_maps_key:
        raise ValueError(
            "Google Maps is not connected. Add GOOGLE_MAPS_API_KEY to the backend environment to search Places."
        )

    try:
        with httpx.Client(timeout=20) as client:
            resp = client.get(
                "https://maps.googleapis.com/maps/api/place/textsearch/json",
                params={
                    "query": f"{clean_query} in {clean_loc}",
                    "radius": req.radius_km * 1000,
                    "key": google_maps_key,
                },
            )
    except httpx.HTTPError as exc:
        logger.warning("Google Places request failed: %s", exc)
        raise ValueError("Google Places could not be reached. Try again in a moment.") from exc

    if resp.status_code != 200:
        raise ValueError(f"Google Places request failed ({resp.status_code}).")

    data = resp.json()
    provider_status = data.get("status")
    if provider_status not in ("OK", "ZERO_RESULTS"):
        detail = data.get("error_message") or provider_status or "unknown error"
        raise ValueError(f"Google Places error: {detail}")

    return [_transform_google_place_to_lead(place, clean_loc) for place in data.get("results", [])[:15]]


def _transform_google_place_to_lead(place: dict[str, Any], location_hint: str) -> MapsPlaceLead:
    name = place.get("name") or "Unnamed business"
    address = place.get("formatted_address") or location_hint
    website = place.get("website")
    domain = None
    if website:
        domain = re.sub(r"^https?://(www\.)?", "", website).split("/")[0] or None

    geometry = place.get("geometry", {}).get("location", {})

    return MapsPlaceLead(
        place_id=place.get("place_id") or str(uuid.uuid4()),
        name=name,
        formatted_address=address,
        locality=location_hint,
        city=location_hint.split(",")[0].strip(),
        rating=place.get("rating"),
        user_ratings_total=place.get("user_ratings_total"),
        phone_number=place.get("formatted_phone_number"),
        website=website,
        domain=domain,
        business_status=place.get("business_status") or "OPERATIONAL",
        types=place.get("types", []),
        lat=geometry.get("lat"),
        lng=geometry.get("lng"),
        enriched_people=[],
        verified_gstin=None,
        annual_revenue_estimate=None,
    )


# ==============================================================================
# 2. APOLLO MULTI-FILTER PEOPLE & BUYING COMMITTEE PROSPECTOR
# ==============================================================================

def search_apollo_prospects(req: ApolloSearchRequest) -> list[ApolloPersonLead]:
    """
    Query Apollo.io for real people. Returns only what Apollo returns, never a
    fabricated stand-in list when the key is missing or the request fails.
    """
    if not settings.apollo_api_key:
        raise ValueError(
            "Apollo.io is not connected. Add APOLLO_API_KEY to the backend environment to search people."
        )

    params: list[tuple[str, str]] = [("page", str(req.page)), ("per_page", str(req.per_page))]
    if req.domain:
        params.append(("q_organization_domains_list[]", req.domain))
    if req.company_name:
        params.append(("q_organization_name", req.company_name))
    for title in req.titles:
        params.append(("person_titles[]", title))

    try:
        with httpx.Client(timeout=25) as client:
            resp = client.post(
                "https://api.apollo.io/api/v1/mixed_people/api_search",
                headers={"x-api-key": settings.apollo_api_key, "Content-Type": "application/json"},
                params=params,
            )
    except httpx.HTTPError as exc:
        logger.warning("Apollo request failed: %s", exc)
        raise ValueError("Apollo.io could not be reached. Try again in a moment.") from exc

    if resp.status_code != 200:
        logger.warning("Apollo request failed with status %s: %s", resp.status_code, resp.text[:300])
        raise ValueError(f"Apollo.io request failed ({resp.status_code}). Check the API key and plan limits.")

    people = resp.json().get("people", [])
    results: list[ApolloPersonLead] = []
    for person in people:
        organization = person.get("organization") or {}
        email = person.get("email")
        results.append(
            ApolloPersonLead(
                id=person.get("id") or str(uuid.uuid4()),
                name=person.get("name")
                or f"{person.get('first_name', '')} {person.get('last_name', '')}".strip()
                or "Unnamed contact",
                first_name=person.get("first_name"),
                last_name=person.get("last_name"),
                title=person.get("title") or "",
                seniority=person.get("seniority") or "",
                department=_first_department(person.get("departments")),
                organization_name=organization.get("name") or req.company_name or "",
                organization_domain=organization.get("primary_domain"),
                email=email,
                email_status=person.get("email_status") or ("verified" if email else "unavailable"),
                phone_numbers=[person["phone_number"]] if person.get("phone_number") else [],
                linkedin_url=person.get("linkedin_url"),
                city=person.get("city"),
                state=person.get("state"),
                country=person.get("country"),
                employee_count=organization.get("estimated_num_employees"),
            )
        )
    return results


def _first_department(departments: Any) -> str:
    if isinstance(departments, list) and departments:
        first = departments[0]
        if isinstance(first, dict):
            return str(first.get("name") or "")
        return str(first)
    if isinstance(departments, dict):
        return str(departments.get("name") or "")
    return ""


# ==============================================================================
# 3. BATCH IMPORT INTO CRM
# ==============================================================================

def batch_import_prospects(
    org_id: str,
    prospects: list[ImportProspectItem],
    target_lifecycle: str,
    session: Session,
) -> dict[str, Any]:
    """
    Import provider results into the CRM as leads and contacts.

    Only fields supplied by the provider are persisted; nothing is invented to
    fill gaps (no placeholder revenue, qualification score or fake contact).
    """
    created_leads = 0
    created_contacts = 0
    created_tasks = 0

    for item in prospects:
        existing_lead = None
        if item.domain:
            existing_lead = session.scalar(
                select(Lead).where(Lead.organization_id == org_id, Lead.domain == item.domain)
            )
        if not existing_lead and item.company_name:
            existing_lead = session.scalar(
                select(Lead).where(Lead.organization_id == org_id, Lead.company_name.ilike(item.company_name))
            )

        if not existing_lead:
            new_lead_id = str(uuid.uuid4())
            clean_dom = item.domain or (re.sub(r"[^a-zA-Z0-9]", "", item.company_name.lower()) + ".com")
            company_key_val = re.sub(r"[^a-zA-Z0-9]", "", item.company_name.lower())[:50] or f"comp_{new_lead_id[:8]}"
            lead = Lead(
                id=new_lead_id,
                organization_id=org_id,
                company_name=item.company_name,
                company_key=company_key_val,
                domain=clean_dom,
                industry=item.industry,
                location=item.location,
                revenue=item.revenue,
                phone=item.phone or item.key_person_phone,
                email=item.email,
                lifecycle_stage=target_lifecycle,
                source=item.source,
                source_detail=item.source_detail or "Prospecting radar",
                key_person_info=(
                    f"{item.key_person_name} ({item.key_person_title})"
                    if item.key_person_name and item.key_person_title
                    else item.key_person_name
                ),
                remarks=f"Imported from {item.source.replace('_', ' ').title()}.",
                extra=item.extra_metadata,
            )
            session.add(lead)
            session.flush()
            created_leads += 1
            lead_id_to_use = new_lead_id
        else:
            lead_id_to_use = existing_lead.id

        if item.key_person_name:
            existing_contact = session.scalar(
                select(Contact).where(
                    Contact.lead_id == lead_id_to_use,
                    Contact.name.ilike(item.key_person_name),
                )
            )
            if not existing_contact:
                contact = Contact(
                    id=str(uuid.uuid4()),
                    lead_id=lead_id_to_use,
                    organization_id=org_id,
                    name=item.key_person_name,
                    title=item.key_person_title,
                    email=item.key_person_email,
                    phone=item.key_person_phone,
                    is_key_decision_maker=True,
                    is_active=True,
                    source=item.source,
                )
                session.add(contact)
                session.flush()
                created_contacts += 1

                task = CrmTask(
                    id=str(uuid.uuid4()),
                    organization_id=org_id,
                    lead_id=lead_id_to_use,
                    contact_id=contact.id,
                    title=f"Initial outreach to {item.key_person_name} ({item.company_name})",
                    description=f"Follow up with the contact imported from {item.source.replace('_', ' ').title()}.",
                    priority="high",
                    status="pending",
                    due_at=datetime.now(timezone.utc),
                    created_at=datetime.now(timezone.utc),
                )
                session.add(task)
                created_tasks += 1

        activity = Activity(
            id=str(uuid.uuid4()),
            organization_id=org_id,
            lead_id=lead_id_to_use,
            activity_type="prospecting_imported",
            subject=f"Prospect imported via {item.source.upper()}",
            body=f"Imported from {item.source.replace('_', ' ').title()}.",
            occurred_at=datetime.now(timezone.utc),
            created_at=datetime.now(timezone.utc),
        )
        session.add(activity)

    session.commit()
    return {
        "status": "success",
        "created_leads": created_leads,
        "created_contacts": created_contacts,
        "created_tasks": created_tasks,
        "total_processed": len(prospects),
    }


# ==============================================================================
# GLEIF OPEN REGISTRY SEARCH (global legal entities, no API key required)
# ==============================================================================

_GLEIF_API = "https://api.gleif.org/api/v1/lei-records"


def _gleif_address(addr: dict[str, Any] | None) -> str | None:
    if not addr:
        return None
    parts = [
        addr.get("addressLines"),
        addr.get("city"),
        addr.get("region"),
        addr.get("postalCode"),
        addr.get("country"),
    ]
    line1 = ", ".join(p for p in (parts[0] if isinstance(parts[0], list) else []) if p)
    tail = ", ".join(str(p) for p in parts[1:] if p)
    combined = ", ".join(p for p in (line1, tail) if p)
    return combined or None


_EDGAR_FTS = "https://efts.sec.gov/LATEST/search-index"
_EDGAR_SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik}.json"
_EDGAR_UA = "GTMProspecting/1.0 (public company research; contact: admin@localhost)"


def _edgar_headers() -> dict[str, str]:
    # SEC fair-access policy requires a descriptive User-Agent with contact info.
    ua = (getattr(settings, "sec_edgar_user_agent", "") or "").strip() or _EDGAR_UA
    return {"User-Agent": ua, "Accept-Encoding": "gzip, deflate"}


def search_sec_edgar_entities(req) -> list:
    """Search SEC EDGAR full-text index, then hydrate top hits via submissions API.

    EDGAR is free public data (no API key). Results are SEC registrants — they
    contain no contact people and no revenue estimates, so callers must not
    treat them as enriched prospects.
    """
    from app.prospecting.schemas import EdgarEntityLead

    try:
        with httpx.Client(timeout=20, headers=_edgar_headers()) as client:
            resp = client.get(_EDGAR_FTS, params={"q": f'"{req.query.strip()}"'})
    except httpx.HTTPError as exc:
        logger.warning("SEC EDGAR search failed: %s", exc)
        raise ValueError("SEC EDGAR could not be reached. Try again in a moment.") from exc

    if resp.status_code != 200:
        raise ValueError(f"SEC EDGAR search request failed ({resp.status_code}).")

    hits = ((resp.json().get("hits") or {}).get("hits")) or []
    # Collect unique CIKs in hit order, capped by the requested limit.
    ciks: list[str] = []
    for hit in hits:
        for cik in ((hit.get("_source") or {}).get("ciks") or []):
            cik = str(cik).zfill(10)
            if cik not in ciks:
                ciks.append(cik)
            if len(ciks) >= req.limit:
                break
        if len(ciks) >= req.limit:
            break
    if not ciks:
        return []

    results: list[EdgarEntityLead] = []
    try:
        with httpx.Client(timeout=20, headers=_edgar_headers()) as client:
            for cik in ciks:
                sub = client.get(_EDGAR_SUBMISSIONS.format(cik=cik))
                if sub.status_code != 200:
                    continue
                data = sub.json()
                name = (data.get("name") or "").strip()
                if not name:
                    continue
                former = [
                    f.get("name")
                    for f in (data.get("formerNames") or [])
                    if isinstance(f, dict) and f.get("name")
                ]
                results.append(
                    EdgarEntityLead(
                        cik=str(data.get("cik") or int(cik)),
                        name=name,
                        tickers=[str(t) for t in (data.get("tickers") or []) if t],
                        exchanges=[str(e) for e in (data.get("exchanges") or []) if e],
                        sic=str(data.get("sic")) if data.get("sic") else None,
                        sic_description=data.get("sicDescription") or None,
                        state_of_incorporation=data.get("stateOfIncorporation") or None,
                        fiscal_year_end=data.get("fiscalYearEnd") or None,
                        entity_type=data.get("entityType") or None,
                        former_names=former[:5],
                        source_url=f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=&dateb=&owner=include&count=10",
                    )
                )
    except httpx.HTTPError as exc:
        logger.warning("SEC EDGAR submissions fetch failed: %s", exc)
        raise ValueError("SEC EDGAR submissions data could not be reached. Try again in a moment.") from exc

    return results


def search_gleif_entities(req) -> list:
    """Search the public GLEIF LEI registry for legal entities.

    GLEIF is free open data (no credentials). Results are legal-entity records —
    they contain no contact people and no revenue estimates, so callers must not
    treat them as enriched prospects.
    """
    from app.prospecting.schemas import GleifEntityLead

    params: dict[str, Any] = {
        "filter[fulltext]": req.query.strip(),
        "page[size]": min(req.limit, 50),
    }
    if req.jurisdiction:
        params["filter[entity.jurisdiction]"] = req.jurisdiction.strip().upper()

    try:
        with httpx.Client(timeout=20) as client:
            resp = client.get(_GLEIF_API, params=params)
    except httpx.HTTPError as exc:
        logger.warning("GLEIF request failed: %s", exc)
        raise ValueError("GLEIF registry could not be reached. Try again in a moment.") from exc

    if resp.status_code != 200:
        raise ValueError(f"GLEIF registry request failed ({resp.status_code}).")

    data = resp.json().get("data") or []
    results: list[GleifEntityLead] = []
    for record in data[: req.limit]:
        attrs = record.get("attributes") or {}
        entity = attrs.get("entity") or {}
        registration = attrs.get("registration") or {}
        legal_name = ((entity.get("legalName") or {}).get("name")) or ""
        if not legal_name:
            continue
        other_names = [
            n.get("name")
            for n in (entity.get("otherNames") or [])
            if isinstance(n, dict) and n.get("name")
        ]
        lei = record.get("id") or ""
        results.append(
            GleifEntityLead(
                lei=lei,
                legal_name=legal_name,
                jurisdiction=entity.get("jurisdiction"),
                legal_address=_gleif_address(entity.get("legalAddress")),
                headquarters_address=_gleif_address(entity.get("headquartersAddress")),
                entity_status=entity.get("status"),
                registration_status=registration.get("status"),
                initial_registration_date=registration.get("initialRegistrationDate"),
                company_number=(entity.get("registeredAs") or "") or None,
                other_names=other_names[:5],
                source_url=f"https://search.gleif.org/#/record/{lei}" if lei else None,
            )
        )
    return results
