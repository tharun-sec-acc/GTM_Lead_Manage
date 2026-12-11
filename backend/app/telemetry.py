"""
OpenTelemetry bootstrap for InsightPilots.

Exports traces, metrics and logs over OTLP/HTTP to any OpenTelemetry-compatible
backend (Jaeger, Tempo, Honeycomb, Datadog, Grafana Cloud, etc.).

Enable by setting any of:
  - OTEL_ENABLED=true            (pydantic setting: settings.otel_enabled)
  - OTEL_EXPORTER_OTLP_ENDPOINT  (e.g. http://jaeger:4318, https://otlp.example.com)

Disable explicitly with OTEL_SDK_DISABLED=true (standard OTel convention).

The app's existing trace_id/request_id/org_id log correlation (app.tracing)
is kept; OTel span/trace IDs are additionally injected into every log record
by opentelemetry-instrumentation-logging, and this module also stamps
otel_trace_id/otel_span_id attributes used by the security log formatter.
"""

import logging
import os

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.celery import CeleryInstrumentor
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.logging import LoggingInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import (
    ALWAYS_OFF,
    ALWAYS_ON,
    ParentBased,
    TraceIdRatioBased,
)

try:  # opentelemetry-sdk >= 1.46
    from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
    from opentelemetry.instrumentation.logging.handler import LoggingHandler
    from opentelemetry.logs import set_logger_provider
    from opentelemetry.sdk.logs import LoggerProvider
    from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
except ImportError:  # older SDKs
    from opentelemetry._logs import set_logger_provider
    from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
    from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
    from opentelemetry.sdk._logs.export import BatchLogRecordProcessor

from app.config import settings

logger = logging.getLogger(__name__)

_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}

_initialized = False


def _env_flag(name: str) -> bool | None:
    value = os.getenv(name, "").strip().lower()
    if value in _TRUTHY:
        return True
    if value in _FALSY:
        return False
    return None


def telemetry_enabled() -> bool:
    """Resolve whether OTel export should run for this process."""
    if _env_flag("OTEL_SDK_DISABLED") is True:
        return False
    if _env_flag("OTEL_SDK_DISABLED") is False:
        # Explicitly enabled via standard env var
        return True
    if _env_flag("OTEL_ENABLED") is not None:
        return _env_flag("OTEL_ENABLED") is True
    if settings.otel_enabled:
        return True
    # Presence of an OTLP endpoint implies intent to export.
    return bool(os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"))


def _build_resource(service_name: str | None) -> Resource:
    import socket

    version = (
        os.getenv("APP_VERSION")
        or os.getenv("GIT_SHA")
        or settings.app_version
    )
    return Resource.create(
        {
            "service.name": service_name or settings.otel_service_name,
            "service.namespace": "insightpilots",
            "service.version": version,
            "service.instance.id": socket.gethostname(),
            "deployment.environment": settings.environment,
            "deployment.environment.name": settings.environment,
            "host.name": socket.gethostname(),
        }
    )


def _signal_enabled(env_name: str, setting: bool) -> bool:
    flag = _env_flag(env_name)
    return setting if flag is None else flag


def _signal_url(base: str, path: str) -> str:
    """OTel SDK >=1.46 expects the full signal URL; append the signal path to the base endpoint."""
    return base.rstrip("/") + path


def _build_sampler():
    """Head-based sampler driven by standard OTEL_TRACES_SAMPLER env vars.

    Supports: always_on, always_off, traceidratio, parentbased_* variants.
    Defaults to parentbased_always_on (respect upstream sampling decisions,
    keep everything otherwise)."""
    name = os.getenv("OTEL_TRACES_SAMPLER", "parentbased_always_on").strip().lower()
    parent_based = name.startswith("parentbased_")
    root = name.removeprefix("parentbased_")

    if root == "always_off":
        sampler = ALWAYS_OFF
    elif root == "traceidratio":
        try:
            ratio = float(os.getenv("OTEL_TRACES_SAMPLER_ARG", "1.0"))
        except ValueError:
            ratio = 1.0
        sampler = TraceIdRatioBased(max(0.0, min(1.0, ratio)))
    else:
        sampler = ALWAYS_ON

    return ParentBased(root=sampler) if parent_based else sampler


_EXCLUDED_URLS = "/health,/api/health,/ready,/api/ready,/metrics,/api/metrics"


def _instrument_fastapi_app(app) -> None:
    """Idempotently instrument a FastAPI app (safe on repeat init calls)."""
    if getattr(app, "_is_instrumented_by_opentelemetry", False):
        return
    FastAPIInstrumentor.instrument_app(app, excluded_urls=_EXCLUDED_URLS)


def init_telemetry(app=None, service_name: str | None = None) -> bool:
    """
    Configure OTel SDK providers and instrument common libraries.
    Safe to call multiple times — providers are configured once, but a
    later call that passes ``app`` still gets FastAPI instrumentation
    (module import order can run this first from Celery task modules).
    Returns True when telemetry was actually enabled.
    """
    global _initialized
    if _initialized:
        if app is not None:
            _instrument_fastapi_app(app)
        return telemetry_enabled()
    _initialized = True

    if not telemetry_enabled():
        logger.debug("OpenTelemetry disabled (set OTEL_ENABLED=true or OTEL_EXPORTER_OTLP_ENDPOINT to enable).")
        return False

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT") or settings.otel_exporter_otlp_endpoint
    resource = _build_resource(service_name)

    # Traces
    tracer_provider = TracerProvider(resource=resource, sampler=_build_sampler())
    tracer_provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=_signal_url(endpoint, "/v1/traces")))
    )
    trace.set_tracer_provider(tracer_provider)

    # Metrics (some backends like Jaeger are traces-only — disable via OTEL_METRICS_ENABLED=false)
    if _signal_enabled("OTEL_METRICS_ENABLED", settings.otel_metrics_enabled):
        meter_provider = MeterProvider(
            resource=resource,
            metric_readers=[
                PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=_signal_url(endpoint, "/v1/metrics")))
            ],
        )
        metrics.set_meter_provider(meter_provider)

    # Logs — bridge stdlib logging into OTel log records and attach trace context
    if _signal_enabled("OTEL_LOGS_ENABLED", settings.otel_logs_enabled):
        logger_provider = LoggerProvider(resource=resource)
        logger_provider.add_log_record_processor(
            BatchLogRecordProcessor(OTLPLogExporter(endpoint=_signal_url(endpoint, "/v1/logs")))
        )
        set_logger_provider(logger_provider)
        logging.getLogger().addHandler(LoggingHandler(logger_provider=logger_provider))

    # Auto-instrumentation for outbound/infrastructure calls
    SQLAlchemyInstrumentor().instrument()
    HTTPXClientInstrumentor().instrument()
    RedisInstrumentor().instrument()
    LoggingInstrumentor().instrument()

    if app is not None:
        _instrument_fastapi_app(app)

    logger.info(
        "OpenTelemetry enabled: service=%s endpoint=%s",
        resource.attributes.get("service.name"),
        endpoint,
    )
    return True


def instrument_celery(celery_app=None) -> bool:
    """Instrument Celery workers/beat for distributed traces across tasks."""
    if not init_telemetry(service_name=settings.otel_service_name):
        return False
    CeleryInstrumentor().instrument()
    return True
