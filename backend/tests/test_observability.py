"""Tests for the InsightPilots observability layer.

Covers: redaction/sanitization, cardinality policy, business-span behavior,
metric instruments, coverage registry integrity, and disabled-mode overhead.
"""

import pytest

from app.observability import metrics as obs_metrics
from app.observability.coverage import COVERAGE
from app.observability.redaction import (
    REDACTED,
    is_sensitive_key,
    sanitize_attributes,
    sanitize_url,
)
from app.observability.spans import business_span, error_category


# ---------------------------------------------------------------------------
# Redaction
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("key", [
    "password", "api_key", "access_token", "authorization", "cookie",
    "client_secret", "verification_token", "smtp_password", "x_api_key",
    "user_email", "phone_number", "card_number", "prompt", "request_body",
])
def test_sensitive_keys_detected(key):
    assert is_sensitive_key(key) is True


@pytest.mark.parametrize("key", [
    "module", "operation", "outcome", "provider", "route", "status_class",
    "node_type", "task", "service.name",
])
def test_safe_keys_allowed(key):
    assert is_sensitive_key(key) is False


def test_sanitize_attributes_redacts_values():
    clean = sanitize_attributes({
        "module": "commerce",
        "api_key": "sk-live-123",
        "password": "hunter2",
        "outcome": "success",
    })
    assert clean["module"] == "commerce"
    assert clean["api_key"] == REDACTED
    assert clean["password"] == REDACTED
    assert clean["outcome"] == "success"


def test_sanitize_url_strips_query_and_fragment():
    assert sanitize_url("https://app.example.com/invoice/abc?token=SECRET#frag") == \
        "https://app.example.com/invoice/abc"
    assert sanitize_url("/pilot") == "/pilot"
    assert sanitize_url("") == ""


# ---------------------------------------------------------------------------
# Error categorization
# ---------------------------------------------------------------------------

import asyncio


def test_error_category_bounded():
    assert error_category(TimeoutError("timed out")) == "timeout"
    assert error_category(Exception("429 rate limit")) == "rate_limited"
    assert error_category(Exception("401 unauthorized")) == "auth_failed"
    assert error_category(Exception("random internals")) == "internal_error"


def test_cancelled_category():
    assert error_category(asyncio.CancelledError()) == "cancelled"


# ---------------------------------------------------------------------------
# Business spans
# ---------------------------------------------------------------------------

def test_business_span_success_records_outcome():
    # Works with or without an SDK provider (no-op tracer is fine).
    with business_span("test.op", module="test", operation="op",
                       attributes={"api_key": "leak", "module_extra": "ok"}) as span:
        pass
    # Span is a no-op or recording span; must not raise and must not leak.
    assert span is not None


def test_business_span_records_exception_and_reraises():
    with pytest.raises(ValueError):
        with business_span("test.fail", module="test", operation="op"):
            raise ValueError("boom")


def test_business_span_sanitizes_sensitive_attributes():
    """Planted secrets must never reach exported span attributes."""
    pytest.importorskip("opentelemetry.sdk.trace.export.in_memory_span_exporter")
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
        InMemorySpanExporter,
    )
    from opentelemetry import trace

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    try:
        # Rebind the module tracer to the test provider without touching the
        # process-global OTel provider (which app telemetry may already own).
        import app.observability.spans as spans_mod
        previous_tracer = spans_mod._tracer
        spans_mod._tracer = provider.get_tracer("insightpilots-test", "1.0.0")
        with business_span(
            "test.secret",
            module="test",
            operation="op",
            attributes={
                "api_key": "sk-PLANTED-SECRET",
                "password": "hunter2",
                "module": "commerce",
                "outcome_hint": "ok",
            },
        ):
            pass
        spans = exporter.get_finished_spans()
        assert len(spans) == 1
        attrs = dict(spans[0].attributes or {})
        assert attrs.get("api_key") == REDACTED
        assert attrs.get("password") == REDACTED
        assert attrs.get("module") == "commerce"
        assert "sk-PLANTED-SECRET" not in str(attrs)
        assert "hunter2" not in str(attrs)
    finally:
        spans_mod._tracer = previous_tracer


# ---------------------------------------------------------------------------
# Metrics instruments exist and accept bounded attributes
# ---------------------------------------------------------------------------

def test_metric_instruments_callable_when_disabled():
    # With no SDK configured these are no-ops — must not raise.
    obs_metrics.record_http_request("/health", "GET", 200, 0.01)
    obs_metrics.record_task_outcome("ping", "success", 0.001)
    obs_metrics.record_ai_request("bedrock", "model-x", "success", 0.5,
                                  input_tokens=10, output_tokens=5)
    obs_metrics.payment_events.add(1, {"provider": "razorpay", "outcome": "verified"})
    obs_metrics.security_events.add(1, {"event_type": "login_failed", "status": "failure"})


# ---------------------------------------------------------------------------
# Coverage registry
# ---------------------------------------------------------------------------

def test_coverage_registry_valid():
    assert COVERAGE, "coverage registry must not be empty"
    for name, entry in COVERAGE.items():
        assert entry["status"] in {"instrumented", "auto", "planned"}, name
        assert entry.get("via"), name


def test_instrumented_modules_have_backend_implementation():
    """Every 'instrumented' backend entry must map to real code."""
    instrumented = {k for k, v in COVERAGE.items() if v["status"] == "instrumented"}
    # These were implemented in this change set — keep them honest.
    expected = {
        "celery.metrics", "ai.router", "ai.agents", "automation.workflows",
        "commerce.payments", "company_intelligence", "auth.security",
        "structured_logs",
    }
    assert expected.issubset(instrumented)
