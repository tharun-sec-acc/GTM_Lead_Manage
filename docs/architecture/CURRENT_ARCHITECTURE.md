# Current Architecture Baseline

Verified by direct code inspection on 2026-12-10. This document records what
actually exists, not what documentation claims.

## Stack

- **Backend:** FastAPI + SQLAlchemy 2 + Alembic, Celery workers, Redis, PostgreSQL (SQLite in tests).
- **Frontend:** Next.js 15 App Router, React client components, `fetchWithAuth` from `frontend/lib/auth-context.tsx`.
- **Auth:** JWT access tokens (`app/auth`), `X-Organization-Id` header selects tenant, `get_tenant_context` dependency enforces membership. Anonymous fallback exists behind `settings.auth_allow_anonymous_fallback` (disabled by default in prod, enabled in tests).
- **Tenancy:** `organization_id` column on tenant-owned tables; public routers resolve org via slug/token, never via client-supplied org id.

## Module map (backend/app/*)

| Module | Tables (approx) | Status notes |
|---|---|---|
| `auth` | users, organizations, members, invitations, roles | JWT, RBAC, org switching, email verification |
| `billing` | billing_plans, subscriptions, usage_records | Plans, trials, entitlements |
| `crm` | pipelines, stages, opportunities, tasks, territories, playbooks, custom fields, activities | Full pipeline engine |
| `customers` | tickets, ticket_messages, knowledge_articles, health_records, onboarding_tasks, portal_sessions, sla_configs, incidents, feedback | Helpdesk + KB + portal |
| `advertising` | ads_connections, ads_campaigns, ads_metrics, lead_capture_forms, lead_capture_submissions | Google/Meta adapters, forms, attribution touchpoints |
| `conversations` | conversation_accounts, conversations, messages | WhatsApp Cloud API + SMS transports, webhook router |
| `automation` | workflows, nodes, executions, steps, approval_gates, segments | Trigger/logic/action engine with approvals |
| `commerce` | products, quotes, quote_items, invoices, payment_links, proposals_contracts | CPQ + invoicing + e-sign audit trail |
| `projects` | delivery_projects, delivery_tasks, comments, milestones | Post-sale delivery |
| `telephony` | call records, AI voice (sarvam_service) | Provider abstraction partial |
| `analytics` | custom_reports, dashboard_widgets, attribution | 5 attribution models, decision engine |
| `events` | customer_events | CDP ingestion, idempotency keys |
| `deliverability` | email_sending_domains | SPF/DKIM/DMARC checks |
| `agents` | ai_agent_run_logs, eval datasets, prompt versions, token budgets | Bedrock-backed agents |
| `compliance` | dsar_requests | GDPR/CCPA export & erasure, preference center |
| `connectors` | lead_connectors, webhook subscriptions | External lead sources |
| `signals` | account_signals, watchlists, gstin_radar_configs | Buying signals, India GST radar |
| `deal_rooms` | deal_rooms, milestones, telemetry | Buyer-facing portals |
| `renewals` | renewal_contracts | 90/60/30 renewals, QBR outlines |
| `studio` | whatsapp_templates, email_templates(+versions), pulse bots | Template studio + bot builder + simulator |
| `ocr` | lead_documents_ocr | Document extraction pipeline |
| `tenant_integrations` | integration credentials | Per-tenant credential vault |
| `prospecting` | prospecting models | Company/contact discovery |
| `company_intelligence` | research profiles, sources, evidence | Multi-source grounded research |
| `market_intelligence` | alerts, article versions, sources | Signal ingestion/classification |
| `market_suggestions` | suggestions | Product-market fit suggestions |
| `meetings` + `booking` | meetings, booking_profiles, availabilities, reservations | Google/MS calendar, public booking |
| `zoho` | sync state | Two-way Zoho CRM sync |
| `admin` | custom_roles, org_units, data_retention, security_policies, white_label, reseller_accounts | Platform administration |
| `landing` (new, 2026-12-10) | landing_pages, landing_page_events | Landing page builder + public capture |
| `search`, `portals`, `tasks`, `imports`, `mailbox`, `mailer`, `followup_api`, `reply_sync`, `public_tracking`, `google_workspace`, `microsoft_graph`, `email_*`, `apollo`, `attachments`, `storage`, `rate_limit`, `security_utils`, `tracing`, `bedrock`, `products`, `product_research`, `calendar_utils`, `outreach_access`, `reply_actions`, `mail_suppressions`, `email_provider`, `email_sender`, `email_templates`, `email_accounts_api` | Cross-cutting services |

## Shared services actually present

- Tenant context + RBAC (`app/auth/dependencies.py`, `permissions.py`)
- Credential vault (`app/studio` TenantIntegrationCredential, `app/tenant_integrations`)
- Event ingestion (`app/events`), attribution touchpoints (`advertising`)
- Lead ingestion pipeline (`advertising.service.ingest_lead` / `record_submission`) — reused by landing pages
- AI: AWS Bedrock only (`app/bedrock.py`); agents log runs/budgets
- Email: mailbox abstraction, OAuth (Google/Microsoft), SMTP, deliverability, templates, reply sync
- File storage (`app/storage.py`), attachments with ownership
- Rate limiting (`app/rate_limit.py`), tracing (`app/tracing.py`), structured security logging
- Quality registry (`app/admin/quality_registry.py`) fed by `backend/quality_test_results.json`

## Known architectural gaps (verified)

1. **AI provider layer is Bedrock-only.** No OpenAI/Anthropic/Gemini/Groq/Ollama adapters; no per-tenant provider credentials or fallback policy.
2. **No multi-provider telephony verification.** `telephony` has WebRTC bridge + sarvam; Exotel/Twilio/Plivo adapters unverified.
3. **Agency/reseller is shallow.** `admin_reseller_accounts` exists; no client subaccount provisioning/workspace switching verified.
4. **No dedicated sequences engine.** Outreach sequences are approximated by `automation` workflows + `followup_api`; no native multi-step sequence object with reply-branching verified.
5. **Video production pipeline absent.** `studio` covers WhatsApp/email templates and bots; no render queue/storyboard pipeline.
6. **Landing pages** were absent → implemented 2026-12-10 (`app/landing`).
7. **International prospecting sources** limited; `prospecting`/`company_intelligence` rely on web/Apollo-style sources, not verified government registries (GLEIF/CH/ABN).
