# GTM Lead Manager repository guide

This guide describes the repository as reviewed on December 7, 2026. The README calls the product Solwer GTM, and parts of the interface and older documentation use InsightPilots or RevOS. These names refer to the same codebase.

## What this application does and why it is useful

GTM Lead Manager is a workspace for B2B sales, marketing, commercial operations, and customer success. Teams can import accounts, research companies, find contacts, approve outreach, manage opportunities, quote and invoice buyers, and follow through on delivery, support, and renewals.

The practical benefit is continuity. A sales rep starts with a company record. Research, conversations, meetings, and commercial activity build on that record so the next person has context. Teams can associate one company with several products and track the sales activity for each product separately. Each organization has its own workspace, memberships, and integration settings.

### A typical journey

1. Upload a multi-sheet Excel workbook, preview its sheets, and map its columns. A background worker processes the import and records row outcomes.
2. Associate a company with a product, review its Lead 360 history, find contacts, and start company research.
3. Select research evidence, review a personalized draft, and approve it. The worker sends from the workspace mailbox and records the outcome. Replies and opt-outs can pause follow-ups.
4. Schedule a discovery meeting, track the opportunity in the CRM pipeline, and prepare a quote or proposal.
5. After a win, hand the deal to delivery through a project, assign milestones, and track support and renewals.

## Feature inventory

| Area | What the repository contains | Why it is useful |
| --- | --- | --- |
| Accounts and workspace administration | Registration, sign-in, email verification, password reset, invitations, profile editing, organization switching, team memberships, roles, and a granular privilege matrix. Settings manage OAuth connections and workspace integration credentials. [Auth](backend/app/auth) · [Tenant integrations](backend/app/tenant_integrations) | Lets teams share a workspace while controlling access by organization and role. |
| Dashboard and overview | Import and company workbench, account filters and search, workspace counts, executive overview, quick actions, and product rollups. [Dashboard](frontend/app/dashboard/page.tsx) · [Overview](frontend/app/overview/page.tsx) | Gives reps and managers a starting point for the day’s work. |
| Spreadsheet imports and contacts | Multi-sheet XLSX upload, previews, column mapping, worker processing with retry, row-level import outcomes, duplicate handling, domain confirmation, Apollo contact search and enrichment, and manual contact editing. [Imports](backend/app/imports.py) · [Lead and contact API](backend/app/main.py) | Turns spreadsheets into searchable CRM records and gives users a review step before enrichment. |
| Prospecting and Lead 360 | Google Maps and Apollo search, prospect import, lead and contact details, account timeline, campaigns, replies, meetings, bookings, and financial information where available. [Prospecting](backend/app/prospecting) · [Lead 360](docs/lead-360-profile.md) | Brings account context together before someone contacts the buyer. |
| Product workspaces | Product catalog, profiles and supporting documents, company associations, product-specific contacts, campaigns, templates, imports, research, meetings, and analytics. Product-first research suggests markets and buyers with public evidence. [Market suggestions](docs/product-market-suggestions.md) · [Product API](backend/app/products.py) · [Product workspace](frontend/components/product-workspace.tsx) | Lets the same account be evaluated and pursued for several products. |
| Company intelligence | Background research jobs, domain and source discovery, website and document collection, optional browser rendering, fact extraction, citations, financial and product-fit analysis, report synthesis, progress, cancellation, and retry. Configured AI features use AWS Bedrock. [Company intelligence](backend/app/company_intelligence) | Produces research that a rep can verify and use in decisions or outreach. |
| Market intelligence and signals | Source registry, article intake and crawling, event classification, company resolution, product matching, opportunity review, watchlists, alerts, market webhooks, and evidence-linked CRM follow-ups. [Market intelligence](backend/app/market_intelligence) · [Signals](backend/app/signals) | Helps teams notice industry and account changes worth following up on. |
| Email outreach and follow-ups | Connected Gmail and Microsoft mailboxes, direct and bulk outreach, campaign enrollments, multi-step sequences, draft and sequence approvals, template versions, personalization, attachments, reply classification, sales tasks, suppression, unsubscribe, delivery reconciliation, and optional open and click tracking. [Follow-up API](backend/app/followup_api.py) · [Mail worker](backend/app/mailer.py) | Makes outreach reviewable and gives users a record of what happened after approval. |
| Conversations and channel connectors | Shared conversations, messaging, internal notes, channel-account settings, consent and opt-out controls, supported WhatsApp and SMS webhooks, lead connector logs, and replay. [Conversations](backend/app/conversations) · [Connectors](backend/app/connectors) | Brings incoming conversations and lead events into the same workflow as outbound activity. |
| Advertising and lead capture | Meta and Google Ads connections, campaign and spend metrics, cost-per-lead reporting, public forms and embedding, consent, attribution fields, campaign lead webhooks, and lead processing. [Advertising](backend/app/advertising) | Connects acquisition activity to CRM records and reporting. |
| CRM and opportunities | Configurable pipelines and stages, deal activity, opportunity scoring, weighted forecasting, industry templates, CRM imports, and Zoho CRM sync. [CRM](backend/app/crm) · [Zoho](backend/app/zoho) | Gives managers a view of open deals and helps teams coordinate activity. |
| Meetings and public booking | Google Meet and Microsoft Teams support, participants, artifact sync, configured meeting analysis, availability, reservation holds, public booking links, confirmation, cancellation, and rescheduling. [Meetings](backend/app/meetings) · [Booking](backend/app/booking) | Connects meetings to account history and gives buyers a self-service scheduling flow. |
| Telephony | Call records, inbound and outbound workflows, dispositions, recording and transcript views, carrier settings, Sarvam voice-agent tools, and a public WebCall text demo. [Telephony](backend/app/telephony) | Preserves call activity alongside other customer interactions. The public WebCall demo uses scripted text and leaves the microphone off. |
| Commerce and deal rooms | Product and SKU catalog, quotes, invoices, proposal signing, digital buyer rooms and activity tracking, and Razorpay orders, payment links, captured-payment verification, refunds, and recurring payment operations. [Commerce](backend/app/commerce) · [Deal rooms](backend/app/deal_rooms) | Gives sales and finance a shared view of what was proposed, signed, invoiced, and paid. |
| Customer success and portals | Customer health, onboarding tasks, support ticket queues, priorities and assignments, service-level tracking, ticket messages, public ticket submission and tracking, CSAT, and token-based customer portal access. [Customers](backend/app/customers) · [Portals](frontend/app/portals/page.tsx) | Gives customers a self-service channel and helps staff track work against service targets. |
| Project delivery | Project creation from won opportunities, milestones, task boards and statuses, assignments, comments, and progress tracking. [Projects](backend/app/projects) | Gives delivery teams a concrete handoff from sales. |
| Renewals | Contract records, renewal windows, status and risk fields, and quarterly business review generation. [Renewals](backend/app/renewals) | Helps customer success teams organize renewal work before contracts expire. |
| Studio | Block-based email templates and previews, WhatsApp template authoring, bot flow editing, a conversation emulator, and AI generation helpers. [Studio API](backend/app/studio) · [Studio UI](frontend/app/studio/page.tsx) | Lets users design and preview messaging before using it in a live workflow. |
| Automation and customer events | Workflow builder, event triggers, conditions, delays, approval gates, test runs, execution history, customer segments, and event ingestion. [Automation](backend/app/automation) · [Events](backend/app/events) | Makes repeatable handoffs and approval processes traceable. |
| Invoice OCR and financial summaries | Single or batch document scanning, invoice field extraction, lead-linked documents, financial summaries, resync, and PDF ledger export. [OCR](backend/app/ocr) | Reduces manual entry and gives staff a consolidated invoice history. Review extracted fields before financial use. |
| Analytics, search, and AI assistance | Global and product analytics, revenue and pipeline metrics, attribution models, command-palette search, Lead 360 dossier views, AI co-builder, ideal customer profile scoring, and agent run history. [Analytics](backend/app/analytics) · [Search](backend/app/search) · [Agents](backend/app/agents) | Helps teams find records, compare performance, and draft work for review. |
| Deliverability and privacy | Sending-domain verification and reporting, communication preferences, opt-outs, consent, suppression, and access or deletion requests. [Deliverability](backend/app/deliverability) · [Compliance](backend/app/compliance) | Helps staff handle delivery settings and customer privacy requests consistently. |
| Billing and operations | Plan and usage views, feature limits, subscription management, platform Razorpay upgrades, health and readiness probes, background job visibility, request tracing, and backup and restore scripts. [Billing](backend/app/billing) · [Operations API](backend/app/admin/routes.py) · [Recovery guide](docs/database-backup-and-recovery.md) | Gives workspace owners usage visibility and operators ways to diagnose failures and recover data. |

### Live integrations and demos

- **Email.** Production campaign delivery requires a workspace-owned Gmail or Microsoft connection. Verification and password reset email use configured transactional SMTP.
- **Payments.** Live commerce checkout uses configured Razorpay credentials. Tenant commerce and platform subscription billing use their respective credentials. Simulated payment paths are restricted to development.
- **Booking.** The shared Google Calendar organizer is bound to one configured booking workspace in production. Calendar and Microsoft Teams workflows require provider setup.
- **Market signals.** Reps can record a sourced update on an account and turn that signal into one CRM task assigned to them. The task carries the source link when one was supplied. Repeat submissions for the same account, signal type, and source link reuse the original signal. A linked source still needs review. The business registration tab reports that live data is unconnected. Sample scans and simulated outreach are available only when development simulations are enabled and never contact providers.
- **Studio and messaging.** A workspace manager can submit saved text-based marketing and utility drafts using the workspace’s WhatsApp Business Account and refresh the review status from Meta. Media and authentication templates are managed in WhatsApp Manager. Older simulated approvals show as drafts. Bot previews can save an internal note on a linked WhatsApp conversation for team review. Sending and delivery can be verified separately with the messaging connector and provider receipts. [Meta template API](https://developers.facebook.com/docs/graph-api/reference/whats-app-business-account/message_templates/)
- **Advertising and prospecting.** The advertising campaign import endpoint records existing provider campaigns. Campaign reporting and lead intake depend on the configured accounts. Company and contact results depend on their authorized data sources. Treat suggested matches and inferred attributes as research to review.
- **Telephony and identity.** The public WebCall flow is a text demo, and the Aadhaar OTP controls simulate verification. Verify live telephony with the intended carrier before launch. The application also has its own proposal and deal-room signing flows.
- **Provider checks.** The WhatsApp integration checks whether Meta allows the saved workspace token to read message templates. Other vault checks currently validate required settings. Changing credentials clears the previous check, and verification telemetry distinguishes settings checks, provider access, and failures. Use provider-side receipts, carrier call records, or conversion records to verify the corresponding production activity.

The legacy market intelligence feed and its administrative records are shared at the platform level. Keep the shared workflow out of tenant-specific launch claims until source controls, watchlists, alerts, and webhook subscriptions have tenant isolation. The account signals workspace and its CRM follow-ups already enforce organization boundaries.

### PulseFlow, inbox, email QA, and call logs

- PulseFlow runs typed questions, condition branches, and message steps in one engine. The Studio preview exposes node traces and captured variables. Agents can take the same engine's draft from an internal WhatsApp inbox note to the composer for live delivery through the configured channel. Automated inbound execution and sending require a separate rollout.
- Instagram and LinkedIn inbox entries support review and internal notes. The inbox exposes outbound replies for configured email, WhatsApp, SMS, and website chat channels.
- Email Studio checks saved template markup, variable formatting, and link syntax. Destination reachability is outside this check. Open tracking is an approximate signal because mail clients can load images automatically or block them.
- Manual call logs and browser text demos do not create voice sessions or call recordings. Browser-to-browser audio and carrier calls require separate working provider connections before audio quality, NAT, reconnection, and concurrent call tests can be performed.

### Advertising outcomes and financial review

- The Advertising workspace reports recorded impressions and clicks plus distinct CRM outcomes. A lead is attributed once to its first unambiguous paid campaign capture. The date range filters provider activity and the capture cohort. Opportunities and recorded paid invoices reflect current outcomes for that cohort.
- Campaign spend and recorded invoice value are grouped by currency. Returns use invoices in their attributed campaign’s spending currency. Paid invoice value can include manual entries. Gateway capture and bank settlement require separate evidence. Sample ad captures are available only in opt-in development and are excluded from campaign attribution.
- Razorpay invoice verification checks the provider order, payment identifier, tenant and invoice references, currency, amount, and capture status. A browser-supplied success claim cannot settle an invoice. [Razorpay order API](https://hdfcbank-collectnow-docs.razorpay.com/api/orders/fetch-with-id/)
- OCR uploads enter review before affecting Lead financials. Unreadable documents stay in review with empty extracted values. Reviewed invoices drive the ledger. Previously synchronized values from earlier versions may require reconciliation, especially when the source document appears in the review queue.

## Complete screen directory

The frontend contains 53 page routes and a separate health endpoint at `/api/health`. Some backend features appear inside these pages or are accessed through APIs.

| Group | Pages |
| --- | --- |
| Landing, authentication, and invitations | `/`, `/login`, `/register`, `/verify-email`, `/forgot-password`, `/reset-password`, `/invite/[token]` |
| Home, prospecting, and CRM | `/dashboard`, `/overview`, `/prospecting`, `/leads/[id]`, `/crm` |
| Intelligence and signals | `/intelligence`, `/intelligence/jobs/[id]`, `/market-intelligence`, `/signals` |
| Marketing, messaging, and automation | `/followups`, `/omnichannel`, `/advertising`, `/automation`, `/studio`, `/analytics` |
| Product workspace | `/products/[slug]`, `/products/[slug]/profile`, `/products/[slug]/companies`, `/products/[slug]/contacts`, `/products/[slug]/import`, `/products/[slug]/campaigns`, `/products/[slug]/templates`, `/products/[slug]/research`, `/products/[slug]/meetings`, `/products/[slug]/analytics` |
| Meetings and telephony | `/meetings`, `/book/[slug]`, `/book/manage/[token]`, `/telephony`, `/call/[id]` |
| Commerce, delivery, retention, and sync | `/commerce`, `/deal-rooms`, `/customers`, `/portals`, `/projects`, `/renewals`, `/zoho` |
| Settings | `/settings`, `/settings/profile`, `/settings/organization`, `/settings/team`, `/settings/privileges`, `/settings/integrations`, `/settings/email-accounts`, `/settings/billing`, `/settings/health` |

## What was done in the production hardening pass

| Change | Why it matters |
| --- | --- |
| Fixed Alembic startup on fresh PostgreSQL databases and registered Studio models for migration checks. Added revisions 0036 and 0037 for attachment and reply ownership and workspace mail suppressions. | Fresh deployments can migrate successfully, schema checks see the full model set, and existing attached records and matched replies can inherit workspace ownership. |
| Added organization checks to the reviewed outreach, message attachment, booking, and mailbox paths. Added workspace-specific suppressions and credential checks for inbound mail webhooks. | Restricts access to the owning workspace and prevents campaign mail from falling back to another workspace’s connected mailbox. |
| Routed manual sends through the scheduled email worker, preserved attachments in provider messages, added repeated-submission checks, and recorded uncertain outcomes for reconciliation. | Keeps approval and send rules consistent and reduces the chance of duplicate outreach after retry. |
| Tightened booking and payment confirmation. Calendar operations use provider results, and Razorpay verifies captured payments, webhook signatures, and relevant invoice details before recording settlement. | Makes booking and finance statuses reflect the provider’s response. |
| Reworked the public WebCall as a labeled text demo. Fixed the product lead removal flow so a failed API request leaves the company visible. | Sets clear expectations for buyers and avoids showing a change the server rejected. |
| Added server-side lead search and pagination and grouped product overview queries. | Makes older accounts discoverable beyond the original result cap and removes per-product query loops. |
| Added locked Python dependencies, CI, authenticated RBAC fixtures, tenant regression coverage, and a local full-stack smoke test. Tightened production startup validation and port bindings. | Makes release checks reproducible and catches startup, schema, and access regressions earlier. |
| Removed tracked Windows Node bundles, installer logs, the local virtualenv symlink, and an old SQLite snapshot. Updated setup instructions and marked the earlier readiness report historical. | Gives new contributors a cleaner checkout and a current place to find release instructions. |

## What is in the repository

| Location | Contents |
| --- | --- |
| [frontend/app](frontend/app) | Next.js pages and the frontend health route. |
| [frontend/components](frontend/components) and [frontend/lib](frontend/lib) | Shared UI, workspace components, authentication context, and API clients. |
| [backend/app](backend/app) | FastAPI app, feature routers, business logic, SQLAlchemy models, providers, and storage code. |
| [Celery tasks](backend/app/tasks.py) | Background jobs and recurring schedules for imports, outreach, inbox sync, research, meetings, booking cleanup, and related work. |
| [backend/migrations](backend/migrations) | Alembic setup and versioned schema changes. |
| [Backend tests](backend/tests) and [browser tests](frontend/tests) | API, service, tenant, migration, and Playwright test coverage. |
| [Development Compose](docker-compose.yml) and [production Compose](docker-compose.prod.yml) | Next.js, FastAPI, PostgreSQL 17, Redis 7, Celery workers, and Celery Beat. |
| [CI workflow](.github/workflows/verify.yml), [smoke test](scripts/full_stack_smoke.py), and [scripts](scripts) | Build and migration checks, end-to-end local verification, and database operations scripts. |
| [README](README.md), [docs](docs), and [earlier feature catalog](REVOS_MASTER_FEATURE_CATALOG_AND_UI_FLOW.md) | Setup, operations, architecture, module guides, and historical product descriptions. |
| [Development environment template](.env.example) and [production environment template](.env.production.example) | Configuration fields for infrastructure, security, and providers. Actual credentials belong in the deployment environment. |

**How it runs.** The browser loads Next.js, which forwards API requests to FastAPI. FastAPI stores application data in PostgreSQL. Redis is the broker for Celery workers, and Celery Beat schedules recurring work. Attachment storage and external providers support the workflows that need them.

## Verification and rollout

The hardening pass finished with **437 passing backend tests**, **6 passing Playwright tests using system Chromium**, and successful backend and frontend container builds. Fresh and upgrade migrations passed on PostgreSQL 17. The full-stack smoke test exercised Next.js proxying, sign-in, Celery-backed spreadsheet import, lead search, and outreach approval on a disposable stack.

Production rollout requires environment-specific secrets, HTTPS, and staging checks with the live providers the workspace will use. [Deployment instructions](README.md#5-deployment--operational-runbook) · [Deployment runbook](docs/deployment-runbook.md) · [Verification workflow](.github/workflows/verify.yml)
