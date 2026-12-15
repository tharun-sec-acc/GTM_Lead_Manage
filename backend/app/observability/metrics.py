"""Pre-built ``insightpilots.*`` metric instruments.

All instruments are created once at module import against the global meter
provider. When OpenTelemetry is disabled the meter is a no-op proxy, so
calling these functions has near-zero cost and produces no series.

Cardinality policy (enforced by convention + tests):
- NEVER label with: user_id, org_id, lead_id, invoice_id, execution_id,
  trace_id, raw URLs, free-text errors.
- Allowed bounded dimensions: module, operation, provider, outcome,
  error_category, queue, route template, status_class, channel, stage.
"""
from __future__ import annotations

from opentelemetry import metrics

_meter = metrics.get_meter("insightpilots", "1.0.0")

# ---------------------------------------------------------------------------
# HTTP / API
# ---------------------------------------------------------------------------
http_requests = _meter.create_counter(
    "insightpilots.http.requests",
    description="HTTP requests handled by the API, by normalized route and status class.",
    unit="{request}",
)
http_duration = _meter.create_histogram(
    "insightpilots.http.duration",
    description="HTTP request duration in seconds.",
    unit="s",
)
http_active = _meter.create_up_down_counter(
    "insightpilots.http.active_requests",
    description="Currently in-flight HTTP requests.",
    unit="{request}",
)

# ---------------------------------------------------------------------------
# Celery / background jobs
# ---------------------------------------------------------------------------
celery_task_duration = _meter.create_histogram(
    "insightpilots.celery.task.duration",
    description="Celery task execution duration in seconds.",
    unit="s",
)
celery_task_outcomes = _meter.create_counter(
    "insightpilots.celery.task.outcomes",
    description="Celery task terminal outcomes (success, failure, retry, revoked).",
    unit="{task}",
)
celery_queue_depth = _meter.create_gauge(
    "insightpilots.celery.queue.depth",
    description="Waiting jobs in each default Redis priority list.",
)
workflow_delivery_count = _meter.create_gauge(
    "insightpilots.workflow.delivery.count",
    description="Outstanding event deliveries by state.",
)
workflow_delivery_overdue = _meter.create_gauge(
    "insightpilots.workflow.delivery.overdue",
    description="Seconds since the oldest pending or expired lease became due.",
)
workflow_delivery_sample = _meter.create_gauge(
    "insightpilots.workflow.delivery.sample",
    description="Unix timestamp of the latest successful delivery and queue sample.",
)

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
db_query_duration = _meter.create_histogram(
    "insightpilots.db.query.duration",
    description="Database query duration in seconds.",
    unit="s",
)
db_connections_active = _meter.create_up_down_counter(
    "insightpilots.db.connections.active",
    description="Currently active database connections.",
    unit="{connection}",
)
db_connections_idle = _meter.create_up_down_counter(
    "insightpilots.db.connections.idle",
    description="Currently idle database connections.",
    unit="{connection}",
)

# ---------------------------------------------------------------------------
# Circuit breakers
# ---------------------------------------------------------------------------
circuit_breaker_state = _meter.create_gauge(
    "insightpilots.circuit_breaker.state",
    description="Circuit breaker state (0=closed, 1=open, 2=half_open).",
)
circuit_breaker_failures = _meter.create_counter(
    "insightpilots.circuit_breaker.failures",
    description="Circuit breaker failure count.",
    unit="{failure}",
)

# ---------------------------------------------------------------------------
# Provider calls
# ---------------------------------------------------------------------------
provider_calls = _meter.create_counter(
    "insightpilots.provider.calls",
    description="External provider API calls by provider and outcome.",
    unit="{call}",
)
provider_call_duration = _meter.create_histogram(
    "insightpilots.provider.call.duration",
    description="External provider API call duration in seconds.",
    unit="s",
)
provider_circuit_open = _meter.create_counter(
    "insightpilots.provider.circuit_open",
    description="Provider calls rejected due to open circuit breaker.",
    unit="{call}",
)

# ---------------------------------------------------------------------------
# SSE / Real-time
# ---------------------------------------------------------------------------
sse_connections_active = _meter.create_up_down_counter(
    "insightpilots.sse.connections.active",
    description="Currently active SSE connections.",
    unit="{connection}",
)
sse_messages_sent = _meter.create_counter(
    "insightpilots.sse.messages.sent",
    description="SSE messages sent to clients.",
    unit="{message}",
)
sse_connection_errors = _meter.create_counter(
    "insightpilots.sse.connection.errors",
    description="SSE connection errors.",
    unit="{error}",
)

# ---------------------------------------------------------------------------
# Workflow execution
# ---------------------------------------------------------------------------
workflow_execution_duration = _meter.create_histogram(
    "insightpilots.workflow.execution.duration",
    description="Workflow execution duration in seconds.",
    unit="s",
)
workflow_node_duration = _meter.create_histogram(
    "insightpilots.workflow.node.duration",
    description="Workflow node execution duration in seconds.",
    unit="s",
)
workflow_executions = _meter.create_counter(
    "insightpilots.workflow.executions",
    description="Workflow execution outcomes.",
    unit="{execution}",
)

# ---------------------------------------------------------------------------
# AI / LLM
# ---------------------------------------------------------------------------
ai_requests = _meter.create_counter(
    "insightpilots.ai.requests",
    description="AI inference requests by provider, model and outcome.",
    unit="{request}",
)
ai_tokens = _meter.create_counter(
    "insightpilots.ai.tokens",
    description="AI tokens consumed, split by direction (input/output).",
    unit="{token}",
)
ai_duration = _meter.create_histogram(
    "insightpilots.ai.duration",
    description="AI inference duration in seconds.",
    unit="s",
)
agent_runs = _meter.create_counter(
    "insightpilots.agent.runs",
    description="AI agent / research pipeline runs by outcome and stage.",
    unit="{run}",
)

# ---------------------------------------------------------------------------
# External providers / integrations
# ---------------------------------------------------------------------------
provider_calls = _meter.create_counter(
    "insightpilots.provider.calls",
    description="Outbound provider API calls by provider, operation and outcome.",
    unit="{call}",
)
provider_duration = _meter.create_histogram(
    "insightpilots.provider.duration",
    description="Outbound provider API call duration in seconds.",
    unit="s",
)
provider_errors = _meter.create_counter(
    "insightpilots.provider.errors",
    description="Outbound provider failures by provider and error category.",
    unit="{error}",
)

# ---------------------------------------------------------------------------
# Business outcomes
# ---------------------------------------------------------------------------
workflow_executions = _meter.create_counter(
    "insightpilots.workflow.executions",
    description="Workflow executions by outcome.",
    unit="{execution}",
)
workflow_node_duration = _meter.create_histogram(
    "insightpilots.workflow.node.duration",
    description="Workflow node execution duration in seconds.",
    unit="s",
)
research_jobs = _meter.create_counter(
    "insightpilots.research.jobs",
    description="Company research jobs by outcome.",
    unit="{job}",
)
payment_events = _meter.create_counter(
    "insightpilots.payments.events",
    description="Payment lifecycle events by provider and outcome.",
    unit="{event}",
)
message_dispatch = _meter.create_counter(
    "insightpilots.messages.dispatch",
    description="Outbound message dispatch attempts by channel and outcome.",
    unit="{message}",
)
security_events = _meter.create_counter(
    "insightpilots.security.events",
    description="Security-relevant events by category and outcome.",
    unit="{event}",
)
booking_events = _meter.create_counter(
    "insightpilots.booking.events",
    description="Meeting booking lifecycle events by outcome.",
    unit="{event}",
)
ocr_documents = _meter.create_counter(
    "insightpilots.ocr.documents",
    description="OCR/document processing runs by outcome.",
    unit="{document}",
)
webhook_events = _meter.create_counter(
    "insightpilots.webhooks.events",
    description="Inbound webhook processing by provider and outcome.",
    unit="{event}",
)

# ---------------------------------------------------------------------------
# Telephony
# ---------------------------------------------------------------------------
telephony_calls_started = _meter.create_counter(
    "insightpilots.telephony.calls.started",
    description="Outbound call attempts by provider and initial status.",
    unit="{call}",
)
telephony_calls_answered = _meter.create_counter(
    "insightpilots.telephony.calls.answered",
    description="Calls that reached answered/in-progress state.",
    unit="{call}",
)
telephony_calls_completed = _meter.create_counter(
    "insightpilots.telephony.calls.completed",
    description="Calls reaching a terminal state, by provider and outcome.",
    unit="{call}",
)
telephony_calls_failed = _meter.create_counter(
    "insightpilots.telephony.calls.failed",
    description="Call setup or carrier failures by provider.",
    unit="{call}",
)
telephony_call_duration = _meter.create_histogram(
    "insightpilots.telephony.call.duration",
    description="Answered call duration in minutes.",
    unit="min",
)
telephony_provider_errors = _meter.create_counter(
    "insightpilots.telephony.provider.errors",
    description="Carrier adapter errors by provider and category.",
    unit="{error}",
)
telephony_webhook_events = _meter.create_counter(
    "insightpilots.telephony.webhook.events",
    description="Carrier webhook events by provider and outcome.",
    unit="{event}",
)

# ---------------------------------------------------------------------------
# Helpers — keep call sites one-liners
# ---------------------------------------------------------------------------

def record_http_request(route: str, method: str, status: int, duration_s: float) -> None:
    status_class = f"{status // 100}xx" if status else "error"
    http_requests.add(1, {"route": route, "method": method, "status_class": status_class})
    http_duration.record(duration_s, {"route": route, "method": method})


def record_task_outcome(task_name: str, outcome: str, duration_s: float) -> None:
    celery_task_outcomes.add(1, {"task": task_name, "outcome": outcome})
    celery_task_duration.record(duration_s, {"task": task_name})


def record_ai_request(provider: str, model: str | None, outcome: str,
                      duration_s: float, input_tokens: int | None = None,
                      output_tokens: int | None = None) -> None:
    attrs = {"provider": provider, "model": model or "unknown", "outcome": outcome}
    ai_requests.add(1, attrs)
    ai_duration.record(duration_s, attrs)
    if input_tokens:
        ai_tokens.add(input_tokens, {**attrs, "direction": "input"})
    if output_tokens:
        ai_tokens.add(output_tokens, {**attrs, "direction": "output"})


# ---------------------------------------------------------------------------
# Product Analytics
# ---------------------------------------------------------------------------
analytics_events_tracked = _meter.create_counter(
    "insightpilots.analytics.events_tracked",
    description="Analytics events tracked by type.",
    unit="{event}",
)
analytics_sessions_active = _meter.create_gauge(
    "insightpilots.analytics.active_sessions",
    description="Currently active analytics sessions.",
    unit="{session}",
)
analytics_aggregation_duration = _meter.create_histogram(
    "insightpilots.analytics.aggregation_duration",
    description="Duration of analytics aggregation tasks in seconds.",
    unit="s",
)
analytics_cache_hits = _meter.create_counter(
    "insightpilots.analytics.cache_hits",
    description="Analytics cache hits by cache type.",
    unit="{hit}",
)
analytics_cache_misses = _meter.create_counter(
    "insightpilots.analytics.cache_misses",
    description="Analytics cache misses by cache type.",
    unit="{miss}",
)
analytics_errors = _meter.create_counter(
    "insightpilots.analytics.errors",
    description="Analytics system errors by type.",
    unit="{error}",
)


def record_analytics_event(event_name: str) -> None:
    """Record an analytics event being tracked."""
    analytics_events_tracked.add(1, {"event_name": event_name})


def record_analytics_aggregation(duration_s: float, pages_aggregated: int) -> None:
    """Record analytics aggregation task completion."""
    analytics_aggregation_duration.record(duration_s, {"pages_aggregated": str(pages_aggregated)})


def record_analytics_cache_hit(cache_type: str) -> None:
    """Record an analytics cache hit."""
    analytics_cache_hits.add(1, {"cache_type": cache_type})


def record_analytics_cache_miss(cache_type: str) -> None:
    """Record an analytics cache miss."""
    analytics_cache_misses.add(1, {"cache_type": cache_type})


def record_analytics_error(error_type: str) -> None:
    """Record an analytics system error."""
    analytics_errors.add(1, {"error_type": error_type})
