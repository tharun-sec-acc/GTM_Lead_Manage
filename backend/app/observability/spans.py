"""Business-level span helpers.

Wraps ``opentelemetry.trace`` with InsightPilots conventions:

- Span names are ``<module>.<operation>`` (bounded, never include IDs).
- Attributes pass through ``redaction.sanitize_attributes``.
- ``outcome`` is always set: ``success`` | ``failure`` | ``cancelled``.
- Exceptions are recorded on the span AND categorized into a bounded
  ``error_category`` attribute (never the raw exception message, which may
  contain PII or internals).

All helpers degrade to cheap no-ops when the SDK is disabled or no provider
is configured — safe to use in hot paths.
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Iterator

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from app.observability.redaction import sanitize_attributes

logger = logging.getLogger(__name__)
_tracer = trace.get_tracer("insightpilots", "1.0.0")

# Bounded error categories — map exception types / messages to these.
_ERROR_CATEGORIES = {
    "timeout": "timeout",
    "timed out": "timeout",
    "rate limit": "rate_limited",
    "rate_limit": "rate_limited",
    "429": "rate_limited",
    "401": "auth_failed",
    "403": "auth_failed",
    "unauthorized": "auth_failed",
    "forbidden": "auth_failed",
    "404": "not_found",
    "validation": "validation_error",
    "invalid": "validation_error",
    "connection": "network_error",
    "unreachable": "network_error",
    "cancel": "cancelled",
}


def error_category(exc: BaseException) -> str:
    """Classify an exception into a bounded, safe-to-export category."""
    name = type(exc).__name__.lower()
    text = f"{name} {exc}".lower()
    for needle, category in _ERROR_CATEGORIES.items():
        if needle in text:
            return category
    return "internal_error"


@contextmanager
def business_span(
    name: str,
    *,
    module: str,
    operation: str,
    attributes: dict[str, Any] | None = None,
) -> Iterator[trace.Span]:
    """Open a business-operation span.

    ``name`` should be ``<module>.<operation>`` style (e.g.
    ``"ai.converse"``, ``"workflow.node"``). ``module`` and ``operation`` are
    added as bounded attributes automatically.
    """
    attrs = {"module": module, "operation": operation}
    if attributes:
        attrs.update(attributes)
    with _tracer.start_as_current_span(
        name, attributes=sanitize_attributes(attrs)
    ) as span:
        outcome = "success"
        try:
            yield span
        except BaseException as exc:
            outcome = "cancelled" if error_category(exc) == "cancelled" else "failure"
            span.record_exception(exc)
            span.set_attribute("error_category", error_category(exc))
            span.set_attribute("outcome", outcome)
            span.set_status(Status(StatusCode.ERROR, error_category(exc)))
            raise
        finally:
            # Only set on success path; failure/cancelled already set above.
            if outcome == "success":
                span.set_attribute("outcome", "success")


def observed(
    name: str | None = None,
    *,
    module: str,
    operation: str,
    attributes: dict[str, Any] | None = None,
):
    """Decorator: wrap a sync function in a business span.

    Use for meaningful business boundaries (payment verification, invoice
    signing, booking creation). Do NOT decorate trivial getters.
    """
    import functools

    span_name = name or f"{module}.{operation}"

    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            with business_span(span_name, module=module, operation=operation,
                               attributes=attributes):
                return fn(*args, **kwargs)

        return wrapper

    return decorator


def set_outcome(span: trace.Span, outcome: str) -> None:
    """Record a business outcome that isn't an exception (e.g. 'partial')."""
    if span.is_recording():
        span.set_attribute("outcome", outcome)


def add_event(span: trace.Span, name: str, attributes: dict[str, Any] | None = None) -> None:
    if span.is_recording():
        span.add_event(name, sanitize_attributes(attributes or {}))


def current_span() -> trace.Span:
    return trace.get_current_span()


def trace_id_hex() -> str:
    """Current OTel trace id as hex, or '' when no span is recording."""
    span = trace.get_current_span()
    if span is None or not span.is_recording():
        return ""
    return format(span.get_span_context().trace_id, "032x")
