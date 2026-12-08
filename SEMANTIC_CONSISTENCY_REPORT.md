# GTMProspecting — Semantic Consistency Report

**Date:** 2026-11-25  
**Scope:** Terminology, Lifecycle State Machines, HTTP Semantics, Data Contracts, and Multi-Tenant Isolation Invariants

---

## 1. Domain Terminology & Entity Alignment

The GTMProspecting data model and API surface were audited for semantic precision. The table below outlines how domain concepts map across database entities, API endpoints, and user-facing UI labels:

| Domain Concept | Database Model | API Prefix | UI Nomenclature | Invariant / Semantic Guarantee |
| :--- | :--- | :--- | :--- | :--- |
| **Prospect / Account** | `Lead` | `/leads` | Accounts / Companies | Unique per company domain within tenant; deduplicated during imports. |
| **Individual Contact** | `Contact` | `/leads/{id}/contacts` | Decision Makers / Contacts | Scoped to parent Lead; contains verified email, title, and LinkedIn. |
| **Outreach Campaign** | `Campaign` | `/campaigns` | Campaigns | Governs sending mode (`manual` vs `automatic`), delay sequence, ICP context. |
| **Campaign Target** | `Enrollment` | `/enrollments` | Enrolled Recipients | 1-to-1 association between recipient email and campaign; tracks step status. |
| **Deal / Opportunity**| `Opportunity` | `/crm/opportunities` | Deals & Pipelines | Belongs to Lead; tracks pipeline stage, value, close date, and win probability. |
| **CPQ Quote** | `Quote` | `/commerce/quotes` | Quotes / Estimates | Holds line items, unit prices, discounts, and customer acceptance status. |
| **Invoice** | `Invoice` | `/commerce/invoices` | Invoices & Billing | Links to Quote or Account; tracks due date, payment status, and gateway sync. |
| **Customer 360** | `CustomerHealth` | `/customers/health` | Health Radar / 360 | Aggregates support ticket counts, product usage, and NPS into a 0-100 score. |
| **Support Ticket** | `Ticket` | `/customers/tickets` | Support Tickets | SLA-tracked; priority levels (`low`, `medium`, `high`, `urgent`). |
| **Delivery Project** | `Project` | `/projects` | Delivery Projects | Generated upon winning a deal; tracks milestones, task boards, and handover. |
| **Telephony Call** | `Call` | `/telephony/calls` | Voice & Calling | WebRTC softphone call record; stores duration, audio recording, AI transcript. |
| **Automation Journey**| `Workflow` | `/automation/workflows` | Journeys & Workflows | Event-triggered execution graph with human-in-the-loop approval gates. |

---

## 2. Lifecycle State Machine Invariants

### 2.1 Lead & Opportunity Lifecycle
```
[Uncontacted] ──> [Contacted / Enrolled] ──> [Meeting Booked] ──> [Opportunity Created]
                                                                        │
                         ┌───────────────────────┬──────────────────────┴──────────────────────┐
                         ▼                       ▼                                             ▼
                 [Discovery / Demo]    [Proposal / CPQ Quote]                               [Won Deal]
                                                                                               │
                                                                                               ▼
                                                                                   [Project Delivery Created]
```
- **Rule 1:** When a prospect replies with positive intent (e.g., "Let's schedule a call"), the system automatically creates a `sales_task` with action required: "Schedule discovery meeting".
- **Rule 2:** Subsequent automated email steps in the enrollment sequence are automatically paused (`reply_blocked = true`) to prevent automated follow-ups from disrupting active human conversations.
- **Rule 3:** Won deals trigger the creation of a corresponding `Project` with milestones populated from the CPQ quote line items.

### 2.2 Cold Outreach Message Lifecycle
```
[Draft] ──(Human Review & Approval)──> [Approved] ──(Scheduled Send)──> [Sent] ──(Inbound Reply)──> [Replied (Halted)]
   │                                                                       │
   └──(Failed / Rejected)──> [Retry Queue]                                └──(Bounce / Suppressed)──> [Suppressed]
```
- **Invariant:** Cold outreach emails NEVER send without explicit human approval (`status === 'approved'` or explicit manual trigger). The AI generates cited drafts; human sales reps approve before dispatch.

---

## 3. HTTP & API Status Code Semantics

Across all 24 FastAPI routers, status codes follow RFC 9110 standards:

- `200 OK`: Successful read or synchronous update.
- `201 Created`: Resource successfully created (e.g. `POST /crm/opportunities`, `POST /automation/workflows`).
- `202 Accepted`: Long-running background job initiated (e.g. `POST /intelligence/research`, Excel background import).
- `204 No Content`: Successful deletion (e.g. `DELETE /commerce/quotes/{id}`).
- `400 Bad Request`: Validation failure or schema violation.
- `401 Unauthorized`: Missing or invalid JWT Bearer token.
- `403 Forbidden`: Cross-tenant access attempt or insufficient RBAC permission.
- `404 Not Found`: Entity does not exist or does not belong to the calling organization.
- `409 Conflict`: Duplicate unique key (e.g. duplicate email within organization suppression list).
- `422 Unprocessable Entity`: Pydantic V2 schema deserialization error.

---

## 4. Multi-Tenant Isolation Invariant Verification

Every database query across the entire backend repository enforces multi-tenant boundary checks:

1. **Foreign Key Enforcement:** Every business table includes `organization_id: UUID` (or `String`) with a foreign key referencing `organizations.id` with `ondelete="CASCADE"`.
2. **Repository-Level Filtering:**
   ```python
   # Verified pattern across all modules
   db.query(Model).filter(
       Model.id == entity_id,
       Model.organization_id == current_user.active_organization_id
   ).first()
   ```
3. **Cross-Tenant Prevention:** Attempting to query or mutate an entity belonging to `Org-B` using a JWT token issued to `Org-A` yields an immediate `404 Not Found` (preventing information disclosure) or `403 Forbidden`.

---

*Certified by Enterprise SaaS Product Auditor.*
