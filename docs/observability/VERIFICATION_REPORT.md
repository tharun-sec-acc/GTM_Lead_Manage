# Observability Verification Report

Date: 2026-12-11. Environment: local Docker Compose dev stack
(api, worker, scheduler, db, redis, otel-collector, jaeger) + Next.js prod
server on :3105.

## What existed before

- `backend/app/telemetry.py`: OTLP traces/metrics/logs bootstrap,
  FastAPI/SQLAlchemy/HTTPX/Redis/Celery/Logging instrumentors,
  `OTEL_*` env handling, parent-based sampler.
- `backend/app/tracing.py`: trace/request/org contextvars, W3C
  traceparent parsing, security audit log.
- `otel-collector-config.yaml`: OTLP→Jaeger + Prometheus + debug.
- Compose services: api/worker/scheduler with `OTEL_ENABLED=true`.
- `tests/test_telemetry.py`: enable/disable logic tests.

## Defects found & fixed during verification

1. **API HTTP spans mislabeled + FastAPI never instrumented.**
   `app.company_intelligence.api` imports `app.tasks` at module level;
   `tasks.py` ran `init_telemetry(service_name="insightpilots-worker")`
   during `import app.main`, setting `_initialized` before
   `main.py`'s `init_telemetry(app=app)` — early return skipped
   `FastAPIInstrumentor.instrument_app`. API spans appeared under
   `insightpilots-worker` in Jaeger.
   Fix: `tasks.py` now honors `OTEL_SERVICE_NAME` env (per-service correct
   name in every process); `init_telemetry` re-attempts idempotent
   FastAPI instrumentation on repeat calls.
   Verified: `insightpilots-api` service + `GET /batches` spans in Jaeger.

2. **Dev collector lacked memory limiter / resource normalization /
   self-metrics.** Config extended (memory_limiter 400MiB, resource
   upsert, prometheus/self scrape); recreated container healthy.

3. **`test_telemetry_disabled_by_default` failed in containers** where
   `OTEL_ENABLED=true` is set — test now also patches the pydantic
   setting. 37/37 telemetry tests pass.

## Implemented in this change set

### Backend (`backend/app/`)
- `observability/__init__.py`, `metrics.py` — 20+ `insightpilots.*`
  instruments (HTTP, Celery, AI, providers, workflows, payments,
  security, bookings, OCR, webhooks, messages) with bounded attributes.
- `observability/spans.py` — `business_span`, `@observed`, bounded
  `error_category`, outcome attributes, exception recording.
- `observability/redaction.py` — sensitive-key denylist + URL sanitizer.
- `observability/coverage.py` — machine-readable coverage registry.
- `ai/service.py` — `ai.<provider>.converse` spans (provider, model,
  tokens in/out, fallback flag) + metrics for bedrock /
  openai_compatible / anthropic incl. fallback path.
- `company_intelligence/orchestrator.py` — `research.job` span +
  per-agent `research.agent.<name>` spans + outcome metrics.
- `automation/service.py` — `workflow.execution` + `workflow.node.<type>`
  spans, node duration + execution outcome metrics.
- `commerce/service.py` — `@observed` on payment webhook, Razorpay
  verify, invoice share/sign + payment/webhook counters.
- `tasks.py` — Celery `task_prerun/postrun/failure/retry` signal metrics
  (duration + outcome; task IDs kept out of labels).
- `tracing.py` — `security_audit_log` now increments
  `insightpilots.security.events`.
- `telemetry.py` — richer resource attrs (namespace, instance id, env,
  version from APP_VERSION/GIT_SHA), health/ready/metrics excluded from
  HTTP tracing, idempotent FastAPI instrumentation.

### Frontend (`frontend/`)
- `instrumentation.ts` — Next.js server OTel via `@vercel/otel`
  (Node runtime only; `OTEL_SDK_DISABLED` honored).
- `lib/observability/rum.ts` — browser RUM: LCP/INP/CLS/FCP/TTFB via
  `web-vitals`, fetch timing/errors, unhandled rejections, route
  transitions, `trackAction()`; OTLP/HTTP JSON export; no form values,
  tokens, bodies, or query strings.
- `app/api/telemetry/route.ts` — same-origin ingestion: JSON-only,
  64KB cap, 100-span cap, per-IP rate limit (120/min), sensitive-key
  attribute filter, 2s upstream timeout, always-204 safe failure,
  no collector credentials in the bundle.
- `app/layout.tsx` — mounts `TelemetryProvider`.
- Deps: `@vercel/otel@1.13.0`, `web-vitals@4.2.4`.

### Collector / stack / dashboards
- `otel-collector-config.yaml` — memory_limiter, resource normalize,
  prometheus self-scrape, batch tuning.
- `observability/collector/config.yaml` — full pipeline: memory_limiter,
  resource normalize, health-span filter, attribute redaction
  (auth/cookie/db-statement/prompt/url keys), batch → Tempo (traces),
  Prometheus pull + remote-write (metrics), Loki OTLP (logs).
- `docker-compose.observability.yml` — otel-collector-full, Prometheus
  (15d/4GB retention), Tempo (72h), Loki (168h), Grafana :3001.
- `observability/prometheus|tempo|loki` configs.
- Grafana provisioning: 4 datasources (Prometheus, Tempo, Loki, Jaeger),
  6 dashboards (Platform Overview, API Performance, Celery & Jobs,
  AI & Agents, Integrations/Payments/Security, Browser RUM & Workflows),
  alert rules (API error rate, p95 latency, task failures, queue
  backlog, auth-failure spike) with runbook links.
- `docker-compose.yml` — frontend service now exports OTLP to
  `otel-collector:4318` as `insightpilots-web`.

### Docs (`docs/observability/`)
ARCHITECTURE.md, METRIC_CATALOG.md, TELEMETRY_COVERAGE.md,
OPERATIONS_RUNBOOK.md, VERIFICATION_REPORT.md (this file).

## Verification evidence

- `pytest tests/test_observability.py tests/test_telemetry.py` →
  **37 passed** (incl. planted-secret span redaction test).
- `tsc --noEmit` clean; `next build` clean (46 routes, `/api/telemetry`
  dynamic route present).
- `otelcol validate` on both collector configs → pass.
- `docker compose config` (base + observability override) → valid.
- Jaeger live: services `insightpilots-api`, `insightpilots-worker`,
  `insightpilots-scheduler`, `insightpilots-web` all reporting;
  API request spans (`GET /batches`, fastapi.*) visible.
- `/api/telemetry` POST → 204; invalid JSON → 400; GET → 405.
- Celery beat tasks running; worker task spans in Jaeger.

## Known limitations (honest)

- Business spans cover the highest-value boundaries (AI router, research
  pipeline, workflow engine, payments, security audit). Remaining
  modules rely on auto-instrumentation — see TELEMETRY_COVERAGE.md.
- Grafana/Prometheus/Tempo/Loki stack is provisioned and config-validated
  but NOT started in this session (image pulls ~1GB+); dashboards/alerts
  are unverified against live data — queries target real
  `insightpilots_*` metric names produced by the collector exporter.
- Queue wait-time vs execution-time split not yet implemented.
- WebRTC getStats, pg_stat_statements, node-exporter not deployed.
- Trace links for long-running async resumptions not yet implemented
  (correlation via task/execution spans instead).
- Browser RUM verified to compile and route exists; live span delivery
  to collector depends on `OTEL_EXPORTER_OTLP_ENDPOINT` being set for
  the frontend service (done in compose; host-run `next start` uses
  Jaeger directly on :4318).
