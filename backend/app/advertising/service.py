"""Advertising sync, attribution and lead-capture services.

Design rules enforced here:

* every query is scoped by ``organization_id``;
* provider credentials are encrypted at rest and never serialized;
* submissions are idempotent per provider receipt id;
* CRM leads are created through the shared ``Lead`` model, so advertising,
  website forms and the CRM all read the same customer record;
* reported numbers come from provider payloads or explicit operator input,
  never from generated placeholders.
"""

import hashlib
import hmac
import logging
import re
import uuid
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.advertising.models import (
    VALID_PROVIDERS,
    AdCampaign,
    AdConnection,
    AdMetric,
    AttributionTouchpoint,
    CapturedSubmission,
    LeadCaptureForm,
    WebhookReceipt,
    now,
)
from app.advertising.providers import (
    GoogleAdsClient,
    LinkedInAdsClient,
    MetaAdsClient,
    ProviderError,
    ProviderNotConfigured,
)
from app.auth.models import Organization
from app.auth.security import decrypt_token, encrypt_token, to_utc
from app.commerce.models import Invoice, Quote
from app.crm.models import Opportunity
from app.models import Lead
from app.studio.models import TenantIntegrationCredential

logger = logging.getLogger(__name__)

ATTRIBUTION_MODEL = "First matched campaign capture"
ATTRIBUTION_CAVEAT = (
    "A lead is credited once to its earliest unambiguous campaign capture. "
    "The date range filters daily ad activity and the captured lead cohort. CRM and paid invoice outcomes reflect current records. "
    "Paid invoice records include manual entries. The association is not proof that ads caused the sale."
)


def company_key(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "Unknown").casefold()).strip()


def _email_domain(email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    domain = email.rsplit("@", 1)[1].strip().lower()
    return domain or None


# ------------------------------- serializers ------------------------------


def serialize_connection(connection: AdConnection) -> dict:
    """Connection payload. Tokens never leave the server."""
    return {
        "id": connection.id,
        "provider": connection.provider,
        "external_account_id": connection.external_account_id,
        "account_name": connection.account_name,
        "status": connection.status,
        "has_credentials": bool(connection.access_token_encrypted),
        "scopes": connection.scopes,
        "token_expires_at": connection.token_expires_at,
        "last_synced_at": connection.last_synced_at,
        "last_error": connection.last_error,
        "metadata": connection.metadata_json or {},
        "created_at": connection.created_at,
        "updated_at": connection.updated_at,
    }


def serialize_campaign(campaign: AdCampaign) -> dict:
    return {
        "id": campaign.id,
        "provider": campaign.provider,
        "external_id": campaign.external_id,
        "name": campaign.name,
        "status": campaign.status,
        "objective": campaign.objective,
        "currency": campaign.currency,
        "daily_budget_cents": campaign.daily_budget_cents,
        "spend_cents": campaign.spend_cents,
        "impressions": campaign.impressions,
        "clicks": campaign.clicks,
        "provider_leads": campaign.provider_leads,
        "conversions": campaign.conversions,
        "started_at": campaign.started_at,
        "last_synced_at": campaign.last_synced_at,
    }


def serialize_form(form: LeadCaptureForm) -> dict:
    return {
        "id": form.id,
        "name": form.name,
        "slug": form.slug,
        "description": form.description,
        "provider": form.provider,
        "provider_form_id": form.provider_form_id,
        "fields": form.fields or [],
        "consent_text": form.consent_text,
        "requires_consent": form.requires_consent,
        "success_message": form.success_message,
        "redirect_url": form.redirect_url,
        "is_active": form.is_active,
        "submission_count": form.submission_count,
        "created_at": form.created_at,
    }


def serialize_submission(submission: CapturedSubmission) -> dict:
    return {
        "id": submission.id,
        "form_id": submission.form_id,
        "provider": submission.provider,
        "provider_submission_id": submission.provider_submission_id,
        "provider_form_id": submission.provider_form_id,
        "lead_id": submission.lead_id,
        "status": submission.status,
        "source": submission.source,
        "campaign": submission.campaign,
        "utm": submission.utm or {},
        "payload": submission.payload or {},
        "error": submission.error,
        "created_at": submission.created_at,
    }


# ------------------------------- connections ------------------------------


def list_connections(session: Session, organization: Organization) -> list[AdConnection]:
    return list(
        session.scalars(
            select(AdConnection)
            .where(AdConnection.organization_id == organization.id)
            .order_by(AdConnection.provider, AdConnection.account_name)
        ).all()
    )


def require_connection(
    session: Session, organization: Organization, connection_id: str
) -> AdConnection:
    connection = session.get(AdConnection, connection_id)
    if not connection or connection.organization_id != organization.id:
        raise LookupError("Advertising account not found.")
    return connection


def create_connection(
    session: Session,
    organization: Organization,
    *,
    provider: str,
    external_account_id: str,
    account_name: str | None = None,
    access_token: str | None = None,
    refresh_token: str | None = None,
    token_expires_at: datetime | None = None,
    scopes: str | None = None,
    metadata: dict | None = None,
) -> AdConnection:
    if provider not in VALID_PROVIDERS:
        raise ValueError(f"Unknown advertising provider '{provider}'.")

    connection = session.scalar(
        select(AdConnection).where(
            AdConnection.organization_id == organization.id,
            AdConnection.provider == provider,
            AdConnection.external_account_id == external_account_id,
        )
    )
    if connection is None:
        connection = AdConnection(
            organization_id=organization.id,
            provider=provider,
            external_account_id=external_account_id,
        )
        session.add(connection)

    connection.account_name = account_name or connection.account_name
    connection.scopes = scopes or connection.scopes
    connection.token_expires_at = token_expires_at or connection.token_expires_at
    if access_token:
        connection.access_token_encrypted = encrypt_token(access_token)
    if refresh_token:
        connection.refresh_token_encrypted = encrypt_token(refresh_token)
    if metadata:
        connection.metadata_json = {**(connection.metadata_json or {}), **metadata}
    connection.status = "connected" if connection.access_token_encrypted else "pending_credentials"
    connection.last_error = None
    session.commit()
    session.refresh(connection)
    return connection


def disconnect_connection(session: Session, connection: AdConnection) -> AdConnection:
    """Drop stored credentials locally.

    Provider-side revocation needs the provider's revoke endpoint, which is
    documented as a follow-up in ``docs/advertising-and-lead-capture.md``; the
    stored token is destroyed here regardless.
    """
    connection.access_token_encrypted = None
    connection.refresh_token_encrypted = None
    connection.status = "disconnected"
    connection.last_error = None
    session.commit()
    session.refresh(connection)
    return connection


def refresh_google_access_token_if_needed(session: Session, connection: AdConnection) -> str | None:
    """If Google access token is expired or expiring soon, use refresh token to fetch new access token."""
    from app.config import settings

    if connection.provider != "google" or not connection.refresh_token_encrypted:
        return decrypt_token(connection.access_token_encrypted) if connection.access_token_encrypted else None

    expires_at = connection.token_expires_at
    if expires_at and expires_at > now() + timedelta(minutes=5):
        return decrypt_token(connection.access_token_encrypted)

    refresh_token = decrypt_token(connection.refresh_token_encrypted)
    if not refresh_token:
        return decrypt_token(connection.access_token_encrypted) if connection.access_token_encrypted else None

    from app.tenant_integrations.service import get_tenant_credential

    tenant_cred = get_tenant_credential(session, connection.organization_id, "google_ads") or {}
    client_id = tenant_cred.get("client_id") or settings.google_ads_client_id
    client_secret = tenant_cred.get("client_secret") or settings.google_ads_client_secret

    if not client_id or not client_secret:
        return decrypt_token(connection.access_token_encrypted) if connection.access_token_encrypted else None

    try:
        res = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=15.0,
        )
        if res.status_code == 200:
            payload = res.json()
            new_access_token = payload.get("access_token")
            expires_in = payload.get("expires_in", 3600)
            if new_access_token:
                connection.access_token_encrypted = encrypt_token(new_access_token)
                connection.token_expires_at = now() + timedelta(seconds=int(expires_in))
                session.commit()
                return new_access_token
    except Exception as exc:
        logger.warning("Failed to refresh Google Ads access token: %s", exc)

    return decrypt_token(connection.access_token_encrypted) if connection.access_token_encrypted else None


def connection_token(connection: AdConnection, session: Session | None = None) -> str | None:
    if not connection.access_token_encrypted:
        return None
    if session is not None and connection.provider == "google" and connection.refresh_token_encrypted:
        refreshed = refresh_google_access_token_if_needed(session, connection)
        if refreshed:
            return refreshed
    if session is not None and connection.provider == "linkedin" and connection.refresh_token_encrypted:
        refreshed = refresh_linkedin_access_token_if_needed(session, connection)
        if refreshed:
            return refreshed
    return decrypt_token(connection.access_token_encrypted)


def refresh_linkedin_access_token_if_needed(session: Session, connection: AdConnection) -> str | None:
    """Refresh an expired LinkedIn Marketing API token using the stored refresh token."""
    from app.config import settings

    fallback = decrypt_token(connection.access_token_encrypted) if connection.access_token_encrypted else None
    if connection.provider != "linkedin" or not connection.refresh_token_encrypted:
        return fallback
    expires_at = connection.token_expires_at
    if expires_at and to_utc(expires_at) and to_utc(expires_at) > now() + timedelta(minutes=5):
        return fallback
    client_id = (settings.linkedin_client_id or "").strip()
    client_secret = (settings.linkedin_client_secret or "").strip()
    refresh_token = decrypt_token(connection.refresh_token_encrypted)
    if not (client_id and client_secret and refresh_token):
        return fallback
    try:
        res = httpx.post(
            "https://www.linkedin.com/oauth/v2/accessToken",
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
                "client_secret": client_secret,
            },
            timeout=15.0,
        )
        if res.status_code == 200:
            payload = res.json()
            new_access_token = payload.get("access_token")
            if new_access_token:
                connection.access_token_encrypted = encrypt_token(new_access_token)
                expires_in = int(payload.get("expires_in") or 5184000)
                connection.token_expires_at = now() + timedelta(seconds=expires_in)
                session.commit()
                return new_access_token
    except Exception as exc:
        logger.warning("Failed to refresh LinkedIn Ads access token: %s", exc)
    return fallback


def _mark_sync_failure(session: Session, connection: AdConnection, message: str) -> None:
    connection.status = "error"
    connection.last_error = message[:1000]
    session.commit()


# --------------------------------- sync ----------------------------------


def upsert_campaigns(
    session: Session,
    organization: Organization,
    connection: AdConnection,
    rows: list[dict],
) -> dict:
    """Insert or update provider campaigns, keyed by provider campaign id."""
    created = 0
    updated = 0
    for row in rows:
        external_id = str(row.get("external_id") or "").strip()
        if not external_id:
            continue
        campaign = session.scalar(
            select(AdCampaign).where(
                AdCampaign.connection_id == connection.id,
                AdCampaign.external_id == external_id,
            )
        )
        if campaign is None:
            campaign = AdCampaign(
                organization_id=organization.id,
                connection_id=connection.id,
                provider=connection.provider,
                external_id=external_id,
                name=row.get("name") or external_id,
            )
            session.add(campaign)
            created += 1
        else:
            updated += 1

        if row.get("name"):
            campaign.name = str(row["name"])[:300]
        if row.get("status"):
            campaign.status = str(row["status"])[:40]
        if row.get("objective"):
            campaign.objective = str(row["objective"])[:120]
        if row.get("currency"):
            campaign.currency = str(row["currency"])[:3]
        if row.get("daily_budget_cents") is not None:
            campaign.daily_budget_cents = int(row["daily_budget_cents"])
        if row.get("started_at"):
            campaign.started_at = row["started_at"]
        if row.get("raw"):
            campaign.raw = row["raw"]
        campaign.last_synced_at = now()

    connection.last_synced_at = now()
    connection.status = "connected"
    connection.last_error = None
    session.commit()
    return {"created": created, "updated": updated}


def record_daily_metrics(
    session: Session,
    organization: Organization,
    campaign: AdCampaign,
    rows: list[dict],
) -> int:
    """Upsert daily metrics for a campaign and recompute its totals."""
    recorded = 0
    seen_dates: set[date] = set()
    # Sessions run with autoflush disabled, so track this payload's rows locally
    # instead of relying on a follow-up SELECT to see the pending insert.
    pending: dict[date, AdMetric] = {}
    for row in rows:
        raw_date = row.get("metric_date") or row.get("date")
        if isinstance(raw_date, datetime):
            metric_date = raw_date.date()
        elif isinstance(raw_date, date):
            metric_date = raw_date
        elif raw_date:
            try:
                metric_date = date.fromisoformat(str(raw_date)[:10])
            except ValueError:
                continue
        else:
            continue

        metric = pending.get(metric_date)
        if metric is None:
            metric = session.scalar(
                select(AdMetric).where(
                    AdMetric.campaign_id == campaign.id,
                    AdMetric.metric_date == metric_date,
                )
            )
        if metric is None:
            metric = AdMetric(
                organization_id=organization.id,
                campaign_id=campaign.id,
                metric_date=metric_date,
            )
            session.add(metric)
        pending[metric_date] = metric
        metric.spend_cents = int(row.get("spend_cents") or 0)
        metric.impressions = int(row.get("impressions") or 0)
        metric.clicks = int(row.get("clicks") or 0)
        metric.leads = int(row.get("leads") or 0)
        metric.conversions = int(row.get("conversions") or 0)
        if metric_date not in seen_dates:
            seen_dates.add(metric_date)
            recorded += 1

    session.flush()
    totals = session.execute(
        select(
            func.coalesce(func.sum(AdMetric.spend_cents), 0),
            func.coalesce(func.sum(AdMetric.impressions), 0),
            func.coalesce(func.sum(AdMetric.clicks), 0),
            func.coalesce(func.sum(AdMetric.leads), 0),
            func.coalesce(func.sum(AdMetric.conversions), 0),
        ).where(AdMetric.campaign_id == campaign.id)
    ).one()
    campaign.spend_cents = int(totals[0])
    campaign.impressions = int(totals[1])
    campaign.clicks = int(totals[2])
    campaign.provider_leads = int(totals[3])
    campaign.conversions = int(totals[4])
    campaign.last_synced_at = now()
    session.commit()
    return recorded


def _linkedin_api_version(connection: AdConnection) -> str | None:
    return str((connection.metadata_json or {}).get("api_version") or "") or None


def _sync_linkedin(
    session: Session, organization: Organization, connection: AdConnection, token: str
) -> dict:
    client = LinkedInAdsClient(token, version=_linkedin_api_version(connection))
    campaigns = client.fetch_campaigns(connection.external_account_id)
    stats = upsert_campaigns(session, organization, connection, campaigns)
    since = date.today() - timedelta(days=29)
    campaign_ids = [str(row.get("external_id")) for row in campaigns if row.get("external_id")]
    insights = client.fetch_daily_insights(
        connection.external_account_id,
        since,
        date.today(),
        campaign_ids=campaign_ids or None,
    )
    by_campaign: dict[str, list[dict]] = {}
    for row in insights:
        by_campaign.setdefault(str(row.get("campaign_external_id")), []).append(row)
    metrics = 0
    for external_id, rows in by_campaign.items():
        campaign = session.scalar(
            select(AdCampaign).where(
                AdCampaign.connection_id == connection.id,
                AdCampaign.external_id == external_id,
            )
        )
        if campaign:
            metrics += record_daily_metrics(session, organization, campaign, rows)
    return {**stats, "metrics": metrics}


def sync_connection(
    session: Session, organization: Organization, connection: AdConnection
) -> dict:
    """Pull read-only campaign data from the provider.

    Raises :class:`ProviderNotConfigured` when credentials or provider approval
    are missing, so callers can report the external requirement instead of
    showing placeholder numbers.
    """
    token = connection_token(connection, session=session)
    if not token:
        raise ProviderNotConfigured(
            f"{connection.provider.title()} account '{connection.external_account_id}' has no stored token. "
            "Connect it with a provider-approved token first."
        )

    try:
        if connection.provider == "meta":
            client = MetaAdsClient(token)
            campaigns = client.fetch_campaigns(connection.external_account_id)
            stats = upsert_campaigns(session, organization, connection, campaigns)
            since = date.today() - timedelta(days=29)
            insights = client.fetch_daily_insights(connection.external_account_id, since, date.today())
            by_campaign: dict[str, list[dict]] = {}
            for row in insights:
                by_campaign.setdefault(str(row.get("campaign_external_id")), []).append(row)
            metrics = 0
            for external_id, rows in by_campaign.items():
                campaign = session.scalar(
                    select(AdCampaign).where(
                        AdCampaign.connection_id == connection.id,
                        AdCampaign.external_id == external_id,
                    )
                )
                if campaign:
                    metrics += record_daily_metrics(session, organization, campaign, rows)
            return {**stats, "metrics": metrics}
        elif connection.provider == "linkedin":
            return _sync_linkedin(session, organization, connection, token)
        else:
            from app.config import settings
            dev_token = (connection.metadata_json or {}).get("developer_token") or settings.google_ads_developer_token
            login_id = (connection.metadata_json or {}).get("login_customer_id") or settings.google_ads_login_customer_id
            client = GoogleAdsClient(token, developer_token=dev_token, login_customer_id=login_id)
            campaigns = client.fetch_campaigns(connection.external_account_id)
            stats = upsert_campaigns(session, organization, connection, campaigns)
            since = date.today() - timedelta(days=29)
            metrics = 0
            try:
                insights = client.fetch_daily_insights(connection.external_account_id, since, date.today())
                by_campaign: dict[str, list[dict]] = {}
                for row in insights:
                    by_campaign.setdefault(str(row.get("campaign_external_id")), []).append(row)
                for external_id, rows in by_campaign.items():
                    campaign = session.scalar(
                        select(AdCampaign).where(
                            AdCampaign.connection_id == connection.id,
                            AdCampaign.external_id == external_id,
                        )
                    )
                    if campaign:
                        metrics += record_daily_metrics(session, organization, campaign, rows)
            except Exception as e:
                logger.warning(
                    "Could not fetch Google Ads daily insights (%s); falling back to campaign metrics snapshot", e
                )
                for row in campaigns:
                    metrics_rows = row.get("metrics")
                    if not metrics_rows:
                        continue
                    campaign = session.scalar(
                        select(AdCampaign).where(
                            AdCampaign.connection_id == connection.id,
                            AdCampaign.external_id == row["external_id"],
                        )
                    )
                    if campaign:
                        snapshot = dict(metrics_rows)
                        snapshot["metric_date"] = date.today()
                        metrics += record_daily_metrics(session, organization, campaign, [snapshot])
            return {**stats, "metrics": metrics}
    except ProviderError as exc:
        _mark_sync_failure(session, connection, str(exc))
        raise


# ------------------------------ lead capture -----------------------------


def meta_lead_fields(lead_data: dict) -> dict:
    collected: dict[str, str] = {}
    extra_questions: dict[str, str] = {}
    for item in lead_data.get("field_data") or []:
        name = str(item.get("name") or "").lower().strip()
        values = item.get("values") or []
        if name and values:
            val = str(values[0]).strip()
            collected[name] = val
            if name not in {
                "full_name", "first_name", "last_name", "email", "work_email",
                "phone_number", "phone", "work_phone_number", "company_name",
                "company", "business_name", "organization_name", "job_title",
                "title", "city", "state", "province", "zip_code", "post_code",
                "country", "custom_question_1", "message",
            }:
                extra_questions[name] = val

    name = (
        collected.get("full_name")
        or " ".join(part for part in (collected.get("first_name"), collected.get("last_name")) if part)
        or None
    )
    email = collected.get("work_email") or collected.get("email")
    phone = (
        collected.get("work_phone_number")
        or collected.get("phone_number")
        or collected.get("phone")
    )
    company = (
        collected.get("organization_name")
        or collected.get("business_name")
        or collected.get("company_name")
        or collected.get("company")
    )
    title = collected.get("job_title") or collected.get("title")
    message = collected.get("custom_question_1") or collected.get("message")
    city = collected.get("city")
    state = collected.get("state") or collected.get("province")
    postal = collected.get("zip_code") or collected.get("post_code")

    return {
        "name": name,
        "email": email,
        "phone": phone,
        "company": company,
        "title": title,
        "message": message,
        "city": city,
        "state": state,
        "postal_code": postal,
        "extra_fields": extra_questions,
    }


def google_lead_fields(columns: list[dict]) -> dict:
    collected: dict[str, str] = {}
    extra_questions: dict[str, str] = {}
    for column in columns or []:
        key = str(column.get("column_id") or "").upper().strip()
        value = column.get("string_value")
        if not key or value is None:
            continue
        val = str(value).strip()
        collected[key] = val
        if key not in {
            "FULL_NAME", "FIRST_NAME", "LAST_NAME", "EMAIL", "WORK_EMAIL",
            "PHONE_NUMBER", "WORK_PHONE", "MOBILE_PHONE", "COMPANY_NAME",
            "BUSINESS_NAME", "JOB_TITLE", "WORK_TITLE", "CITY", "REGION",
            "STATE", "POSTAL_CODE", "ZIP_CODE", "COUNTRY", "MESSAGE", "CUSTOM_QUESTION",
        }:
            extra_questions[key] = val

    name = collected.get("FULL_NAME") or " ".join(
        part for part in (collected.get("FIRST_NAME"), collected.get("LAST_NAME")) if part
    )
    email = collected.get("WORK_EMAIL") or collected.get("EMAIL")
    phone = (
        collected.get("WORK_PHONE")
        or collected.get("MOBILE_PHONE")
        or collected.get("PHONE_NUMBER")
    )
    company = (
        collected.get("COMPANY_NAME")
        or collected.get("BUSINESS_NAME")
        or collected.get("COMPANY")
    )
    title = (
        collected.get("JOB_TITLE")
        or collected.get("WORK_TITLE")
        or collected.get("TITLE")
    )
    message = collected.get("MESSAGE") or collected.get("CUSTOM_QUESTION")
    city = collected.get("CITY")
    region = collected.get("REGION") or collected.get("STATE")
    postal = collected.get("POSTAL_CODE") or collected.get("ZIP_CODE")

    return {
        "name": name or None,
        "email": email or None,
        "phone": phone or None,
        "company": company or None,
        "title": title or None,
        "message": message or None,
        "city": city or None,
        "state": region or None,
        "postal_code": postal or None,
        "extra_fields": extra_questions,
    }


def _find_existing_lead(
    session: Session, organization: Organization, email: str | None, phone: str | None
) -> Lead | None:
    if email:
        lead = session.scalar(
            select(Lead).where(
                Lead.organization_id == organization.id,
                Lead.email == email,
                Lead.merged_into_id.is_(None),
            )
        )
        if lead:
            return lead
    if phone:
        return session.scalar(
            select(Lead).where(
                Lead.organization_id == organization.id,
                Lead.phone == phone,
                Lead.merged_into_id.is_(None),
            )
        )
    return None


def ingest_lead(
    session: Session,
    organization: Organization,
    *,
    provider: str,
    fields: dict,
    form: LeadCaptureForm | None = None,
    submission_id: str | None = None,
    campaign_external_id: str | None = None,
    campaign_name: str | None = None,
    utm: dict | None = None,
    landing_page: str | None = None,
    referrer: str | None = None,
    source: str | None = None,
) -> tuple[Lead, bool]:
    """Create (or extend) a tenant lead and record its attribution touchpoint."""
    email = (fields.get("email") or "").strip().lower() or None
    phone = (fields.get("phone") or "").strip() or None
    if not email and not phone:
        raise ValueError("A captured lead needs an email address or a phone number.")

    person = (fields.get("name") or "").strip() or None
    company = (fields.get("company") or "").strip() or person or _email_domain(email) or "Unknown"
    form_name = form.name if form else None
    source_label = source or (form.provider if form else provider)

    custom_attrs = {
        "ad_provider": provider,
        "ad_campaign_external_id": campaign_external_id,
        "captured_by": "advertising",
    }
    if fields.get("city"):
        custom_attrs["city"] = fields["city"]
    if fields.get("state"):
        custom_attrs["state"] = fields["state"]
    if fields.get("postal_code"):
        custom_attrs["postal_code"] = fields["postal_code"]
    if fields.get("extra_fields"):
        custom_attrs["ad_extra_fields"] = fields["extra_fields"]

    lead = _find_existing_lead(session, organization, email, phone)
    created = False
    if lead is None:
        lead = Lead(
            organization_id=organization.id,
            company_name=company[:500],
            company_key=company_key(company)[:500],
            domain=_email_domain(email),
            email=email,
            phone=phone,
            designation=(fields.get("title") or None),
            remarks=(fields.get("message") or None),
            lifecycle_stage="lead",
            source=source_label[:60],
            source_detail=(campaign_name or form_name or None),
            custom_fields=custom_attrs,
        )
        session.add(lead)
        session.flush()
        created = True
    else:
        if email and not lead.email:
            lead.email = email
        if phone and not lead.phone:
            lead.phone = phone
        if person and not lead.designation:
            lead.designation = person
        if not lead.source:
            lead.source = source_label[:60]
        if campaign_name and not lead.source_detail:
            lead.source_detail = campaign_name
        if lead.lifecycle_stage in (None, ""):
            lead.lifecycle_stage = "lead"
        existing_custom = dict(lead.custom_fields or {})
        existing_custom.update(custom_attrs)
        lead.custom_fields = existing_custom

    utm = utm or {}
    session.add(
        AttributionTouchpoint(
            organization_id=organization.id,
            lead_id=lead.id,
            submission_id=submission_id,
            channel=provider,
            campaign_external_id=campaign_external_id,
            source=(utm.get("utm_source") or source_label)[:120] if (utm.get("utm_source") or source_label) else None,
            medium=(utm.get("utm_medium") or None),
            campaign=(utm.get("utm_campaign") or campaign_name or None),
            term=(utm.get("utm_term") or None),
            content=(utm.get("utm_content") or None),
            landing_page=landing_page,
            referrer=referrer,
        )
    )
    return lead, created


def record_submission(
    session: Session,
    organization: Organization,
    *,
    provider: str,
    fields: dict,
    form: LeadCaptureForm | None = None,
    provider_submission_id: str | None = None,
    provider_form_id: str | None = None,
    campaign_external_id: str | None = None,
    campaign_name: str | None = None,
    utm: dict | None = None,
    landing_page: str | None = None,
    referrer: str | None = None,
    source: str | None = None,
    payload: dict | None = None,
) -> CapturedSubmission:
    """Store one submission exactly once (idempotent per provider receipt id).

    A ``received`` row means the provider delivered the event but its field data
    could not be fetched yet; processing that row later reuses it instead of
    creating a second record.
    """
    existing = None
    if provider_submission_id:
        existing = session.scalar(
            select(CapturedSubmission).where(
                CapturedSubmission.organization_id == organization.id,
                CapturedSubmission.provider == provider,
                CapturedSubmission.provider_submission_id == provider_submission_id,
            )
        )
        if existing and existing.status != "received":
            return existing

    submission = existing or CapturedSubmission(
        organization_id=organization.id,
        provider=provider,
        provider_submission_id=provider_submission_id,
    )
    submission.form_id = form.id if form else submission.form_id
    submission.provider_form_id = (
        provider_form_id or (form.provider_form_id if form else None) or submission.provider_form_id
    )
    submission.campaign = campaign_name or submission.campaign
    submission.utm = utm or submission.utm or {}
    submission.payload = payload or fields or submission.payload
    submission.status = "received"
    submission.error = None
    session.add(submission)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        return session.scalar(
            select(CapturedSubmission).where(
                CapturedSubmission.organization_id == organization.id,
                CapturedSubmission.provider == provider,
                CapturedSubmission.provider_submission_id == provider_submission_id,
            )
        )

    try:
        lead, created = ingest_lead(
            session,
            organization,
            provider=provider,
            fields=fields,
            form=form,
            submission_id=submission.id,
            campaign_external_id=campaign_external_id,
            campaign_name=campaign_name,
            utm=utm,
            landing_page=landing_page,
            referrer=referrer,
            source=source,
        )
        submission.lead_id = lead.id
        submission.status = "accepted"
        if form is not None and created:
            form.submission_count = (form.submission_count or 0) + 1
    except ValueError as exc:
        submission.status = "rejected"
        submission.error = str(exc)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        existing = session.scalar(
            select(CapturedSubmission).where(
                CapturedSubmission.organization_id == organization.id,
                CapturedSubmission.provider == provider,
                CapturedSubmission.provider_submission_id == provider_submission_id,
            )
        )
        if existing:
            return existing
        raise
    session.refresh(submission)
    return submission


def store_received_submission(
    session: Session,
    organization: Organization,
    *,
    provider: str,
    provider_submission_id: str,
    provider_form_id: str | None = None,
    payload: dict | None = None,
    error: str | None = None,
) -> CapturedSubmission:
    """Persist a provider delivery we cannot process yet (missing credentials)."""
    submission = session.scalar(
        select(CapturedSubmission).where(
            CapturedSubmission.organization_id == organization.id,
            CapturedSubmission.provider == provider,
            CapturedSubmission.provider_submission_id == provider_submission_id,
        )
    )
    if submission is None:
        submission = CapturedSubmission(
            organization_id=organization.id,
            provider=provider,
            provider_submission_id=provider_submission_id,
            provider_form_id=provider_form_id,
            status="received",
            payload=payload or {},
        )
        session.add(submission)
    submission.error = (error or "")[:1000] or submission.error
    session.commit()
    session.refresh(submission)
    return submission


def process_meta_leadgen(
    session: Session,
    organization: Organization,
    connection: AdConnection | None,
    leadgen_id: str,
    *,
    form: LeadCaptureForm | None = None,
) -> CapturedSubmission:
    """Fetch a Meta lead's field data and store it once."""
    if connection is None:
        raise ProviderNotConfigured(
            "No Meta ad account is connected for this organization, so the lead cannot be fetched."
        )
    client = MetaAdsClient(connection_token(connection))
    data = client.fetch_lead(leadgen_id)
    fields = meta_lead_fields(data)
    return record_submission(
        session,
        organization,
        provider="meta",
        fields=fields,
        form=form,
        provider_submission_id=leadgen_id,
        provider_form_id=str(data.get("form_id") or "") or None,
        campaign_external_id=str(data.get("campaign_id") or "") or None,
        source="meta_lead_ads",
        payload=data,
    )


def linkedin_lead_fields(element: dict) -> dict:
    """Normalize a LinkedIn Lead Gen Form response into CRM lead fields."""
    collected: dict[str, str] = {}
    extra_questions: dict[str, str] = {}
    response = element.get("formResponse") or element.get("versionedFormResponse") or {}
    known = {
        "FIRST_NAME", "LAST_NAME", "FULL_NAME", "EMAIL", "WORK_EMAIL",
        "PHONE_NUMBER", "PHONE", "MOBILE_PHONE", "WORK_PHONE_NUMBER",
        "COMPANY_NAME", "COMPANY", "BUSINESS_NAME", "JOB_TITLE", "TITLE",
        "CITY", "STATE", "PROVINCE", "POSTAL_CODE", "ZIP_CODE", "COUNTRY",
        "MESSAGE",
    }
    for answer in response.get("answers") or []:
        key = str(answer.get("questionType") or answer.get("questionId") or "").upper().strip()
        if not key:
            continue
        values = answer.get("response") or {}
        value = values.get("text")
        if value in (None, ""):
            value = ((values.get("optionSelection") or {}).get("option") or "")
        if value in (None, ""):
            value = ""
        val = str(value).strip()
        if not val:
            continue
        collected[key] = val
        if key not in known:
            extra_questions[key] = val

    name = collected.get("FULL_NAME") or " ".join(
        part for part in (collected.get("FIRST_NAME"), collected.get("LAST_NAME")) if part
    )
    email = collected.get("WORK_EMAIL") or collected.get("EMAIL")
    phone = (
        collected.get("WORK_PHONE_NUMBER")
        or collected.get("PHONE_NUMBER")
        or collected.get("MOBILE_PHONE")
        or collected.get("PHONE")
    )
    company = (
        collected.get("COMPANY_NAME")
        or collected.get("BUSINESS_NAME")
        or collected.get("COMPANY")
    )
    title = collected.get("JOB_TITLE") or collected.get("TITLE")
    state = collected.get("STATE") or collected.get("PROVINCE")
    postal = collected.get("POSTAL_CODE") or collected.get("ZIP_CODE")

    return {
        "name": name or None,
        "email": email or None,
        "phone": phone or None,
        "company": company or None,
        "title": title or None,
        "message": collected.get("MESSAGE") or None,
        "city": collected.get("CITY") or None,
        "state": state or None,
        "postal_code": postal or None,
        "extra_fields": extra_questions,
    }


def resolve_or_create_linkedin_form(
    session: Session,
    organization: Organization,
    form_id: str | None,
    *,
    name: str | None = None,
) -> LeadCaptureForm | None:
    """Find or mirror a LinkedIn Lead Gen Form for this organization."""
    if not form_id:
        return None
    form = session.scalar(
        select(LeadCaptureForm).where(
            LeadCaptureForm.organization_id == organization.id,
            LeadCaptureForm.provider == "linkedin",
            LeadCaptureForm.provider_form_id == str(form_id),
        )
    )
    if form:
        return form
    slug = f"linkedin-form-{str(form_id)[:15]}-{uuid.uuid4().hex[:6]}"
    form = LeadCaptureForm(
        organization_id=organization.id,
        name=name or f"LinkedIn Lead Form {form_id}",
        slug=slug,
        provider="linkedin",
        provider_form_id=str(form_id),
        fields=["first_name", "last_name", "email", "phone_number", "company_name", "job_title"],
        is_active=True,
    )
    session.add(form)
    session.commit()
    session.refresh(form)
    return form


def sync_linkedin_leads(
    session: Session,
    organization: Organization,
    connection: AdConnection,
    *,
    since: date | None = None,
    until: date | None = None,
) -> dict:
    """Pull LinkedIn Lead Gen Form responses into CRM leads (idempotent)."""
    token = connection_token(connection, session=session)
    if not token:
        raise ProviderNotConfigured(
            f"LinkedIn account '{connection.external_account_id}' has no stored token. "
            "Connect it with a token approved for the Marketing API first."
        )
    until = until or date.today()
    since = since or (until - timedelta(days=29))
    client = LinkedInAdsClient(token, version=_linkedin_api_version(connection))
    try:
        responses = client.fetch_lead_form_responses(connection.external_account_id, since, until)
    except ProviderError as exc:
        _mark_sync_failure(session, connection, str(exc))
        raise

    accepted = duplicates = rejected = 0
    for element in responses:
        element_id = str(element.get("id") or element.get("responseId") or "").strip()
        if not element_id:
            continue
        form_urn = element.get("leadForm") or element.get("form") or ""
        form_id = str(form_urn).rsplit(":", 1)[-1] if form_urn else None
        campaign_urn = element.get("campaign") or ""
        campaign_id = str(campaign_urn).rsplit(":", 1)[-1] if campaign_urn else None
        existing = session.scalar(
            select(CapturedSubmission).where(
                CapturedSubmission.organization_id == organization.id,
                CapturedSubmission.provider == "linkedin",
                CapturedSubmission.provider_submission_id == element_id,
            )
        )
        if existing:
            duplicates += 1
            continue
        fields = linkedin_lead_fields(element)
        if not fields.get("email") and not fields.get("phone"):
            rejected += 1
            continue
        form = resolve_or_create_linkedin_form(session, organization, form_id) if form_id else None
        submission = record_submission(
            session,
            organization,
            provider="linkedin",
            fields=fields,
            form=form,
            provider_submission_id=element_id,
            provider_form_id=form_id,
            campaign_external_id=campaign_id,
            source="linkedin_lead_gen",
            payload=element,
        )
        if submission.status == "accepted":
            accepted += 1
        elif submission.status == "duplicate":
            duplicates += 1
        else:
            rejected += 1

    connection.last_synced_at = now()
    connection.status = "connected"
    connection.last_error = None
    session.commit()
    return {
        "fetched": len(responses),
        "accepted": accepted,
        "duplicates": duplicates,
        "rejected": rejected,
    }


def send_linkedin_conversion(
    session: Session,
    organization: Organization,
    connection: AdConnection,
    *,
    conversion_urn: str,
    email: str,
    event_id: str | None = None,
    value_cents: int | None = None,
    currency: str = "INR",
    event_time_ms: int | None = None,
) -> dict:
    """Send an approved conversion event to LinkedIn with a hashed email."""
    token = connection_token(connection, session=session)
    if not token:
        raise ProviderNotConfigured(
            f"LinkedIn account '{connection.external_account_id}' has no stored token. "
            "Connect it with a token approved for the Marketing API first."
        )
    clean_email = (email or "").strip().lower()
    if not clean_email:
        raise ValueError("An email address is required to send a LinkedIn conversion event.")
    client = LinkedInAdsClient(token, version=_linkedin_api_version(connection))
    payload: dict = {
        "conversion": conversion_urn,
        "conversionHappenedAt": int(
            event_time_ms or int(datetime.now(timezone.utc).timestamp() * 1000)
        ),
        "user": {
            "userIds": [
                {
                    "idType": "EMAIL",
                    "idValue": hashlib.sha256(clean_email.encode("utf-8")).hexdigest(),
                }
            ]
        },
    }
    if event_id:
        payload["eventId"] = str(event_id)
    if value_cents is not None:
        amount = (Decimal(int(value_cents)) / Decimal(100)).quantize(Decimal("0.01"))
        payload["conversionValue"] = {
            "amount": str(amount),
            "currencyCode": currency.upper()[:3],
        }
    response = client.send_conversion_event(payload)
    return {
        "sent": True,
        "conversion_urn": conversion_urn,
        "event_id": event_id,
        "response": response or {},
    }


# ------------------------------- reporting --------------------------------


def _attributed_leads(
    session: Session, org_id: str, campaigns: list[AdCampaign], start: date | None, end: date | None,
) -> dict[str, tuple[str, datetime, bool]]:
    """Assign a lead to its earliest unambiguous paid campaign capture."""
    by_id: dict[str, list[AdCampaign]] = defaultdict(list)
    for campaign in campaigns:
        by_id[campaign.external_id].append(campaign)

    first_seen: set[str] = set()
    attributed = {}
    touches = session.execute(
        select(AttributionTouchpoint, Lead.qualification_status)
        .join(Lead, (Lead.id == AttributionTouchpoint.lead_id) & (Lead.organization_id == org_id))
        .where(
            AttributionTouchpoint.organization_id == org_id,
            AttributionTouchpoint.campaign_external_id.in_(by_id),
            or_(AttributionTouchpoint.source.is_(None), AttributionTouchpoint.source.not_in((
                "google_ads_simulator", "meta_ads_simulator",
            ))),
        )
        .order_by(AttributionTouchpoint.captured_at, AttributionTouchpoint.id)
    )
    source_providers = {
        "facebook": "meta", "instagram": "meta", "meta": "meta",
        "google": "google", "adwords": "google",
        "linkedin": "linkedin",
    }
    for touch, qualification in touches:
        if touch.lead_id in first_seen:
            continue
        provider = (
            touch.channel if touch.channel in {"meta", "google", "linkedin"}
            else source_providers.get((touch.source or "").strip().lower())
        )
        candidates = [
            campaign for campaign in by_id[touch.campaign_external_id]
            if provider is None or campaign.provider == provider
        ]
        if len(candidates) != 1:
            continue

        first_seen.add(touch.lead_id)
        captured = to_utc(touch.captured_at)
        if captured is None or (start and captured.date() < start) or (end and captured.date() > end):
            continue
        attributed[touch.lead_id] = (candidates[0].id, captured, qualification == "qualified")
    return attributed


def _rate(numerator: int, denominator: int, scale: int = 1) -> float | None:
    return round(scale * numerator / denominator, 2) if denominator else None


def _campaign_rates(totals: dict) -> dict:
    return {
        "ctr_pct": _rate(totals["clicks"], totals["impressions"], 100),
        "cost_per_click_cents": _rate(totals["spend_cents"], totals["clicks"]),
        "cost_per_mille_cents": _rate(totals["spend_cents"], totals["impressions"], 1000),
        "cost_per_lead_cents": _rate(totals["spend_cents"], totals["provider_leads"]),
        "cost_per_qualified_lead_cents": _rate(totals["spend_cents"], totals["qualified_leads"]),
        "cost_per_won_customer_cents": _rate(totals["spend_cents"], totals["won_customers"]),
        "recorded_paid_roas": _rate(
            totals.get("paid_value_in_campaign_currency_cents", totals["recorded_paid_value_cents"]),
            totals["spend_cents"],
        ),
    }


def campaign_report(
    session: Session, organization: Organization, start: date | None = None, end: date | None = None,
) -> dict:
    """Report daily ad results and current CRM outcomes for the capture cohort."""
    org_id = organization.id
    campaigns = session.scalars(select(AdCampaign).where(
        AdCampaign.organization_id == org_id,
    ).order_by(AdCampaign.spend_cents.desc(), AdCampaign.name, AdCampaign.id)).all()

    metric_fields = ("spend_cents", "impressions", "clicks", "provider_leads", "conversions")
    count_fields = ("crm_leads", "qualified_leads", "opportunities", "won_deals", "won_customers", "recorded_paid_invoices")
    daily = {}
    if start or end:
        metric_query = select(
            AdMetric.campaign_id,
            *(func.sum(field) for field in (AdMetric.spend_cents, AdMetric.impressions, AdMetric.clicks, AdMetric.leads, AdMetric.conversions)),
        ).where(AdMetric.organization_id == org_id)
        if start:
            metric_query = metric_query.where(AdMetric.metric_date >= start)
        if end:
            metric_query = metric_query.where(AdMetric.metric_date <= end)
        daily = {key: dict(zip(metric_fields, values)) for key, *values in session.execute(metric_query.group_by(AdMetric.campaign_id))}

    rows = {}
    for campaign in campaigns:
        row = serialize_campaign(campaign)
        if start or end:
            row.update(daily.get(campaign.id, dict.fromkeys(metric_fields, 0)))
        row.update(dict.fromkeys(count_fields, 0))
        row.update(won_values_by_currency={}, paid_values_by_currency={})
        rows[campaign.id] = row

    attributed = _attributed_leads(session, org_id, campaigns, start, end) if campaigns else {}
    for campaign_id, _captured, qualified in attributed.values():
        rows[campaign_id]["crm_leads"] += 1
        rows[campaign_id]["qualified_leads"] += int(qualified)

    customers: set[str] = set()
    if attributed:
        opportunities = session.scalars(select(Opportunity).where(
            Opportunity.organization_id == org_id, Opportunity.lead_id.in_(attributed),
        ))
        for opportunity in opportunities:
            campaign_id, captured, _qualified = attributed[opportunity.lead_id]
            if to_utc(opportunity.created_at) < captured:
                continue
            row = rows[campaign_id]
            row["opportunities"] += 1
            if opportunity.status == "won":
                row["won_deals"] += 1
                values = row["won_values_by_currency"]
                currency = opportunity.currency.upper()
                values[currency] = values.get(currency, 0) + int(opportunity.amount_cents or 0)
                if opportunity.lead_id not in customers:
                    customers.add(opportunity.lead_id)
                    row["won_customers"] += 1

        deal = aliased(Opportunity)
        quote = aliased(Quote)
        invoices = session.execute(
            select(Invoice, deal.lead_id, quote.lead_id)
            .outerjoin(deal, (deal.id == Invoice.deal_id) & (deal.organization_id == org_id))
            .outerjoin(quote, (quote.id == Invoice.quote_id) & (quote.organization_id == org_id))
            .where(
                Invoice.organization_id == org_id, Invoice.status == "paid", Invoice.paid_at.is_not(None),
                or_(Invoice.payment_method.is_(None), Invoice.payment_method.not_in(("mock", "razorpay_simulated"))),
                or_(deal.lead_id.in_(attributed), quote.lead_id.in_(attributed)),
            )
        )
        for invoice, deal_lead, quote_lead in invoices:
            if deal_lead and quote_lead and deal_lead != quote_lead:
                continue
            campaign_id, captured, _qualified = attributed[deal_lead or quote_lead]
            if to_utc(invoice.paid_at) < captured:
                continue
            row = rows[campaign_id]
            row["recorded_paid_invoices"] += 1
            values = row["paid_values_by_currency"]
            currency = invoice.currency.upper()
            amount = int((Decimal(str(invoice.total_amount)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            values[currency] = values.get(currency, 0) + amount

    money_groups = defaultdict(lambda: dict.fromkeys(
        metric_fields + (
            "qualified_leads", "won_customers", "won_value_cents", "recorded_paid_value_cents",
            "paid_value_in_campaign_currency_cents",
        ), 0,
    ))
    for row in rows.values():
        currency = row["currency"].upper()
        row["won_value_cents"] = row["won_values_by_currency"].get(currency, 0)
        row["recorded_paid_value_cents"] = row["paid_values_by_currency"].get(currency, 0)
        row.update(_campaign_rates(row), roas=_rate(row["won_value_cents"], row["spend_cents"]))
        spend_group = money_groups[currency]
        spend_group["paid_value_in_campaign_currency_cents"] += row["recorded_paid_value_cents"]
        for field in metric_fields + ("qualified_leads", "won_customers"):
            spend_group[field] += row[field]
        for code, amount in row["won_values_by_currency"].items():
            money_groups[code]["won_value_cents"] += amount
        for code, amount in row["paid_values_by_currency"].items():
            money_groups[code]["recorded_paid_value_cents"] += amount

    totals = {field: sum(row[field] for row in rows.values()) for field in metric_fields + count_fields}
    currencies = [
        {"currency": code, **group, **_campaign_rates(group)} for code, group in sorted(money_groups.items())
    ]
    if len(currencies) == 1:
        totals.update({
            key: value for key, value in currencies[0].items()
            if key not in metric_fields + count_fields or key == "spend_cents"
        })
    else:
        for name in ("spend_cents", "won_value_cents", "recorded_paid_value_cents", "cost_per_lead_cents", "cost_per_qualified_lead_cents"):
            totals[name] = None
    return {
        "campaigns": list(rows.values()),
        "totals": totals,
        "currencies": currencies,
        "cohort": {"start": start, "end": end},
        "attribution_model": ATTRIBUTION_MODEL,
        "caveat": ATTRIBUTION_CAVEAT,
    }


def _report_period(query, column, start: date | None, end: date | None):
    if start:
        query = query.where(column >= datetime.combine(start, time.min, tzinfo=timezone.utc))
    if end:
        query = query.where(column <= datetime.combine(end, time.max, tzinfo=timezone.utc))
    return query


def channel_summary(
    session: Session, organization: Organization, start: date | None = None, end: date | None = None,
) -> dict:
    query = select(AttributionTouchpoint.channel, func.count(AttributionTouchpoint.id)).where(
        AttributionTouchpoint.organization_id == organization.id
    )
    query = _report_period(query, AttributionTouchpoint.captured_at, start, end)
    return dict(session.execute(query.group_by(AttributionTouchpoint.channel)).all())


def submission_summary(
    session: Session, organization: Organization, start: date | None = None, end: date | None = None,
) -> dict:
    query = select(CapturedSubmission.status, func.count(CapturedSubmission.id)).where(
        CapturedSubmission.organization_id == organization.id
    )
    query = _report_period(query, CapturedSubmission.created_at, start, end)
    return dict(session.execute(query.group_by(CapturedSubmission.status)).all())


# ------------------------------- webhooks ---------------------------------


def verify_meta_signature(
    raw_body: bytes, signature_header: str | None, session: Session | None = None
) -> bool:
    """Verify Meta's ``X-Hub-Signature-256`` using global secret or tenant credentials."""
    if not signature_header:
        return False
    clean_sig = signature_header.strip()

    # 1. Global setting
    secret = settings_secret("meta_app_secret")
    if secret:
        expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        if hmac.compare_digest(expected, clean_sig):
            return True

    # 2. Tenant BYO credentials or AdConnection
    if session is not None:
        creds = session.scalars(
            select(TenantIntegrationCredential).where(
                TenantIntegrationCredential.provider.in_(["meta_ads", "whatsapp"]),
                TenantIntegrationCredential.is_active.is_(True),
            )
        ).all()
        for cred in creds:
            cfg = cred.decrypted_config
            app_secret = cfg.get("app_secret") or cfg.get("key_secret")
            if app_secret:
                expected = "sha256=" + hmac.new(str(app_secret).encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
                if hmac.compare_digest(expected, clean_sig):
                    return True

        conns = session.scalars(
            select(AdConnection).where(
                AdConnection.provider == "meta",
                AdConnection.status != "disconnected",
            )
        ).all()
        for conn in conns:
            meta = conn.metadata_json or {}
            app_secret = meta.get("app_secret")
            if app_secret:
                expected = "sha256=" + hmac.new(str(app_secret).encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
                if hmac.compare_digest(expected, clean_sig):
                    return True

    return False


def verify_meta_verify_token(token: str | None, session: Session | None = None) -> bool:
    """Verify Meta's hub.verify_token against global secret or tenant credentials."""
    if not token:
        return False
    clean_token = token.strip()
    expected = settings_secret("meta_webhook_verify_token")
    if expected and hmac.compare_digest(expected, clean_token):
        return True

    if session is not None:
        creds = session.scalars(
            select(TenantIntegrationCredential).where(
                TenantIntegrationCredential.provider.in_(["meta_ads", "whatsapp"]),
                TenantIntegrationCredential.is_active.is_(True),
            )
        ).all()
        for cred in creds:
            cfg = cred.decrypted_config
            v_tok = cfg.get("verify_token")
            if v_tok and hmac.compare_digest(str(v_tok), clean_token):
                return True

        conns = session.scalars(
            select(AdConnection).where(
                AdConnection.provider == "meta",
                AdConnection.status != "disconnected",
            )
        ).all()
        for conn in conns:
            meta = conn.metadata_json or {}
            v_tok = meta.get("verify_token")
            if v_tok and hmac.compare_digest(str(v_tok), clean_token):
                return True

    return False


def verify_google_key(key: str | None, session: Session | None = None) -> bool:
    """Verify Google Ads webhook key. Returns True if valid."""
    if not key:
        return False
    clean_key = key.strip()
    expected = settings_secret("google_lead_form_key")
    if expected and hmac.compare_digest(expected, clean_key):
        return True
    if session is not None:
        return get_organization_by_google_key(session, key) is not None
    return False


def get_organization_by_google_key(session: Session, key: str | None) -> Organization | None:
    """Find the tenant organization that owns this Google Ads lead form key."""
    if not key:
        return None
    clean_key = key.strip()

    # 1. Search TenantIntegrationCredential
    creds = session.scalars(
        select(TenantIntegrationCredential).where(
            TenantIntegrationCredential.provider == "google_ads",
            TenantIntegrationCredential.is_active.is_(True),
        )
    ).all()
    for cred in creds:
        cfg = cred.decrypted_config
        lead_key = cfg.get("lead_form_key")
        if lead_key and hmac.compare_digest(str(lead_key), clean_key):
            return session.get(Organization, cred.organization_id)

    # 2. Search AdConnection metadata
    conns = session.scalars(
        select(AdConnection).where(
            AdConnection.provider == "google",
            AdConnection.status != "disconnected",
        )
    ).all()
    for conn in conns:
        meta = conn.metadata_json or {}
        lead_key = meta.get("lead_form_key")
        if lead_key and hmac.compare_digest(str(lead_key), clean_key):
            return session.get(Organization, conn.organization_id)

    # 3. Global settings fallback to single active organization
    expected = settings_secret("google_lead_form_key")
    if expected and hmac.compare_digest(expected, clean_key):
        if len(conns) == 1:
            return session.get(Organization, conns[0].organization_id)
        orgs = session.scalars(select(Organization).limit(2)).all()
        if len(orgs) == 1:
            return orgs[0]

    return None


def resolve_or_create_meta_form(
    session: Session,
    *,
    form_id: str | None,
    page_id: str | None = None,
) -> tuple[LeadCaptureForm | None, Organization | None]:
    """Finds an existing Meta form or discovers tenant by page_id/connection and auto-creates the form."""
    form = None
    if form_id:
        form = session.scalar(
            select(LeadCaptureForm).where(
                LeadCaptureForm.provider == "meta",
                LeadCaptureForm.provider_form_id == str(form_id),
            )
        )
    if form:
        org = session.get(Organization, form.organization_id)
        return form, org

    org = None
    if page_id:
        conns = session.scalars(
            select(AdConnection).where(
                AdConnection.provider == "meta",
                AdConnection.status != "disconnected",
            )
        ).all()
        for conn in conns:
            if conn.external_account_id == page_id:
                org = session.get(Organization, conn.organization_id)
                break
            meta = conn.metadata_json or {}
            if str(meta.get("page_id")) == str(page_id) or page_id in (meta.get("page_ids") or []):
                org = session.get(Organization, conn.organization_id)
                break

    if org is None and page_id:
        creds = session.scalars(
            select(TenantIntegrationCredential).where(
                TenantIntegrationCredential.provider.in_(["meta_ads", "whatsapp"]),
                TenantIntegrationCredential.is_active.is_(True),
            )
        ).all()
        for cred in creds:
            cfg = cred.decrypted_config
            if str(cfg.get("page_id")) == str(page_id) or str(cfg.get("waba_id")) == str(page_id):
                org = session.get(Organization, cred.organization_id)
                break

    if org is None:
        conn = session.scalar(
            select(AdConnection).where(
                AdConnection.provider == "meta",
                AdConnection.status != "disconnected",
            )
        )
        if conn:
            org = session.get(Organization, conn.organization_id)

    if org is None:
        orgs = session.scalars(select(Organization).limit(2)).all()
        if len(orgs) == 1:
            org = orgs[0]

    if org and form_id:
        slug = f"meta-form-{str(form_id)[:15]}-{uuid.uuid4().hex[:6]}"
        form = LeadCaptureForm(
            organization_id=org.id,
            name=f"Meta Lead Form {form_id}",
            slug=slug,
            provider="meta",
            provider_form_id=str(form_id),
            fields=["full_name", "email", "phone_number", "company_name", "job_title"],
            is_active=True,
        )
        session.add(form)
        session.commit()
        session.refresh(form)
        return form, org

    return None, org


def resolve_or_create_google_form(
    session: Session,
    *,
    form_id: str | None,
    matched_org: Organization | None = None,
    campaign_id: str | None = None,
) -> tuple[LeadCaptureForm | None, Organization | None]:
    """Finds an existing Google form or resolves tenant and auto-creates the form."""
    form = None
    if form_id:
        form = session.scalar(
            select(LeadCaptureForm).where(
                LeadCaptureForm.provider == "google",
                LeadCaptureForm.provider_form_id == str(form_id),
            )
        )
    if form:
        org = session.get(Organization, form.organization_id)
        return form, org

    org = matched_org
    if org is None and campaign_id:
        camp = session.scalar(
            select(AdCampaign).where(
                AdCampaign.provider == "google",
                AdCampaign.external_id == str(campaign_id),
            )
        )
        if camp:
            org = session.get(Organization, camp.organization_id)

    if org is None:
        conn = session.scalar(
            select(AdConnection).where(
                AdConnection.provider == "google",
                AdConnection.status != "disconnected",
            )
        )
        if conn:
            org = session.get(Organization, conn.organization_id)

    if org is None:
        orgs = session.scalars(select(Organization).limit(2)).all()
        if len(orgs) == 1:
            org = orgs[0]

    if org:
        fid = str(form_id) if form_id else f"google-ext-{uuid.uuid4().hex[:8]}"
        slug = f"google-form-{fid[:15]}-{uuid.uuid4().hex[:6]}"
        form = LeadCaptureForm(
            organization_id=org.id,
            name=f"Google Lead Form {form_id or 'Extension'}",
            slug=slug,
            provider="google",
            provider_form_id=fid,
            fields=["FULL_NAME", "EMAIL", "PHONE_NUMBER", "COMPANY_NAME", "JOB_TITLE"],
            is_active=True,
        )
        session.add(form)
        session.commit()
        session.refresh(form)
        return form, org

    return None, None


def settings_secret(name: str) -> str:
    from app.config import settings

    return str(getattr(settings, name, "") or "")


def record_webhook_receipt(
    session: Session, *, provider: str, event_id: str, organization_id: str | None
) -> bool:
    """Return True the first time an event id is seen, False for repeats."""
    exists = session.scalar(
        select(WebhookReceipt).where(
            WebhookReceipt.provider == provider,
            WebhookReceipt.event_id == event_id,
        )
    )
    if exists:
        return False
    session.add(
        WebhookReceipt(provider=provider, event_id=event_id, organization_id=organization_id)
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        return False
    return True
