"""Advertising connectors, campaign reporting, forms and lead-capture webhooks.

Permissions follow the CRM module: reads need tenant context, writes need
``rep``, and anything that changes org-level configuration (connections, forms,
provider sync) needs ``manager``.
"""

import json
import logging
import uuid
from html import escape
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.advertising import providers, service
from app.advertising.models import (
    AdCampaign,
    AdConnection,
    CapturedSubmission,
    LeadCaptureForm,
)
from app.advertising.providers import ProviderError, ProviderNotConfigured
from app.advertising.schemas import (
    CampaignUpsertRequest,
    ConnectionCreate,
    FormCreate,
    FormUpdate,
    GoogleLeadWebhook,
    MetricSyncRequest,
    WebsiteSubmission,
)
from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.auth.models import AuditLog, Organization
from app.config import settings
from app.database import get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/advertising", tags=["Advertising & Lead Capture"])
public_router = APIRouter(prefix="/public", tags=["Advertising Public"])
webhook_router = APIRouter(prefix="/public/webhooks", tags=["Advertising Webhooks"])


def _audit(
    session: Session,
    ctx: TenantContext,
    request: Request,
    action: str,
    resource_type: str,
    resource_id: str,
    details: dict | None = None,
) -> None:
    session.add(
        AuditLog(
            organization_id=ctx.org_id,
            user_id=ctx.user.id if ctx.user else None,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details or {},
            ip_address=request.client.host if request.client else None,
        )
    )


def _require_campaign(session: Session, ctx: TenantContext, campaign_id: str) -> AdCampaign:
    campaign = session.get(AdCampaign, campaign_id)
    if not campaign or campaign.organization_id != ctx.org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Campaign not found.")
    return campaign


def _require_form(session: Session, ctx: TenantContext, form_id: str) -> LeadCaptureForm:
    form = session.get(LeadCaptureForm, form_id)
    if not form or form.organization_id != ctx.org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Form not found.")
    return form


# ------------------------------- providers --------------------------------


@router.get("/providers")
def list_providers(ctx: TenantContext = Depends(get_tenant_context)):
    """Capability catalogue. Secrets are never included."""
    return [
        {
            "provider": "meta",
            "name": "Meta Ads (Facebook & Instagram)",
            "app_configured": providers.meta_app_configured(),
            "capabilities": ["campaign_reporting", "lead_ads", "daily_insights"],
            "writes_supported": False,
            "requires": [
                "A Meta app with Marketing API access",
                "A system-user or user access token with ads_read + leads_retrieval",
                "Webhook subscription for leadgen with a verify token and app secret",
            ],
        },
        {
            "provider": "google",
            "name": "Google Ads",
            "app_configured": providers.google_app_configured(),
            "capabilities": ["campaign_reporting", "lead_form_submissions"],
            "writes_supported": False,
            "requires": [
                "Google Ads developer token with API access level approved",
                "OAuth client for offline access",
                "A lead form extension asset configured in Google Ads",
            ],
        },
    ]


# ------------------------------ connections -------------------------------


@router.get("/connections")
def list_connections(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    return [
        service.serialize_connection(item)
        for item in service.list_connections(session, ctx.organization)
    ]


@router.post("/connections", status_code=201)
def create_connection(
    data: ConnectionCreate,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    if not settings.advertising_enabled:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Advertising connectors are disabled by configuration.",
        )
    metadata = {}
    if data.login_customer_id:
        metadata["login_customer_id"] = data.login_customer_id
    try:
        connection = service.create_connection(
            session,
            ctx.organization,
            provider=data.provider,
            external_account_id=data.external_account_id,
            account_name=data.account_name,
            access_token=data.access_token,
            refresh_token=data.refresh_token,
            token_expires_at=data.token_expires_at,
            scopes=data.scopes,
            metadata=metadata,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    _audit(
        session,
        ctx,
        request,
        "advertising_connection_saved",
        "ad_connection",
        connection.id,
        {"provider": connection.provider, "account": connection.external_account_id},
    )
    session.commit()
    return service.serialize_connection(connection)


@router.post("/connections/{connection_id}/sync")
def sync_connection(
    connection_id: str,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    """Pull read-only campaign and insight data from the provider."""
    try:
        connection = service.require_connection(session, ctx.organization, connection_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    if not settings.advertising_sync_enabled:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Provider synchronisation is disabled by configuration.",
        )
    try:
        result = service.sync_connection(session, ctx.organization, connection)
    except ProviderNotConfigured as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc

    _audit(
        session,
        ctx,
        request,
        "advertising_connection_synced",
        "ad_connection",
        connection.id,
        {"provider": connection.provider, **result},
    )
    session.commit()
    return {"connection": service.serialize_connection(connection), **result}


@router.delete("/connections/{connection_id}")
def disconnect_connection(
    connection_id: str,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    try:
        connection = service.require_connection(session, ctx.organization, connection_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    connection = service.disconnect_connection(session, connection)
    _audit(
        session,
        ctx,
        request,
        "advertising_connection_disconnected",
        "ad_connection",
        connection.id,
        {"provider": connection.provider},
    )
    session.commit()
    return service.serialize_connection(connection)


# -------------------------------- campaigns -------------------------------


@router.post("/connections/{connection_id}/campaigns")
def upsert_campaigns(
    connection_id: str,
    data: CampaignUpsertRequest,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    """Record campaign rows already retrieved from the provider.

    Used by the scheduled sync job and by operators importing a provider
    export. Rows describe provider state; nothing is generated here.
    """
    try:
        connection = service.require_connection(session, ctx.organization, connection_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    result = service.upsert_campaigns(
        session,
        ctx.organization,
        connection,
        [row.model_dump() for row in data.campaigns],
    )
    _audit(
        session,
        ctx,
        request,
        "advertising_campaigns_recorded",
        "ad_connection",
        connection.id,
        result,
    )
    session.commit()
    return result


@router.get("/campaigns")
def list_campaigns(
    provider: str | None = None,
    campaign_status: str | None = Query(default=None, alias="status"),
    query: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    statement = select(AdCampaign).where(AdCampaign.organization_id == ctx.org_id)
    if provider:
        statement = statement.where(AdCampaign.provider == provider)
    if campaign_status:
        statement = statement.where(AdCampaign.status == campaign_status)
    if query and query.strip():
        like = f"%{query.strip()}%"
        statement = statement.where(
            or_(AdCampaign.name.ilike(like), AdCampaign.external_id.ilike(like))
        )
    rows = session.scalars(
        statement.order_by(AdCampaign.spend_cents.desc(), AdCampaign.name).limit(limit)
    ).all()
    return [service.serialize_campaign(campaign) for campaign in rows]


@router.get("/campaigns/{campaign_id}")
def get_campaign(
    campaign_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    campaign = _require_campaign(session, ctx, campaign_id)
    return {
        **service.serialize_campaign(campaign),
        "cpl_cents": (
            campaign.spend_cents // campaign.provider_leads if campaign.provider_leads else None
        ),
    }


@router.post("/campaigns/{campaign_id}/metrics")
def record_metrics(
    campaign_id: str,
    data: MetricSyncRequest,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    """Upsert daily metrics supplied by a provider export or the sync job."""
    campaign = _require_campaign(session, ctx, campaign_id)
    recorded = service.record_daily_metrics(
        session, ctx.organization, campaign, [row.model_dump() for row in data.rows]
    )
    return {"campaign": service.serialize_campaign(campaign), "recorded": recorded}


# --------------------------------- reports --------------------------------


@router.get("/reports/campaigns")
def campaign_report(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    return service.campaign_report(session, ctx.organization)


@router.get("/reports/summary")
def report_summary(
    days: int = Query(default=30, ge=1, le=365),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    report = service.campaign_report(session, ctx.organization)
    return {
        "window_days": days,
        "totals": report["totals"],
        "channels": service.channel_summary(session, ctx.organization),
        "submissions": service.submission_summary(session, ctx.organization),
        "attribution_model": report["attribution_model"],
        "caveat": report["caveat"],
    }


@router.get("/funnel")
def advertising_revenue_funnel(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """End-to-end Advertising-to-Revenue funnel using observed campaign, CRM, and invoice records."""
    from app.commerce.models import Invoice
    from app.crm.models import Opportunity

    report = service.campaign_report(session, ctx.organization)
    totals = report["totals"]
    impressions = int(totals.get("impressions", 0))
    clicks = int(totals.get("clicks", 0))
    spend_inr = round(float(totals.get("spend_cents", 0)) / 100.0, 2)
    captured_leads = int(totals.get("submissions", totals.get("provider_leads", 0)))
    qualified_leads = int(totals.get("qualified_leads", 0))
    opportunities = int(totals.get("opportunities", 0))
    won_deals = int(totals.get("won_deals", 0))
    won_revenue_inr = round(float(totals.get("won_revenue_cents", 0)) / 100.0, 2)

    # Also cross-check settled invoices for the tenant
    paid_invoices_inr = round(
        sum(
            float(inv.amount or 0)
            for inv in session.scalars(
                select(Invoice).where(Invoice.organization_id == ctx.org_id, Invoice.status == "paid")
            ).all()
        ),
        2,
    )
    ctr_pct = round((clicks / impressions) * 100.0, 2) if impressions > 0 else 0.0
    cpc_inr = round(spend_inr / clicks, 2) if clicks > 0 else 0.0
    cpl_inr = round(spend_inr / captured_leads, 2) if captured_leads > 0 else 0.0
    roas = round(won_revenue_inr / spend_inr, 2) if spend_inr > 0 else 0.0

    return {
        "funnel": {
            "impressions": impressions,
            "clicks": clicks,
            "captured_leads": captured_leads,
            "qualified_leads": qualified_leads,
            "opportunities": opportunities,
            "won_deals": won_deals,
        },
        "economics": {
            "spend_inr": spend_inr,
            "won_revenue_inr": won_revenue_inr,
            "settled_invoices_inr": paid_invoices_inr,
            "ctr_pct": ctr_pct,
            "cpc_inr": cpc_inr,
            "cpl_inr": cpl_inr,
            "roas": roas,
        },
        "data_source": "observed_records",
    }


# ---------------------------------- forms ---------------------------------


@router.get("/forms")
def list_forms(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    rows = session.scalars(
        select(LeadCaptureForm)
        .where(LeadCaptureForm.organization_id == ctx.org_id)
        .order_by(LeadCaptureForm.created_at.desc())
    ).all()
    return [service.serialize_form(form) for form in rows]


@router.post("/forms", status_code=201)
def create_form(
    data: FormCreate,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    clash = session.scalar(
        select(LeadCaptureForm).where(
            LeadCaptureForm.organization_id == ctx.org_id,
            LeadCaptureForm.slug == data.slug,
        )
    )
    if clash:
        raise HTTPException(status.HTTP_409_CONFLICT, "This form slug is already in use.")

    form = LeadCaptureForm(organization_id=ctx.org_id, **data.model_dump())
    session.add(form)
    session.commit()
    session.refresh(form)
    _audit(session, ctx, request, "capture_form_created", "capture_form", form.id, {"slug": form.slug})
    session.commit()
    return service.serialize_form(form)


@router.patch("/forms/{form_id}")
def update_form(
    form_id: str,
    data: FormUpdate,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    form = _require_form(session, ctx, form_id)
    for key, value in data.model_dump(exclude_unset=True).items():
        if value is None and key in {"name", "fields", "requires_consent", "is_active"}:
            continue
        setattr(form, key, value)
    session.commit()
    return service.serialize_form(form)


@router.delete("/forms/{form_id}", status_code=204)
def delete_form(
    form_id: str,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    form = _require_form(session, ctx, form_id)
    session.delete(form)
    session.commit()
    return None


@router.get("/forms/{form_id}/embed")
def form_embed(
    form_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Ready-to-paste snippet for an existing website."""
    form = _require_form(session, ctx, form_id)
    base = (settings.public_base_url or "http://localhost:8000").rstrip("/")
    endpoint = f"{base}/api/public/forms/id/{form.id}/submit"
    fields = {
        "name": '<label>Name <input name="name" autocomplete="name"></label>',
        "email": '<label>Work email <input name="email" type="email" autocomplete="email"></label>',
        "phone": '<label>Phone <input name="phone" type="tel" autocomplete="tel"></label>',
        "company": '<label>Company <input name="company" autocomplete="organization"></label>',
        "message": '<label>How can we help? <textarea name="message"></textarea></label>',
    }
    selected = [field for field in dict.fromkeys(form.fields) if field in fields]
    if "email" not in selected and "phone" not in selected:
        selected.append("email")
    consent = escape(form.consent_text or "I agree to be contacted about this enquiry.")
    snippet = (
        f'<form data-endpoint="{escape(endpoint, quote=True)}">'
        + "".join(fields[field] for field in selected)
        + '<input name="gtm_hp" tabindex="-1" autocomplete="off" aria-hidden="true" '
          'style="position:absolute;left:-9999px">'
        + (f'<label><input type="checkbox" name="consent" required> {consent}</label>' if form.requires_consent else "")
        + '<button type="submit">Send</button><p role="status" aria-live="polite"></p></form>'
        + WEBSITE_EMBED_SCRIPT
    )
    return {"slug": form.slug, "endpoint": endpoint, "snippet": snippet}


WEBSITE_EMBED_SCRIPT = """<script>
(() => {
  const form = document.currentScript.previousElementSibling;
  const status = form.querySelector('[role="status"]');
  const button = form.querySelector('[type="submit"]');
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const data = new FormData(form);
    const query = new URLSearchParams(location.search);
    const utm = Object.fromEntries(
      ['utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content']
        .map(key => [key, query.get(key)])
    );
    button.disabled = true;
    status.textContent = 'Sending…';
    try {
      const response = await fetch(form.dataset.endpoint, {
        method: 'POST',
        credentials: 'omit',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: data.get('name'), email: data.get('email'), phone: data.get('phone'),
          company: data.get('company'), message: data.get('message'),
          consent: data.has('consent'), honeypot: data.get('gtm_hp') || null,
          campaign_id: utm.utm_campaign, utm, landing_page: location.href, referrer: document.referrer,
        }),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        status.textContent = typeof result.detail === 'string' ? result.detail : 'Couldn’t send. Please try again.';
        return;
      }
      form.reset();
      status.textContent = result.message || 'Thanks, we’ll be in touch.';
    } catch {
      status.textContent = 'Couldn’t connect. Please try again.';
    } finally {
      button.disabled = false;
    }
  });
})();
</script>"""


@router.get("/forms/{form_id}/submissions")
def form_submissions(
    form_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    form = _require_form(session, ctx, form_id)
    rows = session.scalars(
        select(CapturedSubmission)
        .where(
            CapturedSubmission.organization_id == ctx.org_id,
            CapturedSubmission.form_id == form.id,
        )
        .order_by(CapturedSubmission.created_at.desc())
        .limit(limit)
    ).all()
    return [service.serialize_submission(row) for row in rows]


@router.get("/submissions")
def list_submissions(
    submission_status: str | None = Query(default=None, alias="status"),
    provider: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    statement = select(CapturedSubmission).where(
        CapturedSubmission.organization_id == ctx.org_id
    )
    if submission_status:
        statement = statement.where(CapturedSubmission.status == submission_status)
    if provider:
        statement = statement.where(CapturedSubmission.provider == provider)
    rows = session.scalars(
        statement.order_by(CapturedSubmission.created_at.desc()).limit(limit)
    ).all()
    return [service.serialize_submission(row) for row in rows]


@router.post("/submissions/{submission_id}/process")
def process_submission(
    submission_id: str,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    """Retry a Meta submission that arrived before credentials were connected."""
    submission = session.get(CapturedSubmission, submission_id)
    if not submission or submission.organization_id != ctx.org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Submission not found.")
    if submission.provider != "meta" or not submission.provider_submission_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Only Meta lead submissions with a provider id can be processed.",
        )
    connection = session.scalar(
        select(AdConnection)
        .where(
            AdConnection.organization_id == ctx.org_id,
            AdConnection.provider == "meta",
        )
        .order_by(AdConnection.created_at)
    )
    try:
        processed = service.process_meta_leadgen(
            session, ctx.organization, connection, submission.provider_submission_id
        )
    except ProviderNotConfigured as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc

    _audit(
        session,
        ctx,
        request,
        "advertising_submission_processed",
        "lead_submission",
        processed.id,
        {"provider": "meta", "status": processed.status},
    )
    session.commit()
    return service.serialize_submission(processed)


# ------------------------------ public form -------------------------------


@public_router.post("/forms/{slug}/submit", status_code=201)
def submit_website_form(
    slug: str,
    data: WebsiteSubmission,
    session: Session = Depends(get_db),
):
    """Keep unambiguous legacy website embeds working."""
    matches = session.scalars(select(LeadCaptureForm).where(LeadCaptureForm.slug == slug).limit(2)).all()
    if len(matches) != 1:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Form not found.")
    return _submit_website_form(session, matches[0], data)


@public_router.post("/forms/id/{form_id}/submit", status_code=201)
def submit_website_form_by_id(
    form_id: str,
    data: WebsiteSubmission,
    session: Session = Depends(get_db),
):
    return _submit_website_form(session, session.get(LeadCaptureForm, form_id), data)


def _submit_website_form(session: Session, form: LeadCaptureForm | None, data: WebsiteSubmission):
    if form is None or not form.is_active or form.provider != "website":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Form not found.")
    if not settings.advertising_enabled:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Lead capture is disabled.")

    # Honeypot: accept silently so bots get no feedback, store nothing.
    if (data.honeypot or "").strip():
        return {"status": "accepted", "message": "Thanks."}

    if form.requires_consent and not data.consent:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Consent is required before we can contact you.",
        )
    if not (data.email or data.phone):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Please provide an email address or a phone number.",
        )

    organization = session.get(Organization, form.organization_id)
    if organization is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Form not found.")

    utm = data.utm.model_dump(exclude_none=True)
    submission = service.record_submission(
        session,
        organization,
        provider="website",
        fields={
            "name": data.name,
            "email": data.email,
            "phone": data.phone,
            "company": data.company,
            "message": data.message,
        },
        form=form,
        campaign_external_id=data.campaign_id,
        campaign_name=utm.get("utm_campaign"),
        utm=utm,
        landing_page=data.landing_page,
        referrer=data.referrer,
        source="website_form",
        payload=data.model_dump(),
    )
    return {
        "status": submission.status,
        "message": form.success_message or "Thanks — we will be in touch.",
        "redirect_url": form.redirect_url,
    }


# -------------------------------- webhooks --------------------------------


class WebhookSimulatorRequest(BaseModel):
    provider: Literal["meta", "google"]
    lead_name: str = "Test Prospect"
    lead_email: str = "prospect@example.com"
    lead_phone: str = "+919876543210"
    company_name: str = "Test Industries Ltd"
    job_title: str = "VP Sales"
    form_id: str | None = None
    campaign_id: str | None = None


@router.post("/simulate-webhook")
def simulate_webhook(
    data: WebhookSimulatorRequest,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    """Simulates an incoming lead callback from Meta or Google Ads to test CRM ingestion pipelines."""
    org = session.get(Organization, ctx.org_id)
    if not org:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found.")

    if data.provider == "google":
        form, _ = service.resolve_or_create_google_form(
            session,
            form_id=data.form_id or "google-ext-simulated",
            matched_org=org,
            campaign_id=data.campaign_id,
        )
        fields = {
            "name": data.lead_name,
            "email": data.lead_email,
            "phone": data.lead_phone,
            "company": data.company_name,
            "title": data.job_title,
        }
        lead_id = f"gsim_{uuid.uuid4().hex[:12]}"
        submission = service.record_submission(
            session,
            org,
            provider="google",
            fields=fields,
            form=form,
            provider_submission_id=lead_id,
            provider_form_id=form.provider_form_id if form else None,
            campaign_external_id=data.campaign_id or "camp_google_001",
            source="google_ads_simulator",
            payload={"simulated": True, "provider": "google"},
        )
        return {
            "status": "success",
            "message": "Simulated Google Ads Lead Form webhook processed successfully.",
            "lead_id": submission.lead_id,
            "form_id": form.provider_form_id if form else None,
            "form_name": form.name if form else None,
        }
    else:
        form, _ = service.resolve_or_create_meta_form(
            session, form_id=data.form_id or "meta-sim-form-01"
        )
        if form is None:
            form = LeadCaptureForm(
                organization_id=org.id,
                name="Meta Lead Form Simulated",
                slug=f"meta-sim-{uuid.uuid4().hex[:6]}",
                provider="meta",
                provider_form_id="meta-sim-form-01",
                is_active=True,
            )
            session.add(form)
            session.commit()
            session.refresh(form)

        fields = {
            "name": data.lead_name,
            "email": data.lead_email,
            "phone": data.lead_phone,
            "company": data.company_name,
            "title": data.job_title,
        }
        leadgen_id = f"msim_{uuid.uuid4().hex[:12]}"
        submission = service.record_submission(
            session,
            org,
            provider="meta",
            fields=fields,
            form=form,
            provider_submission_id=leadgen_id,
            provider_form_id=form.provider_form_id,
            campaign_external_id=data.campaign_id or "camp_meta_001",
            source="meta_ads_simulator",
            payload={"simulated": True, "provider": "meta"},
        )
        return {
            "status": "success",
            "message": "Simulated Meta Ads Lead webhook processed successfully.",
            "lead_id": submission.lead_id,
            "form_id": form.provider_form_id,
            "form_name": form.name,
        }


@webhook_router.get("/meta")
def meta_webhook_verification(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
    session: Session = Depends(get_db),
):
    if hub_mode != "subscribe" or not service.verify_meta_verify_token(hub_verify_token, session=session):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Verification failed.")
    return int(hub_challenge) if hub_challenge and hub_challenge.isdigit() else hub_challenge


@webhook_router.post("/meta")
async def meta_webhook(request: Request, session: Session = Depends(get_db)):
    """Meta Lead Ads delivery. Requires a valid X-Hub-Signature-256."""
    raw = await request.body()
    if not service.verify_meta_signature(raw, request.headers.get("x-hub-signature-256"), session=session):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid webhook signature.")

    try:
        payload = json.loads(raw or b"{}")
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid JSON body.")

    accepted = 0
    pending = 0
    for entry in payload.get("entry", []):
        entry_page_id = str(entry.get("id") or "")
        for change in entry.get("changes", []):
            value = change.get("value") or {}
            leadgen_id = value.get("leadgen_id")
            form_id = value.get("form_id")
            page_id = str(value.get("page_id") or entry_page_id or "")
            if not leadgen_id:
                continue
            event_id = str(leadgen_id)

            form, organization = service.resolve_or_create_meta_form(
                session, form_id=form_id, page_id=page_id
            )
            if organization is None:
                logger.warning("Meta lead %s has no matching organization form.", leadgen_id)
                continue
            if not service.record_webhook_receipt(
                session, provider="meta", event_id=event_id, organization_id=organization.id
            ):
                continue
            connection = session.scalar(
                select(AdConnection)
                .where(
                    AdConnection.organization_id == organization.id,
                    AdConnection.provider == "meta",
                )
                .order_by(AdConnection.created_at)
            )
            try:
                service.process_meta_leadgen(
                    session, organization, connection, event_id, form=form
                )
                accepted += 1
            except (ProviderNotConfigured, ProviderError) as exc:
                # Keep the delivery so an operator can process it once credentials exist.
                service.store_received_submission(
                    session,
                    organization,
                    provider="meta",
                    provider_submission_id=event_id,
                    provider_form_id=str(form_id) if form_id else None,
                    payload=value,
                    error=str(exc),
                )
                pending += 1

    return {"status": "ok", "accepted": accepted, "pending": pending}


@webhook_router.post("/google")
def google_lead_webhook(data: GoogleLeadWebhook, session: Session = Depends(get_db)):
    """Google Ads lead-form delivery, authenticated with the shared form key."""
    if not service.verify_google_key(data.google_key, session=session):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid lead form key.")

    matched_org = service.get_organization_by_google_key(session, data.google_key)
    form, organization = service.resolve_or_create_google_form(
        session,
        form_id=data.form_id,
        matched_org=matched_org,
        campaign_id=data.campaign_id,
    )

    if organization is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Could not determine tenant organization for this Google Ads lead.",
        )

    if not service.record_webhook_receipt(
        session, provider="google", event_id=data.lead_id, organization_id=organization.id
    ):
        return {"status": "duplicate"}

    fields = service.google_lead_fields(data.user_column_data)
    if data.is_test or (not fields.get("email") and not fields.get("phone")):
        if data.is_test:
            fields.setdefault("name", "Google Ads Test Lead")
            fields.setdefault("email", f"test_{data.lead_id}@googleads.test")
            fields.setdefault("company", "Google Ads Webhook Verification")

    submission = service.record_submission(
        session,
        organization,
        provider="google",
        fields=fields,
        form=form,
        provider_submission_id=data.lead_id,
        provider_form_id=data.form_id,
        campaign_external_id=data.campaign_id,
        source="google_lead_form",
        payload=data.model_dump(),
    )
    return {
        "status": submission.status,
        "lead_id": submission.lead_id,
        "is_test": data.is_test,
    }
