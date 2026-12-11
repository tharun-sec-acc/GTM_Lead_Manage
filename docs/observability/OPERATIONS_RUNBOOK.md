# Observability Operations Runbook

Non-specialist guide. All commands assume repo root `GTM_Lead_Manage`.

## Enable / disable telemetry

```bash
# Enable (app already defaults to off unless OTEL_* set):
OTEL_ENABLED=true OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318 \
  docker compose up -d api worker scheduler

# Disable completely (SDK no-op, negligible overhead):
OTEL_SDK_DISABLED=true docker compose up -d api worker scheduler
```

Per-signal control: `OTEL_METRICS_ENABLED=false`, `OTEL_LOGS_ENABLED=false`.
Sampling: `OTEL_TRACES_SAMPLER=traceidratio OTEL_TRACES_SAMPLER_ARG=0.1`.

## Development monitoring (lightweight)

Already running in the default compose stack:

- **Jaeger UI**: http://localhost:16686 — search traces by service
  (`insightpilots-api`, `insightpilots-worker`), find a trace, see the
  full browser→API→DB→Celery→AI waterfall.
- **Collector metrics**: inside container only (`localhost:8888`).

## Full monitoring stack

```bash
docker compose -f docker-compose.yml -f docker-compose.observability.yml up -d
```

- **Grafana**: http://localhost:3001 (admin / `$GRAFANA_ADMIN_PASSWORD`)
- **Prometheus**: http://localhost:9090
- **Loki**: http://localhost:3100
- **Tempo**: internal :3200 (query via Grafana)
- Dashboards are provisioned under folder **InsightPilots**:
  Platform Overview, API Performance, Celery & Jobs, AI & Agents,
  Integrations/Payments/Security, Browser RUM & Workflows.

To send app telemetry to the full collector instead of the dev one, set
`OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector-full:4318` for the app
services and `NEXT_PUBLIC` server env `OTEL_EXPORTER_OTLP_ENDPOINT` for the
frontend.

## Common investigations

### API errors (`#api-errors`)
1. Grafana → Platform Overview → error rate panel.
2. API Performance → error ratio by route → find the hot route.
3. Tempo → query `{ resource.service.name="insightpilots-api" && status=error }`
   or open the trace from a Loki log line (`trace_id` field).
4. Check `insightpilots.http.duration` p99 for that route.

### Slow API (`#api-latency`)
- API Performance → "Slowest routes" table → drill into Tempo trace →
  look for long `db.*` or `http.client` child spans.

### Failed Celery tasks (`#celery-tasks`)
- Celery & Jobs dashboard → failure rate by task.
- Worker logs in Loki: `{service_name="insightpilots-worker"} |= "ERROR"`.
- Each task is a trace — search Tempo `{ name =~ "run_research_job" }` etc.

### Queue backlog (`#queue-backlog`)
- Check `insightpilots_celery_queue_depth` and worker count:
  `docker compose exec worker celery -A app.tasks:celery_app inspect active`.
- Beat schedule lives in `backend/app/tasks.py` `beat_schedule`.

### Provider / integration errors
- Integrations dashboard → provider errors by `error_category`
  (timeout, rate_limited, auth_failed…).
- Never contains credentials — only bounded categories.

### AI cost / latency
- AI dashboard → tokens by direction, latency p95 by provider.
- Token usage is provider-reported only; spans never contain prompts.

### Payment failures
- `insightpilots.payments.events{outcome!="verified"}` + webhook events.
- Commerce spans: `commerce.verify_payment`, `commerce.payment_webhook`.

### Security events
- `insightpilots.security.events` by `event_type`/`status`; the durable
  record remains `gtmprospecting.audit` logs — telemetry is for alerting,
  not compliance evidence.

## Telemetry pipeline failures

- Collector down → app keeps working; spans queue then drop.
  Check `docker compose ps otel-collector` / `otel-collector-full`.
- Grafana shows "No data" → verify Prometheus targets
  (Status → Targets) and that the collector prometheus exporter is up.
- Browser telemetry missing → check `/api/telemetry` returns 204 and
  `NEXT_PUBLIC_OTEL_BROWSER` isn't `false`.

## Retention & cost

Initial retention strategy (implemented in the stack configs):

| Signal | Retention | Where configured |
|---|---|---|
| Distributed traces | 14 days | `observability/tempo/tempo.yaml` → `block_retention: 336h` |
| Application logs | 30 days | `observability/loki/loki.yaml` → `retention_period: 720h` |
| Infrastructure + aggregated performance metrics | 30 days | `docker-compose.observability.yml` → Prometheus `--storage.tsdb.retention.time=30d` |
| Aggregated performance metrics (90-day tier) | 90 days | **Not in local TSDB** — requires Thanos/Mimir or remote_write to a managed long-term store; documented gap |
| AI operational telemetry | 14–30 days | Covered by traces (14d) + metrics (30d) above |
| Business analytics | per business requirements | Lives in the application database, not telemetry |
| Security audit records | per compliance | `gtmprospecting.audit` durable logs + app DB — **not** governed by telemetry retention |
| Financial transaction records | per regulations | Commerce DB ledger is the source of truth — telemetry never replaces it |

Notes:
- Trace sampling (`OTEL_TRACES_SAMPLER_ARG`) is the biggest cost lever —
  lower it before shortening retention.
- The dev profile (Jaeger) keeps whatever Jaeger defaults to; set
  `SPAN_STORAGE_TYPE`/badger options if long dev retention is needed.
- Never point retention decisions at sampled traces for security,
  financial or audit evidence — those live in durable app storage.
