"""Telemetry coverage registry.

Single source of truth for which modules have business-level instrumentation,
used by tests (``test_observability``) and rendered into
``docs/observability/TELEMETRY_COVERAGE.md``.

Statuses:
- ``instrumented`` — dedicated business spans/metrics exist.
- ``auto``        — covered by auto-instrumentation (FastAPI, SQLAlchemy,
                    HTTPX, Redis, Celery) but no business spans yet.
- ``planned``     — identified boundary, not yet instrumented.
"""

COVERAGE: dict[str, dict[str, str]] = {
    # --- Platform ---------------------------------------------------------
    "api.http": {"status": "auto", "via": "FastAPIInstrumentor"},
    "api.middleware": {"status": "auto", "via": "FastAPIInstrumentor + tracing.py"},
    "db.postgres": {"status": "auto", "via": "SQLAlchemyInstrumentor"},
    "cache.redis": {"status": "auto", "via": "RedisInstrumentor"},
    "celery.tasks": {"status": "auto", "via": "CeleryInstrumentor"},
    "celery.metrics": {"status": "instrumented", "via": "app.observability.metrics"},
    "httpx.outbound": {"status": "auto", "via": "HTTPXClientInstrumentor"},
    "structured_logs": {"status": "instrumented", "via": "LoggingInstrumentor + SecurityTraceLogFilter"},

    # --- AI ----------------------------------------------------------------
    "ai.router": {"status": "instrumented", "via": "app.ai.service + observability.spans"},
    "ai.agents": {"status": "instrumented", "via": "company_intelligence.orchestrator"},
    "ai.bedrock": {"status": "instrumented", "via": "ai.router spans + httpx auto"},

    # --- Business modules ---------------------------------------------------
    "crm": {"status": "auto", "via": "FastAPI + SQLAlchemy"},
    "company_intelligence": {"status": "instrumented", "via": "research job spans"},
    "market_intelligence": {"status": "auto", "via": "Celery task spans"},
    "prospecting": {"status": "auto", "via": "FastAPI + provider httpx spans"},
    "automation.workflows": {"status": "instrumented", "via": "workflow node spans"},
    "commerce.payments": {"status": "instrumented", "via": "payment event spans"},
    "commerce.invoices": {"status": "auto", "via": "FastAPI + SQLAlchemy"},
    "email.sequences": {"status": "auto", "via": "Celery task spans"},
    "email.mailbox": {"status": "auto", "via": "Celery task spans"},
    "omnichannel": {"status": "auto", "via": "FastAPI + provider httpx spans"},
    "telephony": {"status": "auto", "via": "FastAPI + httpx spans"},
    "advertising": {"status": "auto", "via": "provider httpx spans"},
    "booking.meetings": {"status": "auto", "via": "FastAPI + Celery spans"},
    "ocr.documents": {"status": "auto", "via": "FastAPI spans"},
    "projects": {"status": "auto", "via": "FastAPI + SQLAlchemy"},
    "support.tickets": {"status": "auto", "via": "FastAPI + SQLAlchemy"},
    "portals.customer": {"status": "auto", "via": "FastAPI spans"},
    "renewals": {"status": "auto", "via": "Celery task spans"},
    "analytics.reports": {"status": "auto", "via": "FastAPI + SQLAlchemy"},
    "admin.developer": {"status": "auto", "via": "FastAPI spans + audit log"},
    "auth.security": {"status": "instrumented", "via": "security_audit_log + metrics"},

    # --- Frontend -----------------------------------------------------------
    "frontend.next_server": {"status": "instrumented", "via": "instrumentation.ts + @vercel/otel"},
    "frontend.browser_rum": {"status": "instrumented", "via": "lib/observability/rum.ts"},
    "frontend.telemetry_ingest": {"status": "instrumented", "via": "/api/telemetry route"},
}
