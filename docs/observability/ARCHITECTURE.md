# InsightPilots Observability Architecture

Vendor-neutral telemetry built on **OpenTelemetry**. Nothing in the application
depends on a specific backend; exporters are selected by configuration.

```
┌─────────────────────────────────────────────────────────────────────┐
│ insightpilots-browser  (Next.js client RUM → OTLP/HTTP JSON)        │
│        │  POST /api/telemetry (same-origin, validated, rate-limited)│
│        ▼                                                            │
│ insightpilots-web     (Next.js server — @vercel/otel, Node runtime) │
│        │  rewrites → /api/*                                         │
│        ▼                                                            │
│ insightpilots-api     (FastAPI — FastAPI/SQLAlchemy/HTTPX/Redis/    │
│        │               Celery/Logging instrumentors + business     │
│        │               spans in app.observability)                  │
│        ├──► insightpilots-worker   (Celery tasks + beat)            │
│        └──► insightpilots-scheduler                                │
│        │  OTLP/HTTP (traces, metrics, logs)                        │
│        ▼                                                            │
│ otel-collector (dev)  or  otel-collector-full (full profile)        │
│        │                                                            │
│        ├──► Jaeger (dev traces, :16686)                             │
│        ├──► Prometheus (:8889 dev / :8890 full)                     │
│        ├──► Tempo    (full: traces)                                 │
│        ├──► Loki     (full: logs)                                   │
│        └──► Grafana  (full: dashboards + alerts, :3001)             │
└─────────────────────────────────────────────────────────────────────┘
```

## Service identities

| service.name               | Process                          |
|----------------------------|----------------------------------|
| insightpilots-api          | FastAPI / uvicorn                |
| insightpilots-web          | Next.js server                   |
| insightpilots-browser      | Browser RUM spans                |
| insightpilots-worker       | Celery worker                    |
| insightpilots-scheduler    | Celery beat                      |
| otel-collector(-full)      | Collector self-metrics           |

Resource attributes: `service.namespace=insightpilots`,
`service.version` (APP_VERSION/GIT_SHA/app_version),
`deployment.environment.name`, `service.instance.id`/`host.name`.
Tenant IDs are **never** resource attributes (shared multi-tenant process).

## Configuration precedence

1. `OTEL_SDK_DISABLED=true` — global kill switch, wins over everything.
2. `OTEL_ENABLED` / `settings.otel_enabled` — app-level enable.
3. `OTEL_EXPORTER_OTLP_ENDPOINT` presence implies enable.
4. Per-signal flags: `OTEL_TRACES_EXPORTER`, `OTEL_METRICS_ENABLED`,
   `OTEL_LOGS_ENABLED` (app extensions), standard `OTEL_*` vars honored by
   the SDK where supported (`OTEL_TRACES_SAMPLER`, `OTEL_SERVICE_NAME`,
   `OTEL_RESOURCE_ATTRIBUTES` via SDK defaults).

Browser RUM: `NEXT_PUBLIC_OTEL_BROWSER=false` disables it entirely.

## Trace propagation

W3C `traceparent`/`tracstate`. Propagated browser → Next.js → FastAPI →
HTTPX outbound → Celery (via CeleryInstrumentor headers) → downstream tasks.
The app's legacy `X-Trace-Id`/`X-Request-Id` correlation (`app.tracing`)
coexists; OTel span/trace IDs are injected into every log record by
`LoggingInstrumentor` + `SecurityTraceLogFilter`.

## Privacy model (enforced at 3 layers)

1. **Application** — `app/observability/redaction.py` sanitizes every
   business-span attribute; denylist covers credentials, tokens, PII,
   payment data, message bodies, prompts/completions.
2. **Collector** — `attributes/redact` processor deletes sensitive keys
   (auth headers, cookies, db statements, prompts, URL query/full).
3. **Ingest route** — `/api/telemetry` drops browser attributes whose keys
   match a sensitive pattern and truncates values.

Metric cardinality policy: no user/org/lead/invoice/execution IDs, trace
IDs, raw URLs or free-text errors as labels — see `METRIC_CATALOG.md`.

## Failure isolation

- SDK disabled or collector unreachable → BatchSpanProcessor queues drop;
  the app never blocks on telemetry (bounded queues, drop-on-full).
- `/api/telemetry` returns 204 even when the collector is down.
- Business spans are no-ops without a configured provider.

## Profiles

- **dev** (default `docker-compose.yml`): Jaeger + Prometheus endpoint +
  debug logs. Lightweight.
- **full** (`docker-compose.observability.yml`): adds Prometheus, Tempo,
  Loki, Grafana with provisioned datasources, 6 dashboards, alert rules.
- **production**: run the observability stack on separate hosts; point
  `OTEL_EXPORTER_OTLP_ENDPOINT` at the collector's internal address. See
  `OPERATIONS_RUNBOOK.md`.
