# GTMPROSPECTING — QA MASTER TEST PLAN

> **Document Status:** Active Execution  
> **QA Architect:** Autonomous Principal Software Quality Organization  
> **Target Release:** 2.0.0-PROD Enterprise Readiness

---

## 1. Scope & Objectives

The primary objective is to independently validate, audit, test, stress, and secure the GTMProspecting platform across all 34 application routes and 45+ API router surfaces. Testing adheres strictly to non-negotiable principles:
- **Test the Real Application:** Execute tests against real runtime environments (Next.js 15, FastAPI, PostgreSQL 17, Redis 7).
- **Beyond Happy Path:** Test boundary conditions, malformed JSON, SQL injection probes, unauthorized tenant access, concurrency, and idempotent replays.
- **Semantic & Business Logic Integrity:** Validate that actions map directly to business reality (e.g. unsubscribed prospects never receive marketing emails, won opportunities update MRR and downstream project milestones).
- **Strict Multi-Tenant Isolation:** Verify that zero cross-tenant data leaks occur across queries, cache, files, or background worker tasks.

---

## 2. Test Execution Matrix

| Test Layer | Strategy / Framework | Execution Target | Criteria for Pass |
|:---|:---|:---|:---|
| **1. Unit & Schema** | `pytest` + `pydantic` | Backend models, helpers, state machines | All domain validations and status transforms succeed |
| **2. API & Contract** | `httpx` + `FastAPI TestClient` | All 45+ router endpoints | Correct status codes, input validations, strict error models |
| **3. Security & Isolation** | Custom tenant security test suite | Cross-tenant data isolation, RBAC | Tenant B cannot read or mutate Tenant A records (`HTTP 404/403`) |
| **4. End-to-End User Journeys** | `Playwright` (Chromium) | Journeys A through H | Complete end-to-end browser workflows execute cleanly |
| **5. Visual & Responsive UI** | `Playwright` Viewport Matrix | 7 viewports (360px to 1920px) | No horizontal overflow, zero white-on-white text clipping |
| **6. Accessibility (a11y)** | Keyboard navigation & WCAG AA audit | Modals, forms, tables, skip-links | Focus trapping, visible outlines, accessible ARIA roles |
| **7. Semantic Invariants** | Event replay, suppression checks | Campaigns, Journeys, CRM stages | Suppressed contacts never receive mail; idempotency respected |
| **8. Performance & DB** | DB transaction integrity, indexes | Foreign keys, cascaded soft-deletes | Zero orphaned records, sub-second API responses |

---

## 3. End-to-End User Journeys Under Test

1. **Journey A — New User Onboarding & Tenant Setup:** Registration, tenant creation, pipeline seeding, navigation to dashboard.
2. **Journey B — Prospecting to CRM:** Upload Excel sheet, review company research, discover contacts via Apollo, associate with CRM.
3. **Journey C — Email Campaign & Suppression Enforcement:** Draft multi-touch sequence, check suppression list, require human approval, verify send.
4. **Journey D — Automation Journey Canvas:** Construct visual workflow (`lead_created` trigger -> delay -> send email -> branch), verify execution.
5. **Journey E — Sales Opportunity & Pipeline Lifecycle:** Create deal, progress through stages, calculate weighted forecast, mark closed-won.
6. **Journey F — Commerce to Customer Delivery:** Generate quote, apply discount approval, sign proposal, generate invoice, auto-create project milestone.
7. **Journey G — Strict Multi-Tenant Isolation:** Verify that an authenticated user in Organization A cannot access Organization B's data via frontend, API, or direct ID guessing.
8. **Journey H — Failure, Rate Limiting & Recovery:** Simulate network interruption, provider error, rate limit triggers, and idempotent task retry.

---

## 4. Defect Severity & Triage Protocol

- **P0 (Critical):** Data leaks across tenants, unauthorized emails dispatched, authentication bypass, data loss.
- **P1 (High):** Core CRM/Campaign flow broken, broken pipeline stage progression, calculation error in CPQ, navigation crash.
- **P2 (Medium):** Responsive UI clipping on mobile, search filter glitch, missing loading state, uninformative error message.
- **P3 (Low):** Minor visual misalignment, cosmetic spacing difference, copy typo.

Every defect found will be entered into `QA_BUG_REGISTER.md`, diagnosed for root cause, resolved in code, and verified by automated regression test.
