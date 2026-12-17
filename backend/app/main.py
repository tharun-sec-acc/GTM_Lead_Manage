import logging
import re
import sys
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit

import redis
from email_validator import EmailNotValidError, validate_email
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.tracing import (
    configure_security_logging,
    get_request_id,
    get_trace_id,
    parse_or_generate_trace_context,
    set_trace_context,
)
from app.security_utils import sanitize_filename

configure_security_logging()

from app import apollo
from app.database import get_db
from app.imports import MAX_FILE_BYTES, validate_mapping, workbook_active_sheet_name, workbook_sheets
from app.models import (
    ApolloSearchResult, Batch, Campaign, Contact, EmailAttachment, EmailEvent, EmailMessage, EmailReply,
    Enrollment, ImportRow, Lead, Product, ProductLead, SalesTask, now,
)
from app.followup_api import router as followup_router
from app.public_tracking import router as public_router
from app.google_workspace import router as google_router
from app.microsoft_graph import router as microsoft_router
from app.company_intelligence.api import router as intelligence_router
from app.products import router as products_router
from app.email_templates import router as templates_router
from app.attachments import router as attachments_router
from app.product_research import router as product_research_router
from app.market_suggestions.routes import router as market_suggestions_router
from app.meetings import router as meetings_router
from app.meetings.service import meeting_service
from app.booking.routes import router as booking_router
from app.booking.models import Booking
from app.zoho.routes import router as zoho_router
from app.linkedin.routes import router as linkedin_router
from app.meta.routes import router as meta_router
from app.twilio.routes import router as twilio_router
from app.market_intelligence.routes import router as market_intelligence_router
from app.auth.routes import router as auth_router
from app.auth.organizations import router as org_router, public_router as public_invitations_router
from app.auth.integrations import router as integrations_router
from app.auth.google_login import router as google_login_router
from app.billing.routes import router as billing_router
from app.crm.routes import router as crm_router
from app.advertising.routes import (
    public_router as advertising_public_router,
    router as advertising_router,
    webhook_router as advertising_webhook_router,
)
from app.conversations.routes import (
    public_router as conversations_public_router,
    router as conversations_router,
    webhook_router as conversations_webhook_router,
)
import time
import uuid

from app.admin.routes import router as admin_router, search_router
from app.email_accounts_api import router as email_accounts_router
from app.automation.routes import router as automation_router
from app.commerce.routes import router as commerce_router
from app.customers.routes import router as customers_router
from app.projects.routes import router as projects_router
from app.telephony.routes import router as telephony_router
from app.customer.routes import router as customer_router
from app.analytics.routes import router as analytics_router
from app.analytics.enhanced_routes import router as enhanced_analytics_router
from app.custom_fields.routes import router as custom_fields_router
from app.notifications.routes import router as notifications_router
from app.events.routes import router as events_router
from app.deliverability.routes import router as deliverability_router
from app.agents.routes import router as agents_router
from app.compliance.routes import router as compliance_router, privacy_router
from app.connectors.routes import connectors_router, public_webhook_router
from app.signals.routes import router as signals_router
from app.deal_rooms.routes import router as deal_rooms_router, public_router as public_deal_rooms_router
from app.renewals.routes import router as renewals_router
from app.prospecting.routes import router as prospecting_router
from app.studio.routes import router as studio_router
from app.ocr.routes import router as ocr_router
from app.tenant_integrations.routes import router as tenant_integrations_router
from app.landing.routes import router as landing_router, public_router as landing_public_router
from app.developer.routes import router as developer_router
from app.portals.routes import router as portals_router
from app.portals.public import public_router as portals_public_router
from app.industries.routes import router as industries_router
from app.auth.dependencies import get_tenant_context, TenantContext
from app.config import settings
from app.telemetry import init_telemetry

logger = logging.getLogger("gtmprospecting.main")
APP_START_TIME = datetime.now(timezone.utc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    warnings = settings.validate_environment()
    unsafe = set(warnings) & {"jwt_secret_key", "cookie_secure", "database_url", "cors_allowed_origins"}
    if unsafe:
        raise RuntimeError("Unsafe production settings: " + ", ".join(sorted(unsafe)))
    if warnings:
        logger.warning("Startup environment checks detected warnings: %s", warnings)
    yield


app = FastAPI(
    title="InsightPilots Sales Intelligence Platform",
    lifespan=lifespan,
)
init_telemetry(app=app, service_name="insightpilots-api")
app.include_router(auth_router)
app.include_router(auth_router, prefix="/api")
app.include_router(google_login_router)
app.include_router(google_login_router, prefix="/api")
app.include_router(org_router)
app.include_router(org_router, prefix="/api")
app.include_router(public_invitations_router)
app.include_router(integrations_router)
app.include_router(billing_router)
app.include_router(billing_router, prefix="/api")
app.include_router(crm_router)
app.include_router(crm_router, prefix="/api")
app.include_router(advertising_router)
app.include_router(advertising_router, prefix="/api")
app.include_router(advertising_public_router)
app.include_router(advertising_public_router, prefix="/api")
app.include_router(advertising_webhook_router)
app.include_router(advertising_webhook_router, prefix="/api")
app.include_router(conversations_router)
app.include_router(conversations_router, prefix="/api")
app.include_router(conversations_public_router)
app.include_router(conversations_webhook_router)
app.include_router(automation_router)
app.include_router(automation_router, prefix="/api")
app.include_router(commerce_router)
app.include_router(commerce_router, prefix="/api")
app.include_router(customers_router)
app.include_router(customers_router, prefix="/api")
app.include_router(projects_router)
app.include_router(projects_router, prefix="/api")
app.include_router(telephony_router)
app.include_router(telephony_router, prefix="/api")
app.include_router(customer_router)
app.include_router(customer_router, prefix="/api")
app.include_router(analytics_router)
app.include_router(analytics_router, prefix="/api")
app.include_router(enhanced_analytics_router)
app.include_router(enhanced_analytics_router, prefix="/api")
app.include_router(custom_fields_router)
app.include_router(custom_fields_router, prefix="/api")
app.include_router(events_router)
app.include_router(events_router, prefix="/api")
app.include_router(deliverability_router)
app.include_router(deliverability_router, prefix="/api")
app.include_router(agents_router)
app.include_router(agents_router, prefix="/api")
app.include_router(compliance_router)
app.include_router(compliance_router, prefix="/api")
app.include_router(privacy_router)
app.include_router(privacy_router, prefix="/api")
app.include_router(connectors_router)
app.include_router(connectors_router, prefix="/api")
app.include_router(public_webhook_router)
app.include_router(public_webhook_router, prefix="/api")
app.include_router(signals_router)
app.include_router(signals_router, prefix="/api")
app.include_router(deal_rooms_router)
app.include_router(deal_rooms_router, prefix="/api")
app.include_router(public_deal_rooms_router)
app.include_router(public_deal_rooms_router, prefix="/api")
app.include_router(renewals_router)
app.include_router(renewals_router, prefix="/api")
app.include_router(email_accounts_router)
app.include_router(followup_router)
app.include_router(public_router)
app.include_router(google_router)
app.include_router(microsoft_router)
app.include_router(intelligence_router)
app.include_router(products_router)
app.include_router(products_router, prefix="/api")
app.include_router(templates_router)
app.include_router(attachments_router)
app.include_router(product_research_router)
app.include_router(market_suggestions_router)
app.include_router(meetings_router)
app.include_router(booking_router)
app.include_router(booking_router, prefix="/api")
app.include_router(zoho_router)
app.include_router(zoho_router, prefix="/api")
app.include_router(linkedin_router)
app.include_router(linkedin_router, prefix="/api")
app.include_router(meta_router)
app.include_router(meta_router, prefix="/api")
app.include_router(twilio_router)
app.include_router(twilio_router, prefix="/api")
app.include_router(market_intelligence_router)
app.include_router(admin_router)
app.include_router(admin_router, prefix="/api")
app.include_router(search_router)
app.include_router(search_router, prefix="/api")
app.include_router(prospecting_router)
app.include_router(prospecting_router, prefix="/api")
app.include_router(studio_router)
app.include_router(studio_router, prefix="/api")
app.include_router(ocr_router)
app.include_router(ocr_router, prefix="/api")
app.include_router(tenant_integrations_router)
app.include_router(tenant_integrations_router, prefix="/api")
app.include_router(landing_router)
app.include_router(landing_router, prefix="/api")
app.include_router(landing_public_router)
app.include_router(landing_public_router, prefix="/api")
app.include_router(developer_router)
app.include_router(developer_router, prefix="/api")
app.include_router(portals_router)
app.include_router(portals_router, prefix="/api")
app.include_router(portals_public_router)
app.include_router(portals_public_router, prefix="/api")
app.include_router(industries_router)
app.include_router(industries_router, prefix="/api")
app.include_router(notifications_router)
app.include_router(notifications_router, prefix="/api")

cors_origins = settings.cors_origins
allowed_origins = frozenset(cors_origins)
local_origin_pattern = (
    r"^https?://(localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(:\d+)?$"
    if settings.environment.lower() != "production" else None
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=local_origin_pattern,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "X-Trace-Id", "X-Request-Id", "traceparent",
        "X-Has-More", "X-Workspace-Companies", "X-Workspace-Domains",
    ],
)

# Add CSRF protection middleware for cookie-authenticated requests
from app.auth.csrf import CSRFMiddleware
app.add_middleware(CSRFMiddleware)


@app.middleware("http")
async def correlation_id_and_logging_middleware(request: Request, call_next):
    trace_info = parse_or_generate_trace_context(request.headers)
    trace_id = trace_info["trace_id"]
    request_id = trace_info["request_id"]
    traceparent = trace_info["traceparent"]

    request.state.trace_id = trace_id
    request.state.request_id = request_id
    set_trace_context(trace_id=trace_id, request_id=request_id)

    t_start = time.time()
    try:
        response = await call_next(request)
    except Exception as exc:
        duration_ms = round((time.time() - t_start) * 1000, 2)
        logger.exception(
            'trace_id=%s request_id=%s method=%s path="%s" status=500 latency_ms=%.2f error="%s"',
            trace_id,
            request_id,
            request.method,
            getattr(request.scope.get("route"), "path", "unmatched"),
            duration_ms,
            exc,
        )
        raise

    duration_ms = round((time.time() - t_start) * 1000, 2)
    response.headers["X-Trace-Id"] = trace_id
    response.headers["X-Request-Id"] = request_id
    response.headers["traceparent"] = traceparent

    logger.info(
        'trace_id=%s request_id=%s method=%s path="%s" status=%d latency_ms=%.2f',
        trace_id,
        request_id,
        request.method,
        getattr(request.scope.get("route"), "path", "unmatched"),
        response.status_code,
        duration_ms,
    )
    return response


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "accelerometer=(), camera=(), geolocation=(), gyroscope=(), magnetometer=(), microphone=(), payment=(), usb=()"
    )
    if _is_auth_path(request.url.path):
        response.headers["Cache-Control"] = "private, no-store"
    return response


def _is_auth_path(path: str) -> bool:
    return path.startswith(("/auth/", "/api/auth/"))


@app.middleware("http")
async def allow_public_form_embeds(request: Request, call_next):
    """A website can submit an embedded lead form without sending app cookies."""
    if not request.headers.get("origin") or not re.fullmatch(
        r"/(?:api/)?public/forms/(?:id/)?[a-z0-9-]+/submit", request.url.path
    ):
        return await call_next(request)

    cors_headers = {"Access-Control-Allow-Origin": "*"}
    if request.method == "OPTIONS" and request.headers.get("access-control-request-method") == "POST":
        return Response(
            status_code=204,
            headers={
                **cors_headers,
                "Access-Control-Allow-Methods": "POST",
                "Access-Control-Allow-Headers": "Content-Type",
            },
        )

    response = await call_next(request)
    if request.method == "POST":
        if "access-control-allow-credentials" in response.headers:
            del response.headers["access-control-allow-credentials"]
        response.headers.update(cors_headers)
    return response


@app.middleware("http")
async def reject_cross_origin_mutations(request: Request, call_next):
    origin = request.headers.get("origin")
    is_allowed = (
        not origin or
        origin in allowed_origins or
        bool(local_origin_pattern and re.match(local_origin_pattern, origin))
    )
    if (request.method not in ("GET", "HEAD", "OPTIONS") and
        not request.url.path.startswith("/public/") and
        not request.url.path.startswith("/api/public/") and
        not is_allowed):
        headers = {"Cache-Control": "private, no-store"} if _is_auth_path(request.url.path) else None
        return JSONResponse(
            status_code=403,
            content={"detail": "Origin not allowed.", "trace_id": get_trace_id()},
            headers=headers,
        )
    return await call_next(request)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    trace_id = getattr(request.state, "trace_id", None) or get_trace_id()
    request_id = getattr(request.state, "request_id", None) or get_request_id()
    headers = dict(exc.headers or {})
    headers["X-Trace-Id"] = trace_id
    headers["X-Request-Id"] = request_id
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "trace_id": trace_id, "request_id": request_id},
        headers=headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    trace_id = getattr(request.state, "trace_id", None) or get_trace_id()
    request_id = getattr(request.state, "request_id", None) or get_request_id()
    # Pydantic puts the original exception object in `ctx` for custom
    # validators (e.g. ValueError from a slug check); jsonable_encoder keeps the
    # payload serialisable so a bad request can never become a 500.
    errors = exc.errors()
    if _is_auth_path(request.url.path):
        errors = [{key: value for key, value in error.items() if key not in {"input", "ctx"}} for error in errors]
    return JSONResponse(
        status_code=422,
        content={
            "detail": jsonable_encoder(errors),
            "trace_id": trace_id,
            "request_id": request_id,
        },
        headers={"X-Trace-Id": trace_id, "X-Request-Id": request_id},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    trace_id = getattr(request.state, "trace_id", None) or get_trace_id()
    request_id = getattr(request.state, "request_id", None) or get_request_id()
    logger.exception("UNHANDLED_EXCEPTION trace_id=%s request_id=%s: %s", trace_id, request_id, exc)
    return JSONResponse(
        status_code=500,
        content={
            "detail": (
                "An internal error occurred. If the issue continues, share the request "
                "reference shown in the response with support."
            ),
            "trace_id": trace_id,
            "request_id": request_id,
        },
        headers={"X-Trace-Id": trace_id, "X-Request-Id": request_id},
    )


class MappingRequest(BaseModel):
    mapping: dict[str, object] = Field(default_factory=dict)


class DomainRequest(BaseModel):
    domain: str


class EnrichRequest(BaseModel):
    apollo_id: str = Field(min_length=1, max_length=100)
    organization_confirmed: bool = False


class ContactCreate(BaseModel):
    name: str = Field(min_length=1, max_length=500)
    title: str | None = Field(default=None, max_length=500)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=100)
    department: str | None = Field(default=None, max_length=255)
    seniority: str | None = Field(default=None, max_length=100)
    linkedin_url: str | None = Field(default=None, max_length=2048)
    location: str | None = Field(default=None, max_length=500)
    is_key_decision_maker: bool = False


class ContactUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=500)
    title: str | None = Field(default=None, max_length=500)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=100)
    department: str | None = Field(default=None, max_length=255)
    seniority: str | None = Field(default=None, max_length=100)
    linkedin_url: str | None = Field(default=None, max_length=2048)
    location: str | None = Field(default=None, max_length=500)
    is_key_decision_maker: bool | None = None


def normalized_domain(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    parsed = urlsplit(raw if "://" in raw else f"//{raw}")
    host = (parsed.hostname or "").lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host or None


def domain_matches(candidate: str | None, expected: str | None) -> bool:
    if not candidate or not expected:
        return False
    candidate, expected = candidate.lower().rstrip("."), expected.lower().rstrip(".")
    return candidate == expected or candidate.endswith(f".{expected}")


def contact_response(contact: Contact):
    return {
        "id": contact.id, "apollo_id": contact.apollo_id, "name": contact.name,
        "title": contact.title, "email": contact.email, "phone": getattr(contact, "phone", None),
        "department": contact.department,
        "seniority": contact.seniority, "linkedin_url": contact.linkedin_url,
        "location": contact.location, "is_key_decision_maker": contact.is_key_decision_maker,
        "verification_status": contact.verification_status, "source": contact.source,
        "retrieved_at": contact.retrieved_at, "updated_at": contact.updated_at,
    }


def validate_contact_email(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    try:
        return validate_email(value.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError as exc:
        raise HTTPException(400, "Invalid business email address.") from exc


def tenant_scope_clause(model, ctx: TenantContext):
    """SQL filter that restricts a tenant-owned model to the caller's organization.

    Rows created before multi-tenancy existed carry a NULL organization_id and
    belong to the legacy single-tenant pilot, so they are only visible to the
    anonymous fallback context rather than to every authenticated tenant.
    """
    if ctx.is_anonymous_fallback:
        return or_(model.organization_id == ctx.org_id, model.organization_id.is_(None))
    return model.organization_id == ctx.org_id


def tenant_owns(record_org_id: str | None, ctx: TenantContext) -> bool:
    return record_org_id == ctx.org_id or (
        record_org_id is None and ctx.is_anonymous_fallback
    )


def require_lead(session: Session, lead_id: str, ctx: TenantContext):
    lead = session.get(Lead, lead_id)
    if not lead or not tenant_owns(lead.organization_id, ctx):
        raise HTTPException(404, "Lead not found.")
    return lead


def require_batch(session: Session, batch_id: str, ctx: TenantContext):
    batch = session.get(Batch, batch_id)
    if not batch or not tenant_owns(batch.organization_id, ctx):
        raise HTTPException(404, "Batch not found.")
    return batch


def batch_response(session: Session, batch: Batch):
    rows = session.scalars(
        select(ImportRow).where(ImportRow.batch_id == batch.id).order_by(
            ImportRow.sheet_name, ImportRow.row_number
        )
    ).all()
    return {
        "id": batch.id, "filename": batch.filename, "status": batch.status,
        "error": batch.error, "headers": batch.headers, "mapping": batch.mapping,
        "counts": dict(Counter(row.status for row in rows)),
        "rows": [{"sheet_name": r.sheet_name, "row_number": r.row_number, "status": r.status, "message": r.message,
                  "lead_id": r.lead_id, "original": r.original} for r in rows],
        "sheets": batch.sheet_headers or {},
    }


def lead_response(lead: Lead):
    return {
        "id": lead.id, "company_name": lead.company_name, "domain": lead.domain,
        "industry": lead.industry, "designation": lead.designation, "location": lead.location,
        "email": lead.email, "revenue": lead.revenue, "phone": lead.phone,
        "remarks": lead.remarks, "key_person_info": lead.key_person_info, "extra": lead.extra,
    }


@app.get("/health")
@app.get("/api/health")
def health():
    """Liveness probe: verifies that the FastAPI process is responsive."""
    return {
        "status": "ok",
        "healthy": True,
        "service": "gtmprospecting-api",
        "environment": settings.environment,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/ready")
@app.get("/api/ready")
def readiness():
    """Readiness probe: verifies that the service is ready to accept traffic.
    
    Checks critical dependencies:
    - Database connectivity
    - Redis connectivity (if configured)
    - Circuit breaker states
    """
    from app.database import engine
    from app.config import settings
    
    checks = {
        "database": {"status": "unknown", "error": None},
        "redis": {"status": "unknown", "error": None},
        "circuit_breakers": {"status": "ok", "open": []},
    }
    
    # Database check
    try:
        with engine.connect() as conn:
            conn.execute(__import__('sqlalchemy').text("SELECT 1"))
        checks["database"]["status"] = "ok"
    except Exception as e:
        checks["database"]["status"] = "error"
        checks["database"]["error"] = str(e)[:100]
    
    # Redis check (if configured)
    if settings.redis_url:
        try:
            import redis
            r = redis.from_url(settings.redis_url, socket_timeout=2)
            r.ping()
            checks["redis"]["status"] = "ok"
        except Exception as e:
            checks["redis"]["status"] = "error"
            checks["redis"]["error"] = str(e)[:100]
    else:
        checks["redis"]["status"] = "disabled"
    
    # Circuit breaker states
    try:
        from app.resilience import get_circuit_breaker
        # Check a few key circuit breakers
        for name in ["twilio", "vonage", "telnyx"]:
            cb = get_circuit_breaker(name)
            state = cb.get_state()
            if state["state"] == "open":
                checks["circuit_breakers"]["open"].append(name)
    except Exception as e:
        checks["circuit_breakers"]["status"] = "error"
        checks["circuit_breakers"]["error"] = str(e)[:100]
    
    # Determine overall readiness
    all_ok = all(
        check["status"] in ("ok", "disabled") 
        for check in checks.values() 
        if isinstance(check, dict) and "status" in check
    )
    
    return {
        "status": "ready" if all_ok else "not_ready",
        "ready": all_ok,
        "service": "gtmprospecting-api",
        "environment": settings.environment,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
    }


@app.get("/ready")
@app.get("/api/ready")
def ready(session: Session = Depends(get_db)):
    """Readiness probe: validates database and Redis broker connections."""
    db_ok = False
    redis_ok = False
    details = {}

    # Check Database connection
    try:
        session.execute(select(1)).scalar()
        db_ok = True
        details["database"] = "connected"
    except Exception as exc:
        logger.error("Readiness check database failed: %s", exc)
        details["database"] = "error: unavailable"

    # Check Redis broker connection
    try:
        r = redis.Redis.from_url(settings.redis_url, socket_timeout=2.0)
        r.ping()
        redis_ok = True
        details["redis"] = "connected"
    except Exception as exc:
        logger.error("Readiness check redis failed: %s", exc)
        details["redis"] = "error: unavailable"

    overall_ready = db_ok and redis_ok
    status_code = 200 if overall_ready else 503
    return JSONResponse(
        status_code=status_code,
        content={
            "status": "ready" if overall_ready else "not_ready",
            "service": "gtmprospecting-api",
            "checks": details,
            "version": settings.app_version,
            "commit_sha": settings.git_commit_sha,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


@app.get("/version")
@app.get("/api/version")
def version():
    """Deployment version and git commit visibility."""
    uptime = (datetime.now(timezone.utc) - APP_START_TIME).total_seconds()
    return {
        "service": "gtmprospecting-api",
        "version": settings.app_version,
        "commit_sha": settings.git_commit_sha,
        "build_date": settings.build_date,
        "environment": settings.environment,
        "uptime_seconds": round(uptime, 2),
        "python_version": sys.version.split()[0],
        "features": {
            "crm_pipelines": True,
            "commerce_cpq": True,
            "customer_portal": True,
            "projects": True,
            "telephony": True,
            "marketing_automation": True,
            "revenue_bi": True,
            "email_integrations": True,
            "meetings_booking": True,
        },
    }


@app.post("/batches", status_code=201)
async def upload_batch(file: UploadFile = File(...), product_id: str | None = Form(default=None),
                      ctx: TenantContext = Depends(get_tenant_context),
                      session: Session = Depends(get_db)):
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(400, "Upload an .xlsx file.")
    if product_id:
        product = session.get(Product, product_id)
        if product is None or not tenant_owns(product.organization_id, ctx):
            raise HTTPException(404, "Product not found.")
        if product.status != "active":
            raise HTTPException(422, "Product is archived and cannot receive imports.")
    content = await file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(
            413,
            f"Uploaded workbook exceeds the maximum allowed size of {MAX_FILE_BYTES // (1024 * 1024)} MB.",
        )
    clean_name = sanitize_filename(file.filename)
    try:
        sheets = workbook_sheets(content)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    active_name = workbook_active_sheet_name(content)
    active = sheets.get(active_name) if active_name else None
    active = active or next((sheet for sheet in sheets.values() if sheet["headers"]), None)
    headers = active["headers"] if active else []
    batch = Batch(
        filename=clean_name[:255],
        content=content,
        headers=headers,
        sheet_headers={name: sheet["headers"] for name, sheet in sheets.items()},
        status="draft",
        product_id=product_id,
        organization_id=ctx.org_id,
    )
    session.add(batch)
    session.commit()
    return {"id": batch.id, "headers": headers,
            "preview": [{"name": name, "headers": sheet["headers"], "row_count": len(sheet["rows"]),
                         "column_count": len(sheet["headers"]),
                         "preview": [row for _, row in sheet["rows"][:5]]}
                        for name, sheet in sheets.items()],
            "sheets": [{"name": name, "headers": sheet["headers"], "row_count": len(sheet["rows"]),
                        "column_count": len(sheet["headers"]),
                        "preview": [row for _, row in sheet["rows"][:5]]}
                       for name, sheet in sheets.items()],
            "row_count": sum(len(sheet["rows"]) for sheet in sheets.values())}


@app.post("/batches/{batch_id}/start")
def start_batch(batch_id: str, request: MappingRequest,
                ctx: TenantContext = Depends(get_tenant_context),
                session: Session = Depends(get_db)):
    batch = require_batch(session, batch_id, ctx)
    if batch.status != "draft":
        raise HTTPException(409, "Batch has already been started.")
    try:
        if request.mapping and all(key in ("company_name", "domain", "email", "revenue", "phone", "remarks",
                                           "key_person_info", "designation", "industry", "location")
                                   for key in request.mapping):
            validate_mapping(request.mapping, batch.headers)
        else:
            sheets = workbook_sheets(batch.content)
            if not request.mapping or any(name not in sheets for name in request.mapping):
                raise ValueError("Select at least one valid worksheet.")
            for name, mapping in request.mapping.items():
                if not isinstance(mapping, dict):
                    raise ValueError("Each selected worksheet requires its own column mapping.")
                validate_mapping(mapping, sheets[name]["headers"])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    batch.mapping = request.mapping
    batch.status = "pending"
    session.commit()
    return batch_response(session, batch)


@app.post("/batches/{batch_id}/retry")
def retry_batch(batch_id: str,
                ctx: TenantContext = Depends(get_tenant_context),
                session: Session = Depends(get_db)):
    batch = require_batch(session, batch_id, ctx)
    if batch.status != "failed":
        raise HTTPException(409, "Only failed batches can be retried.")
    batch.status = "pending"
    batch.error = None
    session.commit()
    return batch_response(session, batch)


@app.get("/batches")
def batches(
    product_id: str | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    query = select(Batch).where(tenant_scope_clause(Batch, ctx))
    if product_id:
        query = query.where(Batch.product_id == product_id)
    results = session.scalars(query.order_by(Batch.created_at.desc()).limit(100)).all()
    return [{"id": b.id, "filename": b.filename, "status": b.status, "error": b.error,
             "product_id": b.product_id} for b in results]


@app.get("/batches/{batch_id}")
def get_batch(batch_id: str,
              ctx: TenantContext = Depends(get_tenant_context),
              session: Session = Depends(get_db)):
    batch = require_batch(session, batch_id, ctx)
    return batch_response(session, batch)


@app.get("/batches/{batch_id}/preview")
def preview_batch(batch_id: str,
                  ctx: TenantContext = Depends(get_tenant_context),
                  session: Session = Depends(get_db)):
    batch = require_batch(session, batch_id, ctx)
    if batch.status != "draft":
        raise HTTPException(409, "Only draft batches can be mapped.")
    try:
        sheets = workbook_sheets(batch.content)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"id": batch.id, "headers": batch.headers,
            "sheets": [{"name": name, "headers": sheet["headers"], "row_count": len(sheet["rows"]),
                        "column_count": len(sheet["headers"]),
                        "preview": [row for _, row in sheet["rows"][:5]]}
                       for name, sheet in sheets.items()],
            "row_count": sum(len(sheet["rows"]) for sheet in sheets.values())}


@app.get("/leads")
def leads(
    response: Response,
    search: str = Query(default="", max_length=200),
    domain_status: Literal["all", "with-domain", "missing-domain", "missing-email"] = "all",
    exclude_product_id: str | None = None,
    limit: int = Query(default=1000, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    include_totals: bool = False,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    scope = tenant_scope_clause(Lead, ctx)
    has_domain = (Lead.domain.is_not(None)) & (Lead.domain != "")
    query = select(Lead).where(scope)
    if exclude_product_id:
        product = session.get(Product, exclude_product_id)
        if not product or not tenant_owns(product.organization_id, ctx):
            raise HTTPException(404, "Product not found.")
        query = query.where(~select(ProductLead.id).where(
            ProductLead.product_id == product.id, ProductLead.lead_id == Lead.id,
        ).exists())
    for term in search.lower().split():
        query = query.where(or_(
            func.lower(Lead.company_name).contains(term, autoescape=True),
            func.lower(Lead.domain).contains(term, autoescape=True),
            func.lower(Lead.industry).contains(term, autoescape=True),
            func.lower(Lead.location).contains(term, autoescape=True),
        ))
    if domain_status == "with-domain":
        query = query.where(has_domain)
    elif domain_status == "missing-domain":
        query = query.where(or_(Lead.domain.is_(None), Lead.domain == ""))
    elif domain_status == "missing-email":
        query = query.where(or_(Lead.email.is_(None), Lead.email == ""))

    if include_totals:
        total, domains = session.execute(select(
            func.count(Lead.id), func.count(Lead.id).filter(has_domain),
        ).where(scope)).one()
        response.headers["X-Workspace-Companies"] = str(total)
        response.headers["X-Workspace-Domains"] = str(domains)
    results = session.scalars(query.order_by(Lead.created_at.desc(), Lead.id).offset(offset).limit(limit + 1)).all()
    response.headers["X-Has-More"] = str(len(results) > limit).lower()
    return [lead_response(lead) for lead in results[:limit]]


def utc_timestamp(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


@app.get("/leads/{lead_id}/profile")
def lead_profile(lead_id: str, limit: int = Query(default=200, ge=1, le=500),
                 ctx: TenantContext = Depends(get_tenant_context),
                 session: Session = Depends(get_db)):
    lead = require_lead(session, lead_id, ctx)
    contacts = session.scalars(select(Contact).where(
        Contact.lead_id == lead_id
    ).order_by(Contact.is_active.desc(), Contact.name).limit(limit)).all()
    contact_count = session.scalar(select(func.count(Contact.id)).where(
        Contact.lead_id == lead_id, Contact.is_active.is_(True)
    )) or 0
    search_results = session.scalars(select(ApolloSearchResult).where(
        ApolloSearchResult.lead_id == lead_id
    ).order_by(ApolloSearchResult.retrieved_at.desc()).limit(100)).all()
    imports = session.execute(select(ImportRow, Batch.created_at).join(
        Batch, ImportRow.batch_id == Batch.id
    ).where(
        ImportRow.lead_id == lead_id, ImportRow.status == "imported"
    ).order_by(Batch.created_at.desc()).limit(100)).all()
    enrollments = session.scalars(select(Enrollment).where(
        Enrollment.lead_id == lead_id
    ).order_by(Enrollment.created_at.desc()).limit(limit)).all()
    enrollment_by_id = {item.id: item for item in enrollments}
    campaigns = session.scalars(select(Campaign).where(
        Campaign.id.in_({item.campaign_id for item in enrollments})
    )).all() if enrollments else []
    campaign_by_id = {item.id: item for item in campaigns}
    messages = session.scalars(select(EmailMessage).where(
        EmailMessage.enrollment_id.in_(enrollment_by_id)
    ).order_by(EmailMessage.created_at.desc()).limit(limit)).all() if enrollments else []
    message_ids = [item.id for item in messages]
    events = session.scalars(select(EmailEvent).where(
        EmailEvent.email_id.in_(message_ids)
    ).order_by(EmailEvent.event_time.desc()).limit(limit * 5)).all() if message_ids else []
    events_by_email: dict[str, list[EmailEvent]] = {}
    for event in events:
        events_by_email.setdefault(event.email_id, []).append(event)
    attachments = session.scalars(select(EmailAttachment).where(
        EmailAttachment.message_id.in_(message_ids),
        EmailAttachment.upload_status == "complete",
    )).all() if message_ids else []
    attachments_by_message: dict[str, list[dict]] = {}
    for att in attachments:
        attachments_by_message.setdefault(att.message_id, []).append({
            "id": att.id,
            "filename": att.filename_safe,
            "size_bytes": att.size_bytes,
            "content_type": att.content_type,
        })
    replies = session.scalars(select(EmailReply).where(
        EmailReply.enrollment_id.in_(enrollment_by_id)
    ).order_by(EmailReply.received_at.desc()).limit(limit)).all() if enrollments else []
    reply_ids = [item.id for item in replies]
    tasks = session.scalars(select(SalesTask).where(
        SalesTask.reply_id.in_(reply_ids)
    ).order_by(SalesTask.created_at.desc()).limit(limit)).all() if reply_ids else []
    timeline = []

    def add_activity(kind: str, happened_at: datetime | None, entity_id: str, summary: str, details=None):
        if happened_at is not None:
            timeline.append({"type": kind, "occurred_at": happened_at, "entity_id": entity_id,
                             "summary": summary, "details": details or {}})

    for item, imported_at in imports:
        add_activity("lead_imported", imported_at, item.id,
                     f"Imported from {item.sheet_name or 'legacy worksheet'}",
                     {"sheet_name": item.sheet_name or None, "row_number": item.row_number})
    for contact in contacts:
        add_activity("contact_added" if contact.is_active else "contact_removed",
                     contact.retrieved_at, contact.id, contact.name or "Contact",
                     {"source": contact.source, "title": contact.title,
                      "verification_status": contact.verification_status})
    for person in search_results:
        add_activity("apollo_search_result", person.retrieved_at, person.id,
                     f"Apollo result: {person.name or person.apollo_id}",
                     {"organization": person.organization_name,
                      "organization_domain": person.organization_domain})
    email_history = []
    for message in messages:
        enrollment = enrollment_by_id[message.enrollment_id]
        campaign = campaign_by_id.get(enrollment.campaign_id)
        contact = session.get(Contact, enrollment.contact_id) if enrollment.contact_id else None
        events_for_message = events_by_email.get(message.id, [])
        email_history.append({
            "id": message.id, "campaign_id": enrollment.campaign_id,
            "campaign_name": campaign.name if campaign else None, "recipient": enrollment.recipient,
            "contact_id": enrollment.contact_id,
            "contact_name": contact.name if contact else None,
            "step_number": message.step_number, "subject": message.subject, "body": message.body,
            "status": message.status, "created_at": message.created_at, "approved_at": message.approved_at,
            "due_at": message.due_at, "sent_at": message.sent_at,
            "delivery_confirmed": False,
            "attachments": attachments_by_message.get(message.id, []),
            "events": [{"type": event.event_type, "occurred_at": event.event_time,
                        "detail": event.detail} for event in events_for_message],
        })
        add_activity("email_drafted", message.created_at, message.id, message.subject or "Email draft",
                     {"recipient": enrollment.recipient, "step_number": message.step_number})
        add_activity("email_approved", message.approved_at, message.id, message.subject or "Email approved",
                     {"recipient": enrollment.recipient})
        add_activity("followup_scheduled" if message.step_number else "email_scheduled",
                     message.due_at if message.step_number else None, message.id,
                     message.subject or "Follow-up scheduled", {"recipient": enrollment.recipient})
        add_activity("smtp_accepted", message.sent_at, message.id, message.subject or "SMTP accepted",
                     {"recipient": enrollment.recipient,
                      "delivery_confirmed": False})
        for event in events_for_message:
            if event.event_type not in ("smtp_accepted",):
                add_activity(f"email_{event.event_type}", event.event_time, message.id,
                             f"Email {event.event_type}", {"detail": event.detail})
    for reply in replies:
        add_activity("customer_reply", reply.received_at, reply.id, reply.subject or "Customer replied",
                     {"sender": reply.sender, "classification": reply.classification})
    for task in tasks:
        add_activity("sales_task_created", task.created_at, task.id, task.title, {"status": task.status})
        add_activity("sales_task_completed", task.completed_at, task.id, task.title, {"status": task.status})
    lead_meetings = meeting_service.list_meetings(session, lead_id=lead.id)
    for m in lead_meetings:
        add_activity(
            f"{m['provider']}_meeting",
            m.get("scheduled_start") or m.get("created_at"),
            m["id"],
            f"Meeting ({m['provider'].upper()}): {m['title']}",
            {"status": m["status"], "join_url": m["join_url"], "type": m["meeting_type"]},
        )
    lead_bookings = session.scalars(select(Booking).where(Booking.lead_id == lead.id)).all()
    for b in lead_bookings:
        add_activity(
            "public_booking",
            b.created_at,
            b.id,
            f"Public Booking ({b.status.capitalize()}): {b.customer_name}",
            {
                "status": b.status,
                "start_time": b.start_time.isoformat() if b.start_time else None,
                "end_time": b.end_time.isoformat() if b.end_time else None,
                "meet_uri": b.google_meet_uri,
                "customer_email": b.customer_email,
                "profile_slug": b.profile.public_slug if b.profile else None,
            },
        )
    timeline.sort(key=lambda item: utc_timestamp(item["occurred_at"]), reverse=True)
    return {
        "lead": lead_response(lead),
        "market_suggestions": (lead.extra or {}).get("market_suggestions", []),
        "overview": {
            "contact_count": contact_count,
            "email_count": len(messages),
            "reply_count": len(replies),
            "meeting_count": len(lead_meetings),
            "lifecycle_stage": (getattr(lead, "stage", None) or (lead.extra or {}).get("stage") or "Lead"),
            "owner": None,
        },
        "contacts": [contact_response(contact) for contact in contacts if contact.is_active],
        "removed_contacts": [contact_response(contact) for contact in contacts if not contact.is_active],
        "apollo_search_results": [{
            "apollo_id": person.apollo_id, "name": person.name, "title": person.title,
            "organization": person.organization_name, "organization_domain": person.organization_domain,
            "organization_matches": domain_matches(person.organization_domain, lead.domain),
            "retrieved_at": person.retrieved_at,
        } for person in search_results],
        "email_history": email_history,
        "replies": [{
            "id": reply.id, "recipient": reply.sender, "subject": reply.subject, "body": reply.body,
            "classification": reply.classification, "received_at": reply.received_at,
        } for reply in replies],
        "campaigns": [{
            "id": campaign.id, "name": campaign.name, "status": campaign.status,
        } for campaign in campaigns],
        "meetings": {"implemented": True, "items": lead_meetings},
        "company_research": {"implemented": False, "items": []},
        "commercial_lifecycle": {"implemented": False, "items": []},
        "timeline": timeline[:limit],
        "timeline_limit": limit,
    }


@app.put("/leads/{lead_id}/domain")
def set_domain(lead_id: str, request: DomainRequest,
               ctx: TenantContext = Depends(get_tenant_context),
               session: Session = Depends(get_db)):
    lead = require_lead(session, lead_id, ctx)
    raw = request.domain.strip()
    parsed = urlsplit(raw if "://" in raw else f"//{raw}")
    if parsed.scheme and parsed.scheme.lower() not in {"http", "https"}:
        raise HTTPException(400, "Enter a company domain or an http(s) website URL.")
    try:
        has_port = parsed.port is not None
    except ValueError as exc:
        raise HTTPException(400, "Enter a valid company domain or website URL.") from exc
    domain = (parsed.hostname or "").lower().rstrip(".")
    if domain.startswith("www."):
        domain = domain[4:]
    if (parsed.username or parsed.password or has_port or len(domain) > 253 or not re.fullmatch(
        r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", domain
    )):
        raise HTTPException(400, "Enter a company domain or an http(s) website URL.")
    lead.domain = domain
    session.commit()
    return lead_response(lead)


@app.post("/leads/{lead_id}/apollo/search")
def search_contacts(lead_id: str,
                    ctx: TenantContext = Depends(get_tenant_context),
                    session: Session = Depends(get_db)):
    lead = require_lead(session, lead_id, ctx)
    if not lead.domain:
        raise HTTPException(400, "Confirm the company domain before searching.")
    try:
        people = apollo.search_people(lead.domain)
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
    if not isinstance(people, list):
        raise HTTPException(502, "Apollo returned an unexpected people list.")
    results = []
    for person in people:
        if not isinstance(person, dict) or not isinstance(person.get("id"), str):
            continue
        organization = person.get("organization")
        organization = organization if isinstance(organization, dict) else {}
        organization_domain = normalized_domain(
            organization.get("primary_domain")
            or organization.get("domain")
            or organization.get("website_url")
            or organization.get("raw_domain")
            or person.get("organization_domain")
        )
        if not organization_domain:
            org_name = (organization.get("name") or "").lower().strip()
            lead_name = (lead.company_name or "").lower().strip()
            if org_name and lead_name and (org_name in lead_name or lead_name in org_name):
                organization_domain = lead.domain
        retrieved = session.scalar(select(ApolloSearchResult).where(
            ApolloSearchResult.lead_id == lead.id, ApolloSearchResult.apollo_id == person["id"]
        ))
        if retrieved is None:
            retrieved = ApolloSearchResult(lead_id=lead.id, apollo_id=person["id"])
            session.add(retrieved)
        retrieved.name = person.get("name") or " ".join(
            part for part in (person.get("first_name"), person.get("last_name_obfuscated")) if part
        ) or None
        retrieved.title = person.get("title")
        departments = person.get("departments")
        retrieved.department = ", ".join(departments) if isinstance(departments, list) and all(
            isinstance(value, str) for value in departments
        ) else None
        retrieved.seniority = person.get("seniority")
        retrieved.organization_name = organization.get("name")
        retrieved.organization_domain = organization_domain
        retrieved.linkedin_url = person.get("linkedin_url")
        retrieved.has_email = person.get("has_email") if isinstance(person.get("has_email"), bool) else None
        retrieved.retrieved_at = now()
        results.append(retrieved)
    session.commit()
    return [{
        "id": person.apollo_id, "name": person.name, "title": person.title,
        "department": person.department, "seniority": person.seniority,
        "organization": person.organization_name, "organization_domain": person.organization_domain,
        "organization_matches": domain_matches(person.organization_domain, lead.domain),
        "linkedin_url": person.linkedin_url, "has_email": person.has_email,
        "retrieved_at": person.retrieved_at,
    } for person in results]


@app.get("/leads/{lead_id}/apollo/search-results")
def saved_search_results(lead_id: str,
                         ctx: TenantContext = Depends(get_tenant_context),
                         session: Session = Depends(get_db)):
    lead = require_lead(session, lead_id, ctx)
    results = session.scalars(select(ApolloSearchResult).where(
        ApolloSearchResult.lead_id == lead.id
    ).order_by(ApolloSearchResult.retrieved_at.desc()).limit(100)).all()
    return [{
        "id": person.apollo_id, "name": person.name, "title": person.title,
        "department": person.department, "seniority": person.seniority,
        "organization": person.organization_name, "organization_domain": person.organization_domain,
        "organization_matches": domain_matches(person.organization_domain, lead.domain),
        "linkedin_url": person.linkedin_url, "has_email": person.has_email,
        "retrieved_at": person.retrieved_at,
    } for person in results]


@app.post("/leads/{lead_id}/apollo/enrich")
def enrich_contact(lead_id: str, request: EnrichRequest,
                  ctx: TenantContext = Depends(get_tenant_context),
                  session: Session = Depends(get_db)):
    lead = require_lead(session, lead_id, ctx)
    if not lead.domain:
        raise HTTPException(400, "Confirm the company domain before enriching.")
    existing = session.scalar(select(Contact).where(
        Contact.lead_id == lead_id, Contact.apollo_id == request.apollo_id
    ))
    if existing and existing.is_active and existing.email:
        raise HTTPException(409, "This contact has already been enriched.")
    candidate = session.scalar(select(ApolloSearchResult).where(
        ApolloSearchResult.lead_id == lead_id, ApolloSearchResult.apollo_id == request.apollo_id
    ))
    if candidate is None:
        raise HTTPException(409, "Search for and review this person before enrichment.")
    if not domain_matches(candidate.organization_domain, lead.domain) and not request.organization_confirmed:
        raise HTTPException(409, "Confirm that this person currently belongs to the selected company before enrichment.")
    try:
        person = apollo.enrich_person(request.apollo_id)
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
    if not isinstance(person, dict):
        raise HTTPException(404, "Apollo did not find an enrichable contact.")
    organization = person.get("organization")
    organization = organization if isinstance(organization, dict) else {}
    enriched_domain = normalized_domain(
        organization.get("primary_domain")
        or organization.get("domain")
        or organization.get("website_url")
        or organization.get("raw_domain")
    )
    org_name = (organization.get("name") or "").lower().strip()
    lead_name = (lead.company_name or "").lower().strip()
    name_matches = bool(org_name and lead_name and (org_name in lead_name or lead_name in org_name))
    candidate_matches = domain_matches(candidate.organization_domain, lead.domain)
    enriched_matches = domain_matches(enriched_domain, lead.domain)
    organization_matches = candidate_matches or enriched_matches or name_matches
    if not organization_matches and not request.organization_confirmed:
        raise HTTPException(409, "Confirm that this person currently belongs to the selected company before saving.")
    raw_email = (
        person.get("email")
        or person.get("corporate_email")
        or (person.get("personal_emails")[0] if isinstance(person.get("personal_emails"), list) and person.get("personal_emails") else None)
        or person.get("sanitized_email")
    )
    email = validate_contact_email(raw_email) if isinstance(raw_email, str) else None
    if email:
        email_domain = email.rsplit("@", 1)[-1].lower()
        if not organization_matches:
            # Person was found at a different organization. Only retain email if it is on the target lead's domain.
            if not domain_matches(email_domain, lead.domain):
                email = None
    departments = person.get("departments")
    dept_str = (
        ", ".join(departments)
        if isinstance(departments, list) and all(isinstance(value, str) for value in departments)
        else candidate.department
    )
    if existing is None:
        contact = Contact(lead_id=lead_id, apollo_id=request.apollo_id)
        session.add(contact)
    else:
        contact = existing
        contact.is_active = True

    contact.name = person.get("name") or candidate.name
    contact.title = person.get("title") or candidate.title
    contact.email = email
    contact.department = dept_str
    contact.seniority = person.get("seniority") or candidate.seniority
    contact.linkedin_url = person.get("linkedin_url") or candidate.linkedin_url
    contact.location = person.get("city") or person.get("location")
    contact.source = "Apollo"
    contact.verification_status = "organization_verified" if organization_matches else "manually_verified"
    contact.updated_at = now()
    if not contact.retrieved_at:
        contact.retrieved_at = now()
    session.commit()
    return contact_response(contact)


@app.get("/contacts")
def list_contacts(
    lead_id: str | None = None,
    product_id: str | None = None,
    limit: int = Query(default=500, ge=1, le=1000),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db)
):
    query = (
        select(Contact, Lead.company_name, Lead.email.label("lead_email"))
        .join(Lead, Contact.lead_id == Lead.id)
        .where(
            Contact.is_active.is_(True),
            tenant_scope_clause(Lead, ctx)
        )
    )
    if lead_id:
        query = query.where(Contact.lead_id == lead_id)
    elif product_id:
        product_lead_ids = select(ProductLead.lead_id).where(ProductLead.product_id == product_id)
        query = query.where(Contact.lead_id.in_(product_lead_ids))
    rows = session.execute(query.order_by(Lead.company_name, Contact.name).limit(limit)).all()
    results = []
    for contact, company_name, lead_email in rows:
        data = contact_response(contact)
        data["company_name"] = company_name
        data["lead_email"] = lead_email
        data["lead_id"] = contact.lead_id
        results.append(data)
    return results


@app.get("/leads/{lead_id}/contacts")
def contacts(lead_id: str,
             ctx: TenantContext = Depends(get_tenant_context),
             session: Session = Depends(get_db)):
    require_lead(session, lead_id, ctx)
    results = session.scalars(select(Contact).where(
        Contact.lead_id == lead_id, Contact.is_active.is_(True)
    ).order_by(Contact.name)).all()
    return [contact_response(contact) for contact in results]


@app.post("/leads/{lead_id}/contacts", status_code=201)
def create_contact(
    lead_id: str,
    data: ContactCreate,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db)
):
    require_lead(session, lead_id, ctx)
    contact = Contact(
        organization_id=ctx.org_id,
        lead_id=lead_id, apollo_id=None, name=data.name.strip(), title=data.title,
        email=validate_contact_email(data.email), phone=data.phone, department=data.department, seniority=data.seniority,
        linkedin_url=data.linkedin_url, location=data.location,
        is_key_decision_maker=data.is_key_decision_maker, source="Manual",
        verification_status="unverified", retrieved_at=now(), updated_at=now(),
    )
    session.add(contact)
    session.commit()
    return contact_response(contact)


@app.put("/leads/{lead_id}/contacts/{contact_id}")
def update_contact(lead_id: str, contact_id: str, data: ContactUpdate,
                   ctx: TenantContext = Depends(get_tenant_context),
                   session: Session = Depends(get_db)):
    require_lead(session, lead_id, ctx)
    contact = session.scalar(select(Contact).where(
        Contact.id == contact_id, Contact.lead_id == lead_id, Contact.is_active.is_(True)
    ))
    if contact is None:
        raise HTTPException(404, "Contact not found.")
    values = data.model_dump(exclude_unset=True)
    if "email" in values:
        values["email"] = validate_contact_email(values["email"])
    if "name" in values and values["name"] is not None:
        values["name"] = values["name"].strip()
    for key, value in values.items():
        setattr(contact, key, value)
    contact.updated_at = now()
    session.commit()
    return contact_response(contact)


@app.delete("/leads/{lead_id}/contacts/{contact_id}", status_code=204)
def remove_contact(lead_id: str, contact_id: str,
                   ctx: TenantContext = Depends(get_tenant_context),
                   session: Session = Depends(get_db)):
    require_lead(session, lead_id, ctx)
    contact = session.scalar(select(Contact).where(
        Contact.id == contact_id, Contact.lead_id == lead_id, Contact.is_active.is_(True)
    ))
    if contact is None:
        raise HTTPException(404, "Contact not found.")
    contact.is_active, contact.updated_at = False, now()
    session.commit()
