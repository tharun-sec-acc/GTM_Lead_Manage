# Telemetry Coverage Registry

Generated from `backend/app/observability/coverage.py` — the code-level
source of truth. Statuses: **instrumented** (dedicated business
spans/metrics), **auto** (library auto-instrumentation only),
**planned** (identified, not yet done).

## Platform

| Area | Status | Mechanism |
|---|---|---|
| api.http | auto | FastAPIInstrumentor (health/ready/metrics excluded) |
| api.middleware | auto | FastAPIInstrumentor + tracing.py correlation |
| db.postgres | auto | SQLAlchemyInstrumentor |
| cache.redis | auto | RedisInstrumentor |
| celery.tasks | auto | CeleryInstrumentor (traces across chains/groups) |
| celery.metrics | instrumented | task duration/outcome signals |
| httpx.outbound | auto | HTTPXClientInstrumentor |
| structured_logs | instrumented | LoggingInstrumentor + SecurityTraceLogFilter |

## AI

| Area | Status | Mechanism |
|---|---|---|
| ai.router | instrumented | `ai.<provider>.converse` spans + ai.* metrics (all providers: bedrock, openai_compatible, anthropic, incl. fallback) |
| ai.agents | instrumented | `research.agent.<name>` spans per pipeline agent |
| ai.bedrock | instrumented | via ai.router + httpx auto spans |

## Business modules

| Module | Status | Notes |
|---|---|---|
| company_intelligence | instrumented | `research.job` + per-agent spans, job outcome metrics |
| automation.workflows | instrumented | `workflow.execution` + `workflow.node.<type>` spans, node/execution metrics |
| commerce.payments | instrumented | `commerce.verify_payment`, `payment_webhook`, `share_invoice`, `sign_invoice` spans + payment/webhook metrics |
| auth.security | instrumented | `security_audit_log` + `insightpilots.security.events` counter |
| crm | auto | HTTP + DB spans; business outcome metrics planned |
| market_intelligence | auto | Celery task spans; source-freshness metrics planned |
| prospecting | auto | HTTP + provider httpx spans |
| email.sequences / mailbox | auto | Celery task spans |
| omnichannel / telephony / advertising | auto | HTTP + provider spans |
| booking.meetings | auto | HTTP + Celery spans; booking metric defined |
| ocr.documents | auto | HTTP spans; ocr metric defined |
| projects / support / portals / renewals / analytics / admin | auto | HTTP + DB spans |

## Frontend

| Area | Status | Mechanism |
|---|---|---|
| frontend.next_server | instrumented | `instrumentation.ts` + `@vercel/otel` (Node runtime) |
| frontend.browser_rum | instrumented | `lib/observability/rum.ts` (vitals, fetch, errors, nav, actions) |
| frontend.telemetry_ingest | instrumented | `app/api/telemetry/route.ts` (validated, rate-limited, proxied to collector) |

## Known gaps (honest list)

- Business spans exist for the highest-value boundaries (AI router,
  research pipeline, workflow engine, payments, security audit). Other
  modules rely on auto-instrumentation; adding `business_span` /
  `@observed` at their service entry points is mechanical follow-up.
- Queue *waiting* time vs execution time: CeleryInstrumentor produces task
  spans; explicit queue-wait histogram not yet split out.
- WebRTC getStats (telephony) not collected — requires client-side work.
- pg_stat_statements / Postgres exporter, Redis exporter, node-exporter:
  infrastructure receivers documented but not deployed in the dev
  compose; add in production profile.
- Trace links for long-running async resumptions (approval gates, delays)
  are represented by separate task/execution spans sharing correlation
  metadata, not OTel span links yet.
