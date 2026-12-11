import contextvars
import logging
import re
import secrets
import time
import uuid
from typing import Any, Mapping

# Thread-safe ContextVars for asynchronous execution
current_trace_id: contextvars.ContextVar[str] = contextvars.ContextVar("current_trace_id", default="")
current_request_id: contextvars.ContextVar[str] = contextvars.ContextVar("current_request_id", default="")
current_org_id: contextvars.ContextVar[str] = contextvars.ContextVar("current_org_id", default="")
current_user_id: contextvars.ContextVar[str] = contextvars.ContextVar("current_user_id", default="")


def get_trace_id() -> str:
    """Return the active trace ID, or generate a 32-character hex ID if none exists."""
    tid = current_trace_id.get()
    if not tid:
        tid = uuid.uuid4().hex
        current_trace_id.set(tid)
    return tid


def get_request_id() -> str:
    """Return the active request ID, or generate a UUID4 string if none exists."""
    rid = current_request_id.get()
    if not rid:
        rid = str(uuid.uuid4())
        current_request_id.set(rid)
    return rid


def set_trace_context(
    trace_id: str,
    request_id: str,
    org_id: str = "",
    user_id: str = "",
) -> None:
    """Bind security and tracing context variables for the current request context."""
    current_trace_id.set(trace_id)
    current_request_id.set(request_id)
    if org_id:
        current_org_id.set(org_id)
    if user_id:
        current_user_id.set(user_id)


def parse_or_generate_trace_context(headers: Mapping[str, str]) -> dict[str, str]:
    """
    Extract or generate distributed tracing headers compatible with:
    1. W3C Trace Context ('traceparent': 00-{trace_id}-{span_id}-{flags})
    2. 'X-Trace-Id' / 'x-trace-id'
    3. 'X-Request-Id' / 'x-request-id'
    """
    raw_traceparent = headers.get("traceparent") or headers.get("Traceparent") or ""
    raw_trace_id = headers.get("x-trace-id") or headers.get("X-Trace-Id") or ""
    raw_request_id = headers.get("x-request-id") or headers.get("X-Request-Id") or headers.get("X-Correlation-Id") or ""

    trace_id = ""
    span_id = secrets.token_hex(8)

    # Validate W3C traceparent (version 00-32hex-16hex-2hex)
    if raw_traceparent:
        match = re.match(r"^00-([a-f0-9]{32})-([a-f0-9]{16})-[a-f0-9]{2}$", raw_traceparent.strip().lower())
        if match:
            trace_id = match.group(1)

    # Validate custom X-Trace-Id (alphanumeric hex or uuid)
    if not trace_id and raw_trace_id:
        clean = re.sub(r"[^a-f0-9]", "", raw_trace_id.strip().lower())
        if len(clean) >= 16:
            trace_id = clean[:32].ljust(32, "0")

    # Generate new 32-character W3C-compliant trace ID if missing
    if not trace_id:
        trace_id = uuid.uuid4().hex

    request_id = raw_request_id.strip() if raw_request_id else str(uuid.uuid4())
    traceparent = f"00-{trace_id}-{span_id}-01"

    return {
        "trace_id": trace_id,
        "span_id": span_id,
        "request_id": request_id,
        "traceparent": traceparent,
    }


class SecurityTraceLogFilter(logging.Filter):
    """
    Logging filter that automatically injects trace_id, request_id, and org_id
    into every LogRecord emitted anywhere across the application.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        record.trace_id = current_trace_id.get() or "-"
        record.request_id = current_request_id.get() or "-"
        record.org_id = current_org_id.get() or "-"
        record.user_id = current_user_id.get() or "-"
        try:
            from opentelemetry import trace as _otel_trace

            _span = _otel_trace.get_current_span()
            if _span is not None and _span.is_recording():
                _sc = _span.get_span_context()
                record.otel_trace_id = format(_sc.trace_id, "032x")
                record.otel_span_id = format(_sc.span_id, "016x")
            else:
                record.otel_trace_id = "-"
                record.otel_span_id = "-"
        except Exception:
            record.otel_trace_id = "-"
            record.otel_span_id = "-"
        return True


def configure_security_logging(level: int = logging.INFO) -> None:
    """
    Configure enterprise logging with structured security & trace metadata.
    Format: [asctime] [levelname] [trace_id=... request_id=... org_id=...] [logger]: message
    """
    root_logger = logging.getLogger()
    trace_filter = SecurityTraceLogFilter()

    # Apply filter to root logger
    if not any(isinstance(f, SecurityTraceLogFilter) for f in root_logger.filters):
        root_logger.addFilter(trace_filter)

    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] [trace_id=%(trace_id)s request_id=%(request_id)s org_id=%(org_id)s otel_trace=%(otel_trace_id)s] [%(name)s]: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    for handler in root_logger.handlers:
        handler.addFilter(trace_filter)
        handler.setFormatter(formatter)


audit_logger = logging.getLogger("gtmprospecting.audit")


def security_audit_log(
    event_type: str,
    action: str,
    actor_id: str | None,
    org_id: str | None,
    target_resource: str | None = None,
    ip_address: str | None = None,
    status: str = "success",
    details: dict[str, Any] | None = None,
) -> None:
    """
    Immutable audit logger for critical security actions (RBAC mutations, auth events,
    data exports, credentials, bulk deletions).
    """
    tid = get_trace_id()
    rid = get_request_id()
    try:
        from app.observability.metrics import security_events
        security_events.add(1, {"event_type": str(event_type)[:64], "status": str(status)[:16]})
    except Exception:
        pass
    entry = {
        "timestamp": time.time(),
        "trace_id": tid,
        "request_id": rid,
        "event_type": event_type,
        "action": action,
        "actor_id": actor_id or "anonymous",
        "org_id": org_id or "-",
        "target_resource": target_resource or "-",
        "ip_address": ip_address or "-",
        "status": status,
        "details": details or {},
    }
    audit_logger.info("AUDIT_EVENT: %s", entry)
