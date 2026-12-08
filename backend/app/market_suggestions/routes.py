"""Product market research and user-approved account handoff."""

from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_permission
from app.auth.models import Organization
from app.database import get_db
from app.market_suggestions.models import MarketSuggestionRun
from app.market_suggestions.service import OPEN_GEOGRAPHY, identity_key
from app.models import Lead, Product, ProductLead
from app.products import _require_product, build_product_knowledge

router = APIRouter(prefix="/api/products/{product_id}/market-suggestions", tags=["market-suggestions"])
can_research = require_permission("crm.create_edit")


class NewRun(BaseModel):
    geography: str = Field(default="", max_length=160)
    website: str | None = Field(default=None, max_length=1500)


class RunAction(BaseModel):
    action: Literal["cancel", "resume"]


def _run(session: Session, product: Product, run_id: str, *, lock: bool = False) -> MarketSuggestionRun:
    query = select(MarketSuggestionRun).where(
        MarketSuggestionRun.product_id == product.id,
        MarketSuggestionRun.organization_id == product.organization_id,
        MarketSuggestionRun.id == run_id,
    )
    run = session.scalar(query.with_for_update() if lock else query)
    if not run:
        raise HTTPException(404, "Market research run not found.")
    return run


def _response(run: MarketSuggestionRun) -> dict:
    return {
        "id": run.id, "status": run.status, "geography": run.geography,
        "product_name": run.product_name, "plan": run.plan, "results": run.results,
        "source_notes": run.source_notes, "error": run.error,
        "model_used": run.model_used, "created_at": run.created_at, "updated_at": run.updated_at,
    }


@router.get("")
def list_runs(product_id: str, session: Session = Depends(get_db), ctx: TenantContext = Depends(get_tenant_context)):
    product = _require_product(session, product_id, ctx)
    runs = session.scalars(select(MarketSuggestionRun).where(
        MarketSuggestionRun.product_id == product.id,
        MarketSuggestionRun.organization_id == ctx.org_id,
    ).order_by(MarketSuggestionRun.created_at.desc(), MarketSuggestionRun.id).limit(10)).all()
    return [_response(run) for run in runs]


@router.post("", status_code=202)
def start_run(product_id: str, data: NewRun, session: Session = Depends(get_db), ctx: TenantContext = Depends(can_research)):
    product = _require_product(session, product_id, ctx)
    session.execute(select(Product.id).where(Product.id == product.id).with_for_update())
    if product.status != "active":
        raise HTTPException(409, "Restore the product before starting market research.")
    if session.scalar(select(MarketSuggestionRun.id).where(
        MarketSuggestionRun.product_id == product.id,
        MarketSuggestionRun.status.in_(("queued", "running")),
    ).limit(1)):
        raise HTTPException(409, "A research run is already active for this product.")
    material = build_product_knowledge(session, product)
    geography = data.geography.strip() or OPEN_GEOGRAPHY
    website = (data.website or "").strip() or None
    if len(geography) < 2:
        raise HTTPException(422, "Enter a city, region, or country.")
    if website:
        try:
            parsed = urlsplit(website)
            valid = parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password
        except ValueError:
            valid = False
        if not valid:
            raise HTTPException(422, "Use a public HTTPS product website.")
    if not material and not website:
        raise HTTPException(422, "Add a product description, supporting document, or public product website.")
    run = MarketSuggestionRun(
        product_id=product.id, organization_id=ctx.org_id, product_name=product.name,
        product_material=material, product_website=website, geography=geography,
    )
    session.add(run)
    session.commit()
    return _response(run)


@router.get("/{run_id}")
def get_run(product_id: str, run_id: str, session: Session = Depends(get_db), ctx: TenantContext = Depends(get_tenant_context)):
    return _response(_run(session, _require_product(session, product_id, ctx), run_id))


@router.patch("/{run_id}")
def change_run(product_id: str, run_id: str, data: RunAction, session: Session = Depends(get_db), ctx: TenantContext = Depends(can_research)):
    product = _require_product(session, product_id, ctx)
    session.execute(select(Product.id).where(Product.id == product.id).with_for_update())
    run = _run(session, product, run_id, lock=True)
    if data.action == "cancel":
        if run.status not in ("queued", "running"):
            raise HTTPException(409, "Only active research can be cancelled.")
        run.status = "cancelled"
    else:
        if run.status not in ("cancelled", "partial", "failed") or product.status != "active":
            raise HTTPException(409, "Only interrupted research on an active product can be resumed.")
        if session.scalar(select(MarketSuggestionRun.id).where(
            MarketSuggestionRun.product_id == product.id,
            MarketSuggestionRun.status.in_(("queued", "running")),
        ).limit(1)):
            raise HTTPException(409, "A research run is already active for this product.")
        run.status, run.error = "queued", None
    run.worker_token = None
    session.commit()
    return _response(run)


@router.post("/{run_id}/companies/{suggestion_id}/save")
def save_company(product_id: str, run_id: str, suggestion_id: str,
                 session: Session = Depends(get_db), ctx: TenantContext = Depends(can_research)):
    product = _require_product(session, product_id, ctx)
    session.execute(select(Product.id).where(Product.id == product.id).with_for_update())
    run = _run(session, product, run_id, lock=True)
    if product.status != "active":
        raise HTTPException(409, "Restore the product before adding companies.")
    if run.status == "running":
        raise HTTPException(409, "Wait for the active research run to finish or cancel it.")
    match = next((
        (item, run.plan["segments"][int(index)])
        for index, result in run.results.items() for item in result["suggestions"]
        if item["id"] == suggestion_id and item["kind"] == "company"
    ), None)
    if not match:
        raise HTTPException(404, "Company suggestion not found.")
    suggestion, segment = match
    name = suggestion["name"]
    key = " ".join(name.casefold().split())
    session.execute(select(Organization.id).where(Organization.id == ctx.org_id).with_for_update())
    lead = session.scalar(select(Lead).where(
        Lead.organization_id == ctx.org_id, Lead.merged_into_id.is_(None),
        or_(Lead.company_key.in_((key, identity_key(name))), func.lower(Lead.company_name) == name.lower()),
    ).order_by(Lead.created_at, Lead.id).limit(1))
    if not lead:
        lead = Lead(
            organization_id=ctx.org_id, company_name=name, company_key=key,
            location=next(iter(suggestion["locations"]), None),
            source="market_suggestions", source_detail=suggestion["evidence"][0]["url"][:300],
        )
        session.add(lead)
        session.flush()
    # Lock the master record while attaching different products' evidence.
    session.execute(select(Lead.id).where(Lead.id == lead.id).with_for_update())
    session.refresh(lead)
    stored = dict(lead.extra or {})
    previous = stored.get("market_suggestions", [])
    stored["market_suggestions"] = [
        *[item for item in previous if item.get("product_id") != product.id],
        {
            "product_id": product.id, "product_slug": product.slug, "product_name": run.product_name,
            "why_relevant": suggestion["why_relevant"], "evidence": suggestion["evidence"],
            "buyer_roles": segment["buyer_roles"],
        },
    ]
    lead.extra = stored
    association = session.scalar(select(ProductLead).where(
        ProductLead.product_id == product.id, ProductLead.lead_id == lead.id,
    ))
    if not association:
        session.add(ProductLead(
            product_id=product.id, lead_id=lead.id, sales_notes=suggestion["why_relevant"],
        ))
    session.commit()
    return {"lead_id": lead.id, "company_name": lead.company_name}
