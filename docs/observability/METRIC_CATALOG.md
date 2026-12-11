# InsightPilots Metric Catalog

All custom metrics live in the `insightpilots.*` namespace
(`app/observability/metrics.py`). Auto-instrumentation additionally produces
the standard `http.server.*`, `db.client.*`, `messaging.*`, `rpc.*` families
from the OTel instrumentors.

Naming after the Prometheus exporter: dots → underscores, `_total` on
counters, `_seconds_bucket/_sum/_count` on duration histograms
(unit `s`), namespace prefix `insightpilots_`.

## HTTP / API

| Instrument | Type | Attributes (bounded) |
|---|---|---|
| `insightpilots.http.requests` | counter | route, method, status_class |
| `insightpilots.http.duration` | histogram (s) | route, method |
| `insightpilots.http.active_requests` | up-down counter | — |

## Celery / jobs

| Instrument | Type | Attributes |
|---|---|---|
| `insightpilots.celery.task.duration` | histogram (s) | task, outcome |
| `insightpilots.celery.task.outcomes` | counter | task, outcome |
| `insightpilots.celery.queue.depth` | observable gauge | — |

`task` = final task-name segment only (≤64 chars). Task IDs never appear.

## AI / agents

| Instrument | Type | Attributes |
|---|---|---|
| `insightpilots.ai.requests` | counter | provider, model, outcome |
| `insightpilots.ai.tokens` | counter | provider, model, outcome, direction |
| `insightpilots.ai.duration` | histogram (s) | provider, model, outcome |
| `insightpilots.agent.runs` | counter | outcome |
| `insightpilots.research.jobs` | counter | outcome |

## Providers / business

| Instrument | Type | Attributes |
|---|---|---|
| `insightpilots.provider.calls` | counter | provider, operation, outcome |
| `insightpilots.provider.duration` | histogram (s) | provider, operation |
| `insightpilots.provider.errors` | counter | provider, error_category |
| `insightpilots.workflow.executions` | counter | outcome |
| `insightpilots.workflow.node.duration` | histogram (s) | node_type, outcome |
| `insightpilots.payments.events` | counter | provider, outcome |
| `insightpilots.messages.dispatch` | counter | channel, outcome |
| `insightpilots.security.events` | counter | event_type, status |
| `insightpilots.booking.events` | counter | outcome |
| `insightpilots.ocr.documents` | counter | outcome |
| `insightpilots.webhooks.events` | counter | provider, outcome |

## Span attributes (business spans)

`module`, `operation`, `outcome` (`success|failure|cancelled|partial`),
`error_category` (bounded: timeout, rate_limited, auth_failed, not_found,
validation_error, network_error, cancelled, internal_error), plus
operation-specific bounded keys (e.g. `ai.provider.name`,
`ai.request.model`, `ai.usage.input_tokens`, `ai.usage.output_tokens`,
`workflow.node_type`, `workflow.final_status`, `research.agent`,
`research.outcome`).

## Cardinality rules (enforced)

Never used as metric labels or span attributes: user_id, org_id, tenant_id,
lead/company/invoice/execution IDs, trace IDs, raw URLs, emails, phones,
request bodies, prompts, completions, credentials, tokens, free-text
errors. Record-level investigation happens in traces/logs.

## Browser RUM (spans, not metrics)

`web.vital.lcp|inp|cls|fcp|ttfb` (attrs `web_vital.*`), `http.client`
(method, normalized route, status), `browser.navigation`, `browser.error`,
`browser.unhandled_rejection`, `ui.action.<name>`.
