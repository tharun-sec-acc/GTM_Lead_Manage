# Solwer GTM — Modular AI-Powered Business Growth & Sales Intelligence Platform

Solwer GTM (formerly GTMProspecting) is a production-grade, multi-tenant SaaS platform that unifies the entire customer lifecycle into a single connected system: **discover potential customers, understand them with AI intelligence, contact them across multiple channels, manage pipelines, close deals with CPQ and e-signatures, deliver projects, collect payments, support customers, and retain accounts**.

The platform is engineered around the **Section 31 15-module role-aware workspace architecture**, multi-tenant query isolation (`organization_id`), same-origin reverse-proxy routing to eliminate CORS issues, and enterprise-grade asynchronous processing via Celery and Redis.

---

## 1. High-Level Architecture & Data Flow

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
1. **Tenant Context Enforcement**: Every authenticated request passes through [`TenantContext`](backend/app/auth/dependencies.py). The context verifies the user's membership and active organization (`organization_id`), ensuring all database queries strictly filter rows by `organization_id`.
2. **Persistent HttpOnly Authentication**: Sessions are managed using secure, encrypted `access_token` and `refresh_token` JWTs stored in `HttpOnly`, `SameSite=Lax` cookies, with automatic cookie rotation upon access token expiry.
3. **Same-Origin Reverse Proxy Architecture**: In production Docker deployment, the Next.js frontend uses relative URLs (`""`) for all API requests. Next.js reverse-proxy rewrites in [`next.config.mjs`](frontend/next.config.mjs) transparently proxy all API traffic directly to the backend (`http://api:8000`), completely eliminating CORS preflight errors, port mismatches, and cookie cross-domain drops.

---

## 2. The 15-Module Role-Aware Workspace Architecture

The workspace is organized into 15 unified modules matching the Section 31 blueprint. Permissions dynamically adapt to user roles (`rep`, `manager`, `admin`, `owner`):

```mermaid
flowchart LR
    M1["1. Home"] --> M2["2. Intelligence"]
    M2 --> M3["3. Prospecting"]
    M3 --> M4["4. CRM & Pipelines"]
    M4 --> M5["5. Voice & Telephony"]
    M5 --> M6["6. Engage & Outreach"]
    M6 --> M7["7. Marketing & Ads"]
    M7 --> M8["8. Website & Forms"]
    M8 --> M9["9. Calendar & Meetings"]
    M9 --> M10["10. Commerce & CPQ"]
    M10 --> M11["11. Customer 360"]
    M11 --> M12["12. Portals"]
    M12 --> M13["13. Project Delivery"]
    M13 --> M14["14. Automation"]
    M14 --> M15["15. Analytics & BI"]
```

| # | Workspace Module | Route | Architectural Purpose & Capabilities |
| :--- | :--- | :--- | :--- |
| **1** | **Home** | `/dashboard`, `/overview` | Executive KPI cards, real-time unread market intelligence alerts, prioritized daily tasks, and consolidated pipeline status. |
| **2** | **Intelligence** | `/intelligence`, `/market-intelligence` | Autonomous web crawling engine, AWS Bedrock Claude synthesis, tech-stack extraction, competitor mentions, and 62-source automotive industry signals. |
| **3** | **Prospecting** | `/#companies`, `/leads` | Apollo search & multi-provider contact enrichment, multi-sheet XLSX workbook import, email/phone verification, and duplicate resolution. |
| **4** | **CRM & Pipelines** | `/crm` | Customizable multi-pipelines, 5 default B2B stages (`Discovery`, `Demo`, `Proposal`, `Negotiation`, `Won/Lost`), opportunity aging, weighted forecast, and deal risk scoring. |
| **5** | **Voice & Telephony** | `/telephony` | Browser-based softphone, WebRTC audio capability token generation, inbound carrier routing, call recording, AI speech-to-text transcript, sentiment scoring, and disposition codes. |
| **6** | **Engage & Outreach** | `/followups`, `/inbox` | Customer-owned Gmail & Outlook OAuth integration, direct email sending from user mailbox, multi-step sequences, reply detection, and unified omnichannel team inbox. |
| **7** | **Marketing & Ads** | `/advertising`, `/campaigns` | Meta Ads & Google Ads connection reporting, ad spend, conversion upload, CPL metrics, and audience segment targeting. |
| **8** | **Website & Forms** | `/advertising`, `/public/forms` | Public honeypot-protected lead capture forms, GDPR consent tracking, dynamic UTM parameter capture (`utm_source`, `utm_medium`, `utm_campaign`), and automatic CRM lead creation. |
| **9** | **Calendar & Meetings** | `/meetings`, `/book/[slug]` | Calendly-like public scheduling links, Google Meet & Microsoft Teams conferencing, 10-minute hold reservation logic, and AI Minutes of Meeting (MoM) synthesis. |
| **10** | **Commerce & CPQ** | `/commerce` | Product & SKU catalogue, interactive CPQ quote builder, discount tiers, proposal generation, public client e-signature contract signing without login, multi-currency invoices, and Stripe/Razorpay webhook settlements. |
| **11** | **Customer 360** | `/customers` | Omnichannel support ticket queue with SLA breach timers, CSAT scoring, customer health radar (`healthy`, `at_risk`, `critical`), and onboarding milestone checklists. |
| **12** | **Portals** | `/portals`, `/customers/portal/[token]` | External client delivery portal (live deliverables, invoice receipts, support ticket submission), partner deal registration, and vendor compliance management. |
| **13** | **Project Delivery** | `/projects` | Won-deal project provisioning (`/projects/from-deal/{id}`), deliverable milestones, task checklist boards, team assignment, and budget tracking. |
| **14** | **Automation** | `/automation` | Visual workflow canvas, trigger execution (`lead.created`, `deal.won`, `ticket.created`), condition branching (`gte`, `lte`, `eq`, `contains`), delays, and manager approval gates. |
| **15** | **Analytics & BI** | `/analytics` | Real-time MRR, ARR, open pipeline value, weighted pipeline forecast, channel revenue attribution, and ticket SLA resolution metrics. |
| **—** | **Administration** | `/settings/*` | Multi-tenant organization profile, team member invitations with RBAC hierarchy, billing tiers (Free, Starter, Growth, Business, Enterprise), and OAuth integrations hub. |

---

Open a product’s **Research** page for [market and buyer suggestions](docs/product-market-suggestions.md) generated from its description and available public evidence.

## 3. Deep Dive: "The Way" & How Everything Works

### A. Authentication & Session Lifecycle
- **Registration & Tenant Provisioning**: When a user registers at `/register`, an `Organization` and a primary `owner` user account are atomically created in a single database transaction.
- **Persistent HttpOnly Cookies**: The authentication service sets two cookies:
  - `access_token` (Short-lived JWT, 2-hour expiry, `HttpOnly`, `SameSite=Lax`)
  - `refresh_token` (Long-lived JWT, 14-day expiry, `HttpOnly`, `SameSite=Lax`)
- **Silent Refresh & Token Rotation**: When the browser encounters an expired access token (`401 Unauthorized`), the client library calls `/auth/refresh` automatically to rotate the refresh token and re-issue a valid access token without interrupting the user.
- **Organization Switching**: Multi-organization users switch tenants via `/auth/switch-org/{id}`, which validates organization membership and re-signs the JWT with the new `org_id`.

### B. Voice Calling, Telephony & Softphone AI
- **WebRTC Device Capability Token**: Calling [`POST /telephony/token`](backend/app/telephony/routes.py) verifies tenant credentials and issues an authenticated WebRTC device token for the browser-based softphone.
- **Click-to-Call & Inbound Webhooks**:
  - Outbound dialing creates a `CallRecord` in `telephony_calls` with status `in_progress`.
  - Inbound carrier calls arrive via [`POST /telephony/webhooks/incoming`](backend/app/telephony/routes.py), automatically matching the caller ID to existing CRM `Lead` records and routing audio to the softphone.
- **Speech Intelligence & Sentiment Analysis**: When a call completes, audio recordings are archived, speech-to-text generates a conversational transcript, and sentiment is scored (`positive`, `neutral`, `negative`) with disposition codes (`connected_interested`, `left_voicemail`, `call_back_later`).

### C. Commerce, CPQ, Proposal E-Signature & Invoicing
- **CPQ Line-Item Calculations**: Quotes in [`commerce_quotes`](backend/app/commerce/models.py) calculate total pricing based on item quantities, unit prices, and discount percentages.
- **Public Proposal & Contract E-Signature**:
  - Reps generate formal proposals linked to quotes and deals.
  - External clients review proposals publicly without authentication via [`GET /commerce/public/proposals/{id}`](backend/app/commerce/routes.py).
  - External clients sign contracts electronically via [`POST /commerce/public/proposals/{id}/sign`](backend/app/commerce/routes.py). The system records signer name, signer email, client IP address, and UTC timestamp, transitioning the proposal to `signed` and the associated quote to `accepted`.
- **Payment Reconciliation Webhooks**: Incoming webhooks from Stripe and Razorpay arrive at [`POST /commerce/webhooks/{provider}`](backend/app/commerce/routes.py), automatically transitioning `Invoice.status = "paid"` and marking linked quotes as settled.

### D. Customer 360, Support Desk & Client Portals
- **Support Desk & SLA Timers**: Tickets are assigned priority levels (`low`, `medium`, `high`, `urgent`). If tickets exceed SLA resolution limits, warning alerts are flagged.
- **Customer Health Radar**: The health engine aggregates product usage, support volume, and payment behavior into an overall health score (0–100) and classification (`healthy`, `at_risk`, `critical`).
- **Client Portals**: External clients receive secure magic links (`/customers/portal/{token}`). Through their portal, clients can review project milestones, view invoices and receipts, and submit support tickets directly into the CRM via [`POST /customers/portal/{token}/tickets`](backend/app/customers/routes.py).

### E. Service Delivery & Won-Deal Project Provisioning
- **Automatic Deal-to-Project Handover**: When a sales deal is marked as won, clicking "Convert to Project" invokes [`POST /projects/from-deal/{id}`](backend/app/projects/routes.py), creating a delivery project populated with deliverables, milestones, and task checklists.

### F. Visual Workflow Automation Engine
- **Graph-Based Workflow Canvas**: Users build automation journeys in `/automation` containing trigger nodes, delay timers, condition evaluators, and multi-channel actions.
- **Condition Evaluator**: Evaluates attributes against comparators (`gte`, `lte`, `eq`, `contains`).
- **Human Approval Gates**: Workflows support mandatory approval blocks, holding execution until an authorized manager approves or rejects the step.

### G. Cross-Platform CRM Data Migration Wizard
- **Universal Import Engine**: Accessible via [`POST /crm/import-migration`](backend/app/crm/routes.py), this engine accepts exported CSV or JSON data from **HubSpot**, **Salesforce**, **Zoho**, or spreadsheets. It normalizes account names, company domains, email addresses, phone numbers, and deal amounts into GTM Leads, Contacts, and Opportunities.

---

## 4. Database Schema & Migration Sequence

The database schema is managed via Alembic migrations. All migrations are strictly additive and tenant-scoped:

```text
0001_initial (Core leads, products, campaigns, events)
  └── 0003_sales_tasks (Rep tasks & follow-up activities)
  └── 0004_google_oauth & 0005_google_booking_scope
  └── 0006_multisheet_import (Excel multi-worksheet support)
  └── 0007_apollo_contact_management & 0008_enrollment_contact_link
  └── 0009_microsoft_oauth (Microsoft 365 Entra OAuth)
  └── 0010_company_intelligence (Web crawler & Bedrock research reports)
  └── 0011_products & 0012_product_attribution & 0014_update_product_names
  └── 0015_unified_meetings & 0017_public_booking_system
  └── 0018_zoho_crm_integration (Two-way Zoho sync)
  └── 0019_saas_multi_tenant_auth (Users, organizations, members, sessions, audit logs)
  └── 0020_billing_foundation (Plans, subscriptions, usage meters)
  └── 0021_crm_pipeline_and_opportunities (Pipelines, stages, opportunities, CRM tasks)
  └── 0022_advertising_lead_capture (Meta & Google ads, capture forms, submissions)
  └── 0023_conversations (Omnichannel threads, WhatsApp/SMS/Email unified inbox)
  └── 0024_marketing_automation_and_journeys (Workflow graphs, execution steps, approval gates)
  └── 0025_commercials_support_ops (HEAD: Products, CPQ quotes, proposals, invoices,
                                   payment links, tickets, health records, onboarding,
                                   portal sessions, delivery projects, telephony calls)
```

---

## 5. Deployment & Operational Runbook

### Docker Compose Production Topology
The system runs via Docker Compose with 6 integrated services:

```yaml
services:
  db:         # PostgreSQL 17 database (persistent volume: postgres_data)
  redis:      # Redis 7 Alpine cache and task broker (persistent volume: redis_data)
  api:        # FastAPI backend running on port 8000
  frontend:   # Next.js 15 production web app running on port 3000
  worker:     # Celery worker process handling background enrichment, research, and outreach
  scheduler:  # Celery beat scheduler for cron jobs, inbox sync, and reminder timers
```

### Starting the platform

For local development, copy `.env.example` to `.env`, then run `docker compose up -d --build`. Use `docker compose ps` to check service status.

For a production deployment, prepare `.env` from `.env.production.example` and run `docker compose -f docker-compose.prod.yml up -d --build`. The application ports bind to loopback. Terminate HTTPS at a reverse proxy in front of the Next.js application and set the public URL, allowed origins, secure cookies, a unique JWT secret, and strong database credentials. Keep PostgreSQL, Redis, and the application ports on the private network.

Connect a workspace Gmail or Microsoft mailbox before enabling campaign email. If self-service registration is enabled, configure the transactional SMTP mailbox used for verification and password reset messages. Manual outreach enters the worker queue, and the email history updates after the provider accepts or rejects the message. Keep the sending flag off until a controlled staging send succeeds. Configure tenant Razorpay credentials for commerce and platform Razorpay credentials for SaaS billing. Bind the shared booking organizer to its workspace with `BOOKING_CALENDAR_ORGANIZATION_ID`. Validate enabled provider callbacks and booking links in staging.

Set `PUBLIC_BASE_URL` to the public HTTPS address before copying a website-form embed. Replace existing snippets from **Ads & Forms** with a fresh copy and test a submission from the actual website. Older slug-based links only work when the slug identifies a single form. New snippets identify the form by its ID and keep the submission in the correct workspace.

### Verification

The [Verify workflow](.github/workflows/verify.yml) installs the locked dependencies, checks fresh and upgraded PostgreSQL 17 databases, runs the backend and browser suites, and exercises Next.js, FastAPI, PostgreSQL, Redis, and Celery together.

For a local verification run, use Python 3.13, Node.js 22, PostgreSQL 17, Redis 7, and Tesseract with the relevant language packs. Point `DATABASE_URL` at a disposable database before applying migrations:

```bash
python3.13 -m venv .venv
. .venv/bin/activate
(cd backend && pip install -r requirements-dev.txt -c requirements.lock)
(cd backend && alembic upgrade head && alembic check && python -m pytest -q tests)
(cd frontend && npm ci && npx playwright install chromium && npm run typecheck && npm run build && npm test)
```

Compose applies migrations before starting the API. Follow the [deployment runbook](docs/deployment-runbook.md) and verify a backup and restore using staging data before changing a production database.

---

## 6. Security, Compliance & Governance

- Same-origin Next.js rewrites route UI API requests through one public origin.
- Tenant-owned records are scoped through their organization or owning parent. Regression tests cover cross-workspace access to leads, outreach, attachments, and booking records.
- **Role-Based Access Control (RBAC)**: Role hierarchy (`rep` = 20, `manager` = 40, `admin` = 60, `owner` = 80) enforced via `@require_role(...)` decorators on sensitive write and administrative routes.
- **Audit Trails**: Critical mutations (proposal signing, member invitations, plan modifications, deal stage transitions) record detailed audit log entries in the `audit_logs` table.
- **Consent & Privacy Compliance**: Form submissions require affirmative GDPR/privacy consent, and outbound messaging tracks channel-specific opt-ins and opt-outs.
