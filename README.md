# InsightPilots — Modular AI-Powered Business Growth & Sales Intelligence Platform

InsightPilots (formerly Solwer GTM / GTMProspecting / RevOS — same codebase) is a production-grade, multi-tenant SaaS platform that unifies the entire customer lifecycle into a single connected system: **discover potential customers, understand them with AI intelligence, contact them across multiple channels, manage pipelines, close deals with CPQ and e-signatures, deliver projects, collect payments, support customers, and retain accounts**.

The platform is engineered around a **15-module role-aware workspace**, multi-tenant query isolation (`organization_id`), same-origin reverse-proxy routing to eliminate CORS issues, and enterprise-grade asynchronous processing via Celery and Redis.

This file is the single source of truth for the repository: architecture, feature inventory, module status, known defects, and verification steps. All previous report/changelog/session documents have been consolidated here.

---

## 1. Repository Layout

```text
GTM_Lead_Manage/
├── backend/                  # FastAPI application (Python 3.13)
│   ├── app/                  # ~45 feature modules (see §3)
│   ├── migrations/           # Alembic migrations (0001 → 0045+)
│   ├── tests/                # pytest suite (~64 files, 500+ tests)
│   ├── requirements.txt      # runtime deps
│   ├── requirements-dev.txt  # test deps
│   └── requirements.lock     # pinned versions
├── frontend/                 # Next.js 15 App Router (React 19, TypeScript)
│   ├── app/                  # 53 page routes + /api/health
│   ├── components/           # shared workspace components
│   ├── lib/                  # client helpers, types
│   └── tests/                # Playwright e2e specs
├── scripts/                  # db_backup.sh, db_restore.sh, smoke tests
├── docker-compose.yml        # local stack (db, redis, api, frontend, worker, scheduler)
├── docker-compose.prod.yml   # production stack
├── .github/workflows/        # CI verify pipeline
├── .env.example              # local env template
└── .env.production.example   # production env template
```

---

## 2. High-Level Architecture & Data Flow

```mermaid
flowchart TD
    subgraph ClientLayer ["Client & External Users"]
        Browser["Authenticated Web App (Next.js 15)"]
        Prospect["External Client (Public Booking & Portal)"]
        Signer["Proposal E-Signer (Public Contract Portal)"]
        WebhookProviders["Stripe / Razorpay / Twilio / Meta Webhooks"]
    end

    subgraph ReverseProxy ["Next.js Same-Origin Reverse Proxy (:3000)"]
        NextRewrites["Next.js Proxy Rewrites (Zero-CORS Routing)"]
    end

    subgraph BackendLayer ["Application Core (FastAPI :8000)"]
        AuthMiddleware["Tenant & Auth Context (HttpOnly JWT Cookies)"]
        CRMRoutes["CRM & Pipelines"]
        CommerceRoutes["Commerce, CPQ & Billing"]
        TelephonyRoutes["WebRTC Voice & Softphone"]
        SupportRoutes["Customer 360 & Portals"]
        AutomationRoutes["Visual Journeys & Workflow Engine"]
        AnalyticsRoutes["Executive Revenue BI"]
    end

    subgraph StorageLayer ["Persistence & Message Broker"]
        Postgres[("PostgreSQL 17 (Multi-Tenant Scoped)")]
        Redis[("Redis 7 (Task Queue & Cache)")]
    end

    subgraph AsyncLayer ["Background Workers"]
        Worker["Celery Worker (Apollo, Research, Email, Automation)"]
        Scheduler["Celery Beat (Inbox Sync, Reminders, SLA Monitors)"]
    end

    Browser -->|Relative URLs| NextRewrites
    NextRewrites -->|Internal Proxy| AuthMiddleware
    Prospect -->|Public Endpoints| NextRewrites
    Signer -->|Public Endpoints| NextRewrites
    WebhookProviders -->|Direct / Inbound| AuthMiddleware

    AuthMiddleware --> CRMRoutes
    AuthMiddleware --> CommerceRoutes
    AuthMiddleware --> TelephonyRoutes
    AuthMiddleware --> SupportRoutes
    AuthMiddleware --> AutomationRoutes
    AuthMiddleware --> AnalyticsRoutes

    BackendLayer --> Postgres
    BackendLayer --> Redis
    Redis --> Worker
    Redis --> Scheduler
    Worker --> Postgres
```

### Multi-Tenant Architecture & Data Isolation

1. **Tenant Context Enforcement**: Every authenticated request passes through `TenantContext` (`backend/app/auth/dependencies.py`). The context verifies the user's membership and active organization (`organization_id`); all database queries strictly filter by `organization_id`.
2. **Cross-Tenant Opacity**: Cross-tenant lookups return `404 Not Found` (not `403`) to prevent object-existence enumeration. Covered by `tests/test_tenant_security_isolation.py`.
3. **Persistent HttpOnly Authentication**: `access_token` (2h) and `refresh_token` (14d) JWTs in `HttpOnly`, `SameSite=Lax` cookies with silent rotation via `/auth/refresh`. Multi-org users switch tenants via `/auth/switch-org/{id}`.
4. **Same-Origin Reverse Proxy**: In production the Next.js frontend uses relative URLs; `next.config.mjs` rewrites proxy all API traffic to `http://api:8000`, eliminating CORS preflight errors, port mismatches, and cookie cross-domain drops.

---

## 3. The 15-Module Role-Aware Workspace

Permissions adapt to roles (`rep` = 20, `manager` = 40, `admin` = 60, `owner` = 80) enforced via `@require_role(...)`.

| # | Module | Route | Capabilities |
| :- | :--- | :--- | :--- |
| 1 | **Home** | `/dashboard`, `/overview` | KPI cards, unread intelligence alerts, daily tasks, pipeline status, import & company workbench |
| 2 | **Intelligence** | `/intelligence`, `/market-intelligence` | Autonomous web crawling, AWS Bedrock Claude synthesis, tech-stack extraction, competitor mentions, 62-source automotive signals, market webhooks |
| 3 | **Prospecting** | `/prospecting`, `/leads/[id]` | Apollo search & multi-provider enrichment, multi-sheet XLSX import, email/phone verification, Lead 360 dossier (timeline, campaigns, replies, meetings, finances) |
| 4 | **CRM & Pipelines** | `/crm` | Custom pipelines, 5 default B2B stages, opportunity aging, weighted forecast, deal-risk scoring, industry templates, HubSpot/Salesforce/Zoho import wizard, two-way Zoho sync |
| 5 | **Voice & Telephony** | `/telephony`, `/call/[id]` | WebRTC softphone, carrier inbound routing, call recording, AI transcript + sentiment, disposition codes, Sarvam voice-agent tools, public WebCall text demo |
| 6 | **Engage & Outreach** | `/followups`, `/omnichannel`, `/inbox` | Gmail/Microsoft OAuth mailboxes, 1:1 & bulk outreach, multi-step sequences, draft/sequence approvals, attachments, reply classification, unified omnichannel inbox (WhatsApp/SMS/email/chat) |
| 7 | **Marketing & Ads** | `/advertising`, `/campaigns` | Meta & Google Ads connections, spend/CPL metrics, conversion upload, audience targeting, first-touch campaign attribution |
| 8 | **Website & Forms** | `/advertising`, `/p/[slug]` | Public honeypot-protected lead forms, GDPR consent, UTM capture, automatic CRM lead creation, embeddable snippets |
| 9 | **Calendar & Meetings** | `/meetings`, `/book/[slug]` | Public scheduling links, Google Meet & Teams conferencing, hold reservations, AI Minutes-of-Meeting, artifact sync |
| 10 | **Commerce & CPQ** | `/commerce`, `/deal-rooms`, `/invoice/[token]` | Product/SKU catalog, CPQ quote builder, discount tiers, proposals, public e-signature, invoices with **shareable sign-and-download links** (`POST /commerce/invoices/{id}/share` → `/invoice/{token}` public page: view, typed-name consent signature with SHA-256 document hash + IP/timestamp audit, PDF download, pay link), multi-currency invoices, Stripe/Razorpay settlement webhooks, digital buyer rooms |
| 11 | **Customer 360** | `/customers` | Support tickets with SLA timers, CSAT, health radar (`healthy`/`at_risk`/`critical`), onboarding checklists, omnichannel history |
| 12 | **Portals** | `/portals` | Token-based client portal (deliverables, invoices, ticket submission), partner deal registration, vendor compliance |
| 13 | **Project Delivery** | `/projects` | Won-deal → project provisioning, milestones, task boards, assignments, comments, budget tracking |
| 14 | **Automation** | `/automation`, `/studio` | Visual workflow canvas, triggers (`lead.created`, `deal.won`, …), condition branching, delays, approval gates, PulseFlow typed engine, block-based email/WhatsApp templates, bot flows, conversation emulator |
| 15 | **Analytics & BI** | `/analytics` | MRR/ARR, open & weighted pipeline, channel revenue attribution (first/last/linear/position/time-decay), funnel drops, SLA metrics |
| — | **Administration** | `/settings/*` | Org profile, team invites & RBAC, granular privilege matrix, billing tiers, OAuth/integration hub, platform health & ops telemetry |

### Additional backend capabilities

- **Company Intelligence** (`app/company_intelligence`): background research jobs, source discovery, cited fact extraction, 17-agent runs, report versioning, budgets, cancellation/retry.
- **Market Intelligence & Signals** (`app/market_intelligence`, `app/signals`): source registry, article intake/crawling, opportunity review, watchlists, alerts, tenant-scoped webhooks.
- **Customer Data Platform** (`app/events`): append-only `customer_events` store, batch ingestion, idempotency keys, dynamic boolean segment trees, event debugger.
- **Email Infrastructure** (`app/mailbox`, `app/email_provider`, `app/deliverability`, `app/mail_suppressions`, `app/public_tracking`, `app/reply_sync`): Gmail/Graph/SMTP-SES providers, suppression lists, rate caps & daily budgets, unsubscribe injection, click tracking, reply categorization.
- **Compliance & Privacy** (`app/compliance`): GDPR/CCPA DSAR export & erasure, tokenized preference center, consent tracking.
- **Billing** (`app/billing`): plans, subscriptions, usage meters, platform Razorpay upgrades; tenant commerce uses tenant Razorpay credentials.
- **Developer Platform** (`app/developer`): tenant-scoped API keys with scopes, usage metering.
- **OCR** (`app/ocr`): Tesseract/pdfplumber invoice extraction (GSTIN, PAN, dates, amounts), human review gate, cumulative financial aggregation, SME ledger PDF export.
- **Renewals** (`app/renewals`): contract records, renewal windows, risk fields, QBR generation.
- **Search & AI** (`app/search`, `app/ai`, `app/agents`): global command-palette search, provider-aware LLM router (Bedrock / Anthropic / OpenAI-compatible with tenant BYO credentials), ICP scoring, agent run audit logs.

---

## 4. Feature Status Ledger

All modules below are implemented, tenant-scoped, and covered by the automated suite. Status reflects verified code + tests, not aspirational claims.

| Domain | Status | Notes |
| :--- | :---: | :--- |
| Identity, auth, RBAC, org switching | ✅ Implemented | JWT cookies, verification, password reset, invites, audit logs |
| CRM core (companies, contacts, pipelines, opportunities) | ✅ Implemented | 6-stage pipelines, weighted forecast, deal risk AI |
| Unified Customer 360 + tickets + portals | ✅ Implemented | SLA timers, health radar, magic-link portals |
| Voice & telephony | ✅ Implemented | WebRTC softphone, recording/transcript/sentiment |
| Commerce, CPQ, proposals, e-sign, invoicing | ✅ Implemented | Public signing w/ IP+timestamp audit; internal audit trail is **not** a legal e-signature (see §7) |
| Project delivery from won deals | ✅ Implemented | `/projects/from-deal/{id}` handoff |
| Marketing automation journeys | ✅ Implemented | Triggers, conditions, delays, approval gates, SSRF-guarded HTTP nodes |
| Advertising capture & attribution | ✅ Implemented | Meta/Google ads, forms, UTM, CPL |
| Sales engagement & follow-ups | ✅ Implemented | Mailbox-scoped sends, sequences, click tracking, reply sync |
| Meetings & public booking | ✅ Implemented | Google/Teams links, holds, AI MoM |
| Company & market intelligence | ✅ Implemented | Bedrock-grounded research, cited evidence |
| Zoho two-way sync | ✅ Implemented | OAuth, field mapping, schedules, conflict resolution |
| Executive BI & analytics | ✅ Implemented | MRR, forecast, attribution models |
| Platform telemetry | ✅ Implemented | Health probes, queue depth, request tracing |
| Event CDP & segmentation | ✅ Implemented | Idempotent ingestion, behavioral segments |
| Deliverability & DNS health | ✅ Implemented | SPF/DKIM/DMARC generation + verification |
| Email template engine | ✅ Implemented | Block schema, merge tags, spam analysis, grounded AI polish |
| AI revenue agents & ICP | ✅ Implemented | 4 agent roles, confidence + token audit trail |
| Revenue attribution & lifecycle | ✅ Implemented | 5 attribution models, closed-won linkage |
| Privacy, DSAR & preference center | ✅ Implemented | Export, erasure, granular opt-outs |

---

## 5. How Core Flows Work

### A. Authentication & Sessions
- Registration atomically creates `Organization` + `owner` user. Cookies: `access_token` (2h) / `refresh_token` (14d), `HttpOnly`, `SameSite=Lax`. Expired access tokens trigger silent `/auth/refresh` rotation. `auth_allow_anonymous_fallback` hard-returns `False` in production.

### B. Voice & Softphone
- `POST /telephony/token` issues WebRTC device tokens. Inbound carrier webhooks match caller ID to CRM leads and route to the softphone. On completion: recording archive → speech-to-text transcript → sentiment + disposition.

### C. Commerce, E-Sign & Payments
- Quotes compute line-item pricing with discounts. Public proposal review at `GET /commerce/public/proposals/{id}`; external signing via `POST .../sign` records signer name/email, client IP, UTC timestamp → proposal `signed`, quote `accepted`. Stripe/Razorpay webhooks at `POST /commerce/webhooks/{provider}` mark invoices paid. Razorpay verification checks provider order, payment id, tenant/invoice refs, currency, amount, capture status — browser success claims cannot settle invoices.
- **Invoice sharing & acceptance**: `POST /commerce/invoices/{id}/share` mints a unique `share_token`; the public page `/invoice/{token}` (API: `/commerce/public/invoices/{token}`) lets the customer view the invoice, sign via typed-name + explicit consent (records name, email, UTC timestamp, IP, and a SHA-256 hash of the canonical invoice content), download the PDF (`/commerce/public/invoices/{token}/pdf`, ReportLab-rendered with signature block), and pay via an active payment link. Every share/view/sign/download is appended to `commerce_invoice_document_events`. Staff can also download via `GET /commerce/invoices/{id}/pdf`. Note: typed-name consent is an audit trail, not a certified e-signature (D-06).

### D. Customer 360, Support & Portals
- Tickets carry priorities and SLA timers; health engine scores 0–100 into `healthy`/`at_risk`/`critical`. Clients use magic links (`/customers/portal/{token}`) for milestones, invoices/receipts, and ticket submission.

### E. Automation Engine
- Graph canvas with trigger nodes, delay timers, condition evaluators (`gte`, `lte`, `eq`, `contains`), multi-channel actions, and mandatory human approval gates. `http_request` actions are SSRF-guarded: scheme allowlist + DNS-resolution checks via `validate_safe_url`, method allowlist, no redirect following, bounded timeout, explicit headers only (no ambient credential forwarding).

### F. Data Migration
- `POST /crm/import-migration` normalizes HubSpot/Salesforce/Zoho/spreadsheet exports into Leads, Contacts, Opportunities.

### G. Product Workspaces & Research
- One company can be associated with several products; each product workspace has its own contacts, campaigns, templates, research, meetings, analytics. Product-first research generates market/buyer suggestions with public evidence. `POST /products/{id}/leads/{id}/opportunity` runs Bedrock analysis over reviewed research facts and always creates `draft` opportunities (never auto-approved). Research fact overrides are append-only.

---

## 6. Database & Migrations

Alembic-managed, strictly additive, tenant-scoped. Chain: `0001` → `0046_invoice_digital_signing` (head), plus hash-revision files (`08704140955b`, `90a32bdfdc2e`, `a23dfc0ad970`). Notable milestones:

- `0019` SaaS multi-tenant auth · `0020` billing · `0021` CRM pipelines · `0023` conversations · `0024` automation journeys · `0025` commercials/support/ops · `0027` next-gen CRM tables · `0036`–`0037` attachment/reply ownership & mail suppressions · `0038` product market suggestions · `0039` reply ownership repair · `0040` support/CS/BI/universal-AI tables · `0041` admin/prospecting/signals/CRM expansion · `0042` landing pages · `0043` market webhook tenant scope · `0044` developer API keys · `0045` API key usage metering.

Migration `0044`'s `down_revision` must reference revision id `'0043'` (not the filename slug) — verified fixed 2026-12-11.

---

## 7. Known Limitations & Open Risks

Verified during the 2026-12-10/11 audit. Severity: H=high, M=medium, L=low.

| ID | Sev | Area | Status |
| :- | :- | :--- | :--- |
| D-01 | H | Security | ✅ CLOSED — anonymous fallback hard-disabled in production + startup warning |
| D-09 | H | Security | ✅ CLOSED — market webhook subscriptions tenant-scoped (migration 0043) |
| D-02 | H | Integrations | ✅ VERIFIED — Studio labels reflect real Meta review status (`submit-meta`/`refresh-meta`); simulated approvals shown as drafts |
| D-03 | M | Billing | ⚠️ OPEN — multi-currency price books & minor-unit consistency need verification before claiming international billing |
| D-04 | M | Automation | ✅ CLOSED — SSRF guard confirmed on workflow HTTP nodes |
| D-05 | M | Telephony | ⛔ BLOCKED — no verified PSTN credentials; international calling/E2E encryption not claimable |
| D-06 | M | E-sign | ⚠️ OPEN — proposal/invoice signature capture is an internal audit trail (typed-name consent + SHA-256 doc hash + IP/timestamp), not a legally certified e-signature; external provider adapter (e.g. DocuSign/Adobe Sign) required for legal weight |
| D-07 | L | Landing | ✅ BY DESIGN — fixed field set (name/email/phone/company/message) for v1 |
| D-08 | L | Docs | ✅ CLOSED — all reports consolidated into this file |

**Live-integration caveats** (verify with real provider credentials before launch claims):

- Campaign email requires a workspace Gmail/Microsoft connection; verification/reset mail uses configured transactional SMTP. Keep send flags off until a controlled staging send succeeds.
- Live checkout uses configured Razorpay credentials (tenant + platform scopes are separate). Simulated payment paths are dev-only.
- The shared booking organizer binds to one workspace via `BOOKING_CALENDAR_ORGANIZATION_ID`.
- The public WebCall is a labeled text demo (mic off). Browser-to-browser audio and carrier calls need working provider connections before audio/NAT/reconnect testing.
- Aadhaar OTP controls simulate verification. WhatsApp template submission/refresh reflects real Meta status only.
- The legacy market-intelligence feed is platform-shared; keep it out of tenant launch claims until source/watchlist/webhook isolation is fully wired (account signals workspace is already tenant-scoped).
- Open/click tracking is approximate (mail clients auto-load or block images).
- OCR uploads enter review before affecting lead financials; unreadable documents stay in review.

---

## 8. Verification & Quality Status

As of 2026-12-11:

- **Backend**: `pytest tests` — **518 tests, all passing** (previously 12 failures, all resolved — see §9).
- **Frontend**: `npm run typecheck` clean; `npm run build` compiles all **45 routes** successfully.
- **Migrations**: `alembic upgrade head` + `alembic check` clean on fresh PostgreSQL 17.
- **CI**: `.github/workflows/verify.yml` installs locked deps, checks fresh + upgraded Postgres 17, runs backend and browser suites, and exercises the full stack.

### Local verification runbook

Requires Python 3.13, Node.js 22, PostgreSQL 17, Redis 7, and **Tesseract OCR** (with `eng` + `hin` language data) for the OCR suite.

```bash
python3.13 -m venv .venv
. .venv/bin/activate
(cd backend && pip install -r requirements-dev.txt -c requirements.lock)
(cd backend && alembic upgrade head && alembic check && python -m pytest -q tests)
(cd frontend && npm ci && npx playwright install chromium && npm run typecheck && npm run build && npm test)
```

On Windows, install Tesseract (e.g. UB-Mannheim build) and ensure `tesseract.exe` is on `PATH` before running the OCR tests. Missing optional deps (`pillow`, `pytesseract`, `pdfplumber`, `reportlab`) are declared in `requirements.txt`/`requirements.lock` — install the locked set rather than individual packages.

`backend/backend_smoke_test.py`, `scripts/full_stack_smoke.py`, and `e2e-sweep.py` provide additional smoke coverage; `scripts/db_backup.sh` / `db_restore.sh` cover backup/restore.

---

## 9. Bugs Resolved in the 2026-12-11 Hardening Pass

| Defect | Root cause | Fix |
| :--- | :--- | :--- |
| Alembic `KeyError: 0043_market_webhook_subscription_tenant_scope` | `0044_developer_api_keys.down_revision` referenced the filename slug; revision id is `'0043'` | Corrected `down_revision` to `'0043'` |
| 4 company-intelligence test failures (`partial` status, missing facts) | Tests patched `bedrock.converse_json`, but all intelligence modules call `app.ai.service.converse_json` | Repointed monkeypatches to `app.ai.service.converse_json` |
| 3 product-research 502s | Same stale patch — `product_research.py` calls `ai.converse_json` | Repointed fixture patch to `app.ai.service.converse_json` |
| OCR suite failures (`KeyError: gstin/is_overdue`, 422 approvals, 500 PDF export)largely environmental: `pillow`, `pytesseract`, `pdfplumber`, `reportlab` missing from venv; Tesseract binary absent; test font fallback produced ~10px bitmap text | Installed locked deps; installed portable Tesseract 5.4 (`eng`+`hin`); test image helper now prefers LiberationSans/Arial TTF at 28px |

Earlier QA cycles (kept for traceability): Next.js `/leads/:path*` rewrite shadowing lead detail pages; `JSON.parse` crashes on empty proxy responses; `attachments.map` on non-array payloads; sidebar/mobile overflow; invisible modal secondary buttons; double step numbering; CSS build syntax error; Pydantic V2 `model_config` migration; Alembic autogenerate drift on next-gen CRM tables — **all verified resolved**.

---

## 10. Deployment & Operations

### Docker Compose topology (7 services)

`db` (PostgreSQL 17) · `redis` (Redis 7 Alpine) · `api` (FastAPI :8000) · `frontend` (Next.js :3000) · `worker` (Celery) · `scheduler` (Celery Beat) · `jaeger` (OpenTelemetry all-in-one :16686 UI / :4317 gRPC / :4318 HTTP). Compose applies migrations before starting the API.

```bash
cp .env.example .env
docker compose up -d --build        # local
docker compose -f docker-compose.prod.yml up -d --build   # production
```

Production: prepare `.env` from `.env.production.example`; terminate HTTPS at a reverse proxy; bind app ports to loopback; set `PUBLIC_BASE_URL`, allowed origins, secure cookies, unique JWT secret, strong DB credentials. Keep Postgres/Redis private.

Key env groups: auth/JWT, database, Redis/Celery, AWS Bedrock (or tenant BYO provider keys), Gmail/Microsoft OAuth, Razorpay (tenant + platform), Meta/Google Ads, WhatsApp Business, telephony carrier, `BOOKING_CALENDAR_ORGANIZATION_ID`, `PUBLIC_BASE_URL`, transactional SMTP.

Before production DB changes, verify a backup/restore using staging data (`scripts/db_backup.sh`, `scripts/db_restore.sh`).

### Observability — OpenTelemetry

`app/telemetry.py` wires the official OTel Python SDK into the API, Celery workers and Beat:

- **Traces** — FastAPI requests, SQLAlchemy queries, outbound httpx calls, Redis ops, and Celery tasks (with `traceparent` propagation across the broker).
- **Metrics** — SDK + instrumented runtime metrics via periodic OTLP export.
- **Logs** — stdlib logs are bridged into OTel log records; every record also carries the app's `trace_id`/`request_id`/`org_id` plus the active OTel `otel_trace`/`otel_span` IDs, so logs correlate to traces in any OTel backend.
- **Audit trail** — `security_audit_log` entries already embed `trace_id`; they now also land in the OTel log stream.

Enable per process with `OTEL_ENABLED=true` or by setting `OTEL_EXPORTER_OTLP_ENDPOINT` (e.g. `http://jaeger:4318`); `OTEL_SDK_DISABLED=true` always wins. `OTEL_SERVICE_NAME` distinguishes `insightpilots-api` / `-worker` / `-scheduler`. Compose enables it by default and ships Jaeger — UI at `http://localhost:16686`. For non-Jaeger backends (Tempo, Honeycomb, Datadog, Grafana Cloud) point `OTEL_EXPORTER_OTLP_ENDPOINT` at their OTLP/HTTP intake. Disabled by default in tests/dev so nothing changes unless opted in.

---

## 11. Security & Governance

- Same-origin Next.js rewrites give the UI a single public origin; direct backend exposure is unnecessary.
- Tenant-owned records scoped via `organization_id`; regression tests cover cross-workspace access.
- RBAC hierarchy enforced on sensitive writes; critical mutations (proposal signing, invites, plan changes, stage transitions) write `audit_logs` entries.
- Outbound messaging honors suppression lists, unsubscribe links, channel opt-ins/outs; GDPR consent required on form submissions.
- Automation HTTP nodes: SSRF-guarded (scheme + DNS checks, no redirects, method allowlist, bounded timeout).
- Research/LLM calls route through `app.ai.service` honoring tenant BYO credentials; inference-profile use requires explicit confirmation in the UI.
- API keys are tenant-scoped, hashed, expirable, revocable, scope-limited, and metered.

---

## 12. Design System

Warm cream background `#faf8f5`, white cards `#ffffff`, borders `#eae6df`, obsidian primary buttons `#0f172a`, indigo accents `#4f46e5`/`#6366f1`. Sidebar is full-height scrollable with an active 3px indigo indicator; secondary/modal buttons use high-contrast slate `#334155` on white — no white-on-white clipping. Mobile viewports (390px) have no horizontal overflow; data tables scroll within wrappers.
