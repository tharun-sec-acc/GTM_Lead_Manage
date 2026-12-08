# GTMPROSPECTING — ARCHITECTURE DECISIONS RECORD (ADR)

> **Document Status:** Active & Accepted  
> **Target Audience:** Principal Architects, Systems Engineers, Full-Stack Developers

---

## ADR 001: Multi-Tenant Isolation Strategy

### Context
GTMProspecting serves multiple organizations (tenants), ranging from solo operators to enterprise manufacturing enterprises. Every customer account, opportunity, conversation, quote, and billing record must remain strictly isolated.

### Decision
1. **Shared Database, Discriminator Column (`organization_id`):**
   - Every tenant-scoped entity (`Lead`, `Opportunity`, `Pipeline`, `Product`, `Quote`, `Ticket`, `Project`, `AutomationWorkflow`, `CallLog`) stores a non-nullable foreign key `organization_id` referencing `organizations.id`.
2. **Service-Layer Enforcement:**
   - Every service query automatically filters by `organization_id == current_user.active_organization_id`.
   - Cross-tenant lookups (e.g., retrieving an opportunity ID belonging to Tenant B while logged in as Tenant A) return `HTTP 404 Not Found` rather than `HTTP 403 Forbidden` to prevent object existence enumeration.
3. **Automated Verification:**
   - Rigorously tested via `test_tenant_security_isolation.py` covering multi-tenant barriers across all modules.

---

## ADR 002: Email Provider Abstraction & Deliverability Architecture

### Context
Modern B2B engagement requires hybrid sending mechanisms:
1. High-touch 1-on-1 cold sales outreach sent from the rep's authentic Google Workspace or Microsoft 365 mailbox via OAuth to guarantee high inbox placement.
2. High-volume automated customer journeys and transactional notifications sent via managed infrastructure (Amazon SES, SendGrid, Postmark).

### Decision
- **Unified Interface:** [`backend/app/email_provider.py`](file:///home/tharun/GTM_lead_Manage/backend/app/email_provider.py) defines a unified sending interface:
  - `GoogleWorkspaceProvider`: Native Gmail API with RFC-2822 formatting and OAuth token refresh.
  - `MicrosoftGraphProvider`: Microsoft Graph REST API (`/me/sendMail`).
  - `SmtpSesProvider`: Amazon SES / standard SMTP for transactional flows.
- **Pre-Send Safety Guards:**
  - Suppression List check (hard bounces, spam complaints, manual unsubscribes).
  - Rate limiting & daily mailbox budgets tracked in Redis to protect domain reputation.
  - Mandatory human review/approval mode before first-touch outreach dispatches.

---

## ADR 003: Asynchronous Event Bus & Task Orchestration

### Context
Crawl pipelines, Apollo enrichment, Bedrock LLM synthesis, email dispatching, and journey triggers must not block synchronous HTTP request threads.

### Decision
- **Celery + Redis Broker:**
  - Background task queue backed by Redis 7 Alpine.
  - Celery Beat handles recurring scheduled tasks (Zoho synchronization, mailbox reply sync, health checks).
- **Idempotency & Retry:**
  - Ingestion events and workflow steps pass unique idempotency keys (`idempotency_key`) to eliminate duplicate sends or double bookings upon worker retry.

---

## ADR 004: Frontend Design System & Accessibility

### Context
The application interface needs to feel like modern enterprise SaaS (Linear, Attio, Stripe) rather than a developer prototype.

### Decision
- **Color Palette:** Warm cream (`#faf8f5`), crisp white cards (`#ffffff`), subtle borders (`#eae6df`), obsidian buttons (`#0f172a`), indigo accents (`#4f46e5`, `#6366f1`).
- **Elimination of Destructive CSS Rules:**
  - Removal of `color: #ffffff !important` from global button selectors to prevent white-on-white text clipping on secondary and modal buttons.
  - Explicit `.secondary` classes on all modal cancel/back actions with high-contrast slate `#334155` text and `#cbd5e1` borders.
- **Sidebar Ergonomics:**
  - Full-height scrolling (`100vh`, `overflow-y: auto`) with zero UI overlap.
  - Removal of noisy badges in favor of clean iconography and uncluttered typography.

---

## ADR 005: Event-Driven Customer Data Platform & Dynamic Segmentation

### Context
To power behavioral customer journeys, marketing campaigns, and revenue attribution (inspired by Customer.io and Klaviyo), the platform requires an immutable, event-driven customer activity stream that decouples event capture from journey execution.

### Decision
1. **Append-Only Event Store (`customer_events`):**
   - Ingests events (`page_view`, `form_submitted`, `email_clicked`, `meeting_booked`, `deal_won`, `ticket_created`) with `event_id`, `organization_id`, `actor_id`, `entity_type`, `entity_id`, `properties_json`, `correlation_id`, and `idempotency_key`.
2. **Dynamic In-Database Segmentation:**
   - Instead of static lists, segments evaluate boolean criteria trees (`AND`/`OR`/`NOT` groups) over contact attributes and behavioral event history (`has_performed_event(name, days=30, count>=1)`).
3. **Event Debugger & Telemetry:**
   - Administrators can inspect real-time event payloads, simulate test events, and trace which journey instances were triggered.

---

## ADR 006: Visual Campaign Builder & Grounded AI Copy Assistant

### Context
Users require both visual block composition (drag-and-drop text, buttons, dividers, images, HTML) and grounded generative AI assistance that respects verified company research without hallucinating customer facts or discounts.

### Decision
1. **Block-Based JSON Template Schema:**
   - Templates store a structured array of blocks (`text`, `button`, `image`, `divider`, `columns`, `html`, `footer_legal`).
   - Clean HTML compiler renders responsive tables, inline styles, and conditional personalization tokens (`{{ first_name | default('there') }}`).
2. **Grounded Bedrock Copilot:**
   - AI generation prompts inject verified facts from `company_intelligence` and ICP criteria.
   - Generation produces multiple subject line options, preview text, body variants, and CTA proposals with human approval gates.

---

## ADR 007: Multi-Touch Revenue Attribution Modeling

### Context
B2B customer acquisition spans multiple channels (ads, outbound sales email, webinars, organic search). Single-touch attribution fails to capture the true contribution of marketing and sales touchpoints.

### Decision
1. **Configurable Attribution Models:**
   - Support First-Touch, Last-Touch, Linear (equal split), Position-Based (40% first, 40% creation, 20% intermediate), and Time-Decay.
2. **Closed-Won Linkage:**
   - Upon closing a deal as Won in `crm_opportunities`, the attribution engine associates all prior customer events and campaign participations, distributing weighted revenue dollars across channels.

---

## ADR 008: Privacy, Compliance & DSAR Workflow Automation

### Context
Global compliance across North America (CAN-SPAM, CASL, CCPA) and Europe (GDPR, PECR) requires clear lawful basis records, granular communication preference centers, and automated Data Subject Access Request (DSAR) workflows.

### Decision
1. **Centralized Preference Center:**
   - Tokenized magic links allow contacts to manage subscription preferences by communication category (Marketing, Product Updates, Events, Sales Outreach) and execute global opt-outs.
2. **Pre-Send Verification Invariant:**
   - All email dispatchers query the central suppression registry immediately before transmission.
3. **Automated DSAR Handlers:**
   - Self-service endpoints for data export (JSON/CSV bundle of all contact records, emails, and events) and right-to-be-forgotten deletion.
