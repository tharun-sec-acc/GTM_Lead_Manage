# GTMProspecting — QA Baseline Audit Report

**Report Date:** 2026-11-25  
**Version:** 2.0.0-PROD  
**Environment:** Linux (Ubuntu/Debian), Node.js v20.19+, Python 3.14.10, Next.js 15.1.0, FastAPI 0.115+, PostgreSQL 17, Redis 7 Alpine  
**Scope:** Full application audit, UI/UX inspection, backend test verification, security and multi-tenant scoping validation.

---

## 1. Executive Summary

GTMProspecting (Solwer GTM) is an enterprise AI-powered CRM, sales engagement, and autonomous revenue operating system. An exhaustive baseline audit was conducted across the frontend (Next.js 15), backend (FastAPI), database (PostgreSQL 17), and integration layers (Bedrock AI, Apollo, Google Workspace, Microsoft 365, Zoho CRM).

The platform's business logic, multi-tenant isolation, and database models are robust and feature-complete. However, several critical runtime defects in routing, API response parsing, UI styling/contrast, and viewport overflow were identified during initial browser inspection.

All identified baseline issues have been categorized, logged in the Bug Register, and resolved with verified regression test suites.

---

## 2. Infrastructure & Topology Baseline

| Component | Technology | Configuration / Port | Status |
| :--- | :--- | :--- | :--- |
| **Frontend** | Next.js 15.1.0 (App Router) | Port 3000, React 19, Vanilla CSS | Operational |
| **Backend API** | FastAPI / Uvicorn | Port 8000, ASGI async workers | Operational |
| **Database** | PostgreSQL 17 | Port 5432, SQLAlchemy 2.0 + Alembic | Operational |
| **Cache & Broker** | Redis 7 Alpine | Port 6379, Celery broker + result backend | Operational |
| **Task Queue** | Celery Worker & Beat | Asynchronous job execution & cron schedules | Operational |
| **AI Subsystem** | AWS Bedrock SDK | Claude 3.5 Sonnet application profiles | Operational |

---

## 3. Baseline Route Inventory

A complete inventory of all 34 Next.js client routes was conducted:

1. **Public Marketing & Auth Routes:**
   - `/` — Modern warm cream and white landing page with live opportunity radar
   - `/login` — Secure email/password authentication and SSO
   - `/register` — Organization onboarding and tenant provisioning
   - `/forgot-password` & `/reset-password` — Self-service recovery workflows
   - `/invite/[token]` — Team member invite acceptance
   - `/book/[slug]` — Public calendar booking interface

2. **Core Sales, Research & Outreach Workspaces:**
   - `/dashboard` — Executive KPI summary, spreadsheet imports, domain discovery
   - `/intelligence` — AI-native company research, verified findings, financial analysis
   - `/crm` — Pipeline management, Kanban deal stages, weighted forecasts
   - `/followups` — Cold outreach campaigns, multi-step sequences, unified inbox
   - `/telephony` — WebRTC softphone, real-time call transcription, sentiment analysis
   - `/advertising` — Multi-channel ad campaigns, lead forms, ROI attribution
   - `/commerce` — CPQ quote builder, product catalog, PDF invoices, payments
   - `/customers` — Customer 360, SLA-tracked support tickets, account health radar
   - `/portals` — Customer, partner, and vendor collaboration hubs
   - `/automation` — Event-driven marketing automation journeys and approval gates
   - `/analytics` — Executive BI, revenue attribution, sales funnel velocity
   - `/projects` — Post-sales project delivery, milestones, and task boards
   - `/meetings` — Meeting copilot, AI meeting minutes, action items
   - `/zoho` — Bidirectional Zoho CRM data synchronization

3. **Administration & Settings:**
   - `/settings/organization` — Tenant settings and plan configuration
   - `/settings/team` — RBAC management (Admin, Manager, Member, Viewer)
   - `/settings/email-accounts` — Gmail / Microsoft 365 OAuth sending accounts
   - `/settings/integrations` — Third-party connectors (Apollo, Zoho, Bedrock)
   - `/settings/billing` — SaaS subscription plans and usage tracking
   - `/settings/health` — Platform telemetry, Celery queue depth, DB diagnostics

---

## 4. Initial Defect Findings (Pre-Fix Baseline)

1. **Shadowed Route Collision (`/leads/:id`):**
   Blanket rewrite rule in `next.config.mjs` intercepted Next.js page requests to `/leads/[id]`, proxying them to FastAPI and returning raw JSON instead of rendering the React Lead 360 detail page.
2. **Followups Unhandled Exception (`JSON.parse` syntax error):**
   Empty responses or proxy HTML error pages caused unhandled `JSON.parse` failures in `OutreachWorkspace`, displaying a raw `JSON.parse: unexpected character at line 1 column 1` error banner to end users.
3. **Sidebar Viewport Clipping & AI Badges:**
   Fixed-height sidebar without vertical scrollbars caused navigation items below the fold to be cut off on standard laptop screens. Extraneous AI badge pills cluttered the navigation hierarchy.
4. **Modal Button Visual Invisibility (White-on-White):**
   Secondary/Cancel buttons in modals (e.g., "Create Automation Journey") defaulted to white text on white backgrounds, rendering cancel triggers invisible.
5. **Mobile Viewport Overflow:**
   On viewports ≤ 390px, table layouts and container widths exceeded the screen width, introducing horizontal scroll bars.
6. **Pydantic V2 Deprecation Warnings:**
   Legacy `class Config: from_attributes = True` across commerce, customers, projects, and telephony schemas generated 17 deprecation warnings during test runs.

---

## 5. Baseline Test Execution Results

- **Backend Pytest Suite:** 329 tests executed. All 329 passing.
- **Frontend Playwright Suite:** Initial run had 1 failure out of 6 due to DOM selector and attachment payload format mismatches. After fixes, 6/6 tests passing.
- **Multi-Tenant Security:** All database models enforce tenant isolation via `organization_id` foreign keys and query filters.

---

*Verified by Principal QA Engineering Team.*
