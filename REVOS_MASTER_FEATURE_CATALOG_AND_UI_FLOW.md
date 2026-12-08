# InsightPilots Master Feature Catalog & UI Flow Architecture
> **The All-In-One Revenue Operating System (InsightPilots)**
> *Comprehensive Inventory of Features, Routes, Workspaces, User Journeys, and UI Flow Optimization Roadmap*

---

## Executive Overview

InsightPilots is a unified, multi-tenant Revenue Operating System designed for small-to-medium enterprises (SMEs) and high-growth commercial organizations. Rather than forcing companies to stitch together 10+ disjointed SaaS subscriptions (Salesforce, Apollo, NotBot/Wati, Twilio/Exotel, ClickUp, PandaDoc, Leegality, Razorpay, and Zendesk), InsightPilots consolidates the entire revenue lifecycle into a single, cohesive platform.

This master document serves as the **single source of truth for all current features, architecture, user personas, screen inventories, and UI flow improvement blueprints**.

---

## Section 1: Exhaustive Feature Catalog (15 Core Pillars & 60+ Sub-Features)

```mermaid
flowchart TD
    subgraph P1["Acquisition & Prospecting"]
        F1["Hyperlocal Google Maps Prospector"]
        F2["MCA21 & GSTIN Real-Time Radar"]
        F3["24/7 Market Signals & Tenders"]
        F4["Google & Meta Ads Attribution & Lead Forms"]
    end

    subgraph P2["Engagement & Conversions"]
        F5["Sarvam AI Indic Voice Telephony (8 Languages)"]
        F6["OmniFlow Studio (WhatsApp Templates, Visual Email & PulseFlow Bots)"]
        F7["Omnichannel Social Inbox (WhatsApp/Email/LinkedIn)"]
        F8["Visual Responsive Drag-and-Drop Email Builder"]
        F9["Sales CRM Pipeline & MEDDIC Opportunity Radar"]
    end

    subgraph P3["Commercial Operations & Finance"]
        F10["Smart Document OCR (Tesseract v5.5 + PyPDF)"]
        F11["ReportLab SME Statement of Account PDF Generator"]
        F12["Digital Deal Rooms & Interactive CPQ Proposals"]
        F13["Aadhaar OTP Legal E-Signature Seals"]
        F14["Razorpay Instant UPI & Automated Subscription Checkout"]
    end

    subgraph P4["Delivery, Retention & Operations"]
        F15["ClickUp-Grade Sprint Kanban & Task Chat Threads"]
        F16["Customer SLA Helpdesk & Traditional Ticketing"]
        F17["90/60/30-Day Customer Contract Renewal Radar"]
        F18["Multi-Tenant BYO Credentials Vault (Zero-Hardcoding)"]
        F19["Universal 8D Search Engine & Omnipresent Ask AI Co-Builder"]
    end
```

---

### Pillar 1: Multi-Tenant Architecture & Dynamic BYO Credentials Vault
- **Multi-Tenant Dynamic Isolation:** Strict database row-level tenant boundary enforced via `TenantContext` dependency across PostgreSQL models. Tenants can never view or mutate cross-organization data.
- **BYO Integration Vault (`/settings/integrations`) — Dynamic Customer Onboarding:**
  - **Eliminates Centralized Infrastructure Hardcoding:** All customer-facing and partner API integrations are managed dynamically in the web UI. The host `.env` file is strictly reserved for infrastructure (PostgreSQL database, Redis broker, JWT secret).
  - **Encrypted Storage:** Each tenant inputs their own credentials (Razorpay Key ID & Secret, Sarvam AI Voice Key, Meta Cloud API Token & Phone ID, Google Ads, Apollo.io, Zoho CRM, Twilio) directly in the UI. Credentials are encrypted with AES-256 and stored in `tenant_integration_credentials` isolated by `organization_id`.
  - **Dynamic Partner & Reseller SaaS Flow:** External businesses, agencies, and leads can register, log in, configure their individual SaaS accounts, and immediately conduct lead generation and payments without platform administrator intervention.
- **RBAC & Privilege Allocation (`/settings/privileges`):**
  - Granular role allocations across `Owner`, `Admin`, `Manager`, `Sales Rep`, and `Viewer`.
  - Feature-level access matrix controlling access to BYO credentials, GST radar, OCR ingestion, voice telephony, and project sprint boards.

---

### Pillar 2: Hyperlocal Account Prospecting & Lead 360
- **Industrial Corridor Prospecting (`/prospecting`):**
  - Interactive geographic radius scraping across Indian manufacturing corridors (Peenya, Chakan, Sriperumbudur, Manesar, Sanand, Guindy).
  - MCA21 company cross-checks, corporate CIN extraction, director details, and authorized share capital.
- **Waterfall Contact Enrichment:**
  - Integrates Apollo.io API, Clay waterfall cascades, and Tracxn company data.
  - Uncovers verified decision-maker work emails, mobile phone numbers, LinkedIn profiles, and seniority levels.
- **Lead 360 Profile Dossier (`/leads/[id]`):**
  - Central unified hub consolidating Company Profile, Verified Domain, Opportunity Radar, Timeline Activities, Scheduled Meetings, and Direct Email Sequences.

---

### Pillar 3: Product-Aware Real-Time GSTIN Radar & Autonomous Multi-Tone Outreach Engine
- **Autonomous Indian GSTN & MCA21 Surveillance Feed (`/signals`):**
  - Real-time ingestion stream capturing newly incorporated 15-character GST identification numbers across India's key industrial corridors (Peenya & Bommasandra in Karnataka, Chakan & Bhosari in Maharashtra, Sriperumbudur & Ambattur in Tamil Nadu, Manesar in Haryana, Sanand in Gujarat, Patancheru in Telangana).
  - Enriched with HSN/SAC codes, constitution (`Private Limited`, `Partnership`, `Proprietorship`), authorized capital, and key director contact details.
- **Tenant Product Catalog Matching & ICP Scoring:**
  - Automatically compares each newly registered business against the tenant's product offerings (`ProductCatalogItem` and `Product`).
  - Matches based on industry keywords, manufacturing sector, and HSN codes, assigning a calculated **ICP Fit Score ($85\% - 98\%$)**.
- **5 Distinct Persona Outreach Tones:**
  1. 👔 **Executive & Authoritative:** High-value enterprise governance, C-suite compliance, corporate SLAs, vendor security certifications, and institutional procurement framing.
  2. 🤝 **Warm & Consultative:** SME advisory, friendly partnership introduction, operational readiness evaluation, and zero-risk initial trial.
  3. ⚡ **Urgent & Promotional:** Fast-track incorporation subsidy, 60-day complimentary enterprise welcome package, and zero onboarding fees before the first tax filing deadline.
  4. 🇮🇳 **Regional Vernacular Indic Dialects:** Dynamically detects the state code from the GSTIN (`gstin[:2]`) or industrial cluster and automatically selects the native regional dialect, phonetics, and localized script for Sarvam AI Voice Calling and WhatsApp:
     - **Karnataka (State Code 29):** Kannada (ಕನ್ನಡ) - `kn-IN`
     - **Maharashtra (State Code 27):** Marathi (मराठी) - `mr-IN`
     - **Tamil Nadu (State Code 33):** Tamil (தமிழ்) - `ta-IN`
     - **Telangana & Andhra Pradesh (State Codes 36 & 37):** Telugu (తెలుగు) - `te-IN`
     - **Gujarat (State Code 24):** Gujarati (ગુજરાતી) - `gu-IN`
     - **Haryana, Delhi NCR & UP (State Codes 06, 07, 09):** Hindi (हिंदी) - `hi-IN`
  5. ⚙️ **Technical & Systems Architecture:** CTO and Engineering Lead targeted technical specification highlighting native CAN-bus telemetry streaming, AIS-140 GPS sensor protocols, bi-directional REST API webhooks, sub-second event latency, SOC2 compliance, and automated GSTR-1/3B ledger synchronization with zero middleware.
- **Multi-Channel Autonomous Dispatch:**
  - 🎙️ **Sarvam AI Voice Call:** Native Indic text-to-speech with phone number formatting and automatic conversation logging.
  - 💬 **Meta Cloud WhatsApp:** High-converting interactive message with quick-action buttons ([📅 Schedule Demo], [📦 View Catalog Spec]).
  - ✉️ **Corporate Email:** High-open-rate subject line and structured proposal body.
  - 🚀 **1-Click All Channels:** Synchronous multi-channel blast converting the entity into a CRM `Lead`, linking `ProductLead`, and logging CRM `Activity`.
- **Outreach Copy Preview Drawer & Batch Scanner:**
  - Real-time modal displaying live scripts for all channels before firing, allowing instant tone switching and duration estimation.
  - "Scan GSTIN Registry Now" button for on-demand batch ingestion across all state registries.
- **Autonomous Auto-Reach Configuration:**
  - Active/Standby toggle enabling autonomous 24/7 background ingestion and outreach without manual rep intervention for leads meeting the minimum ICP threshold.

---

### Pillar 4: Autonomous Smart Document OCR & SME Financial Intelligence
- **Open-Source Bilingual Tesseract OCR Engine (`/leads/[id]#ocr`):**
  - Native Tesseract v5.5 (`eng+hin` language models) paired with Pillow image preprocessing (contrast enhancement, sharpening, grayscale conversion) and `pdfplumber` vector and scanned page rendering.
  - Supports `.pdf`, `.png`, `.jpg`, `.jpeg`, `.tiff`, `.bmp`, `.webp`.
- **Indian SME Financial Heuristics:**
  - Automatically parses 15-character Indian GSTINs with checksum validation, corporate PAN, tax invoice numbers, dates, payment due dates, and line-item totals.
  - Detailed tax breakdown (CGST, SGST, IGST) and payment status categorization (`PAID`, `PARTIALLY PAID`, `UNPAID`, `OVERDUE`).
- **Autonomous Lead Synchronization Agent:**
  - Batch multi-file ingestion endpoint (`POST /api/ocr/scan-batch`).
  - Automatically calculates cumulative invoiced volume and total outstanding exposure.
  - Auto-updates `Lead.revenue`, `Lead.extra['outstanding_amount']`, `Lead.extra['gstin']`, `Lead.extra['sme_financial_health']`, and `Lead.custom_fields['sme_financials']`.
  - SME Financial Health Scoring: `CRITICAL OVERDUE` (>₹1,00,000 overdue), `OVERDUE RISK`, `ACTIVE EXPOSURE`, `HEALTHY & SETTLED`.
  - Automatically appends system audit timeline records (`Activity`).
- **ReportLab PDF Statement Generator:**
  - `GET /api/ocr/lead/{lead_id}/export-pdf` generates publication-grade Indian SME Account Statement & Invoices Ledger PDFs.
  - Complete with corporate branding, GSTIN/PAN compliance block, 4-metric executive financial ribbon, itemized invoice table, and tamper-evident SHA-256 cryptographic seal.
  - Surfaced via 1-click **"📥 Export Ledger PDF"** buttons in the Lead Profile Overview and `#ocr` section.

---

### Pillar 5: OmniFlow Studio (Custom Email Builder, Meta WhatsApp Templates & PulseFlow Bot OS)
- **Proprietary Enterprise Branding & Unified Architecture (`/studio`):**
  - Replaces external subscriptions (NotBot, Wati, Mailchimp, ManyChat) with a cohesive, unified internal operating system branded as **OmniFlow Studio** and **PulseFlow Bot Studio**.
  - Multi-tenant isolation: all templates, conversational bot logic trees, email layouts, and broadcast dispatches are strictly scoped by `organization_id`.
- **Engine 1: Meta WhatsApp Official Template Studio:**
  - **Meta HSM Compliance:** Direct authoring conforming to Meta Cloud API guidelines across official categories (`MARKETING`, `UTILITY`, `AUTHENTICATION`) and multi-language support (English `en_US`, Hindi `hi_IN`, Tamil `ta_IN`, etc.).
  - **Rich Header Support:** Configurable headers supporting `TEXT`, `IMAGE`, `VIDEO`, or `DOCUMENT` formats.
  - **Liquid Variable Merge Tags:** 1-click injection of sequential Meta variables (`{{1}}`, `{{2}}`, `{{3}}`) with contextual fallback placeholders.
  - **Interactive Action Buttons:** Quick-Reply chips, dynamic website URLs, and instant click-to-call phone numbers.
  - **Authentic Smartphone Mockup:** Live iOS/Android WhatsApp bubble preview with verified business checkmark badge, localized timestamp, and double blue read receipts.
  - **Meta Cloud API Submission Simulation:** 1-click "Submit to Meta" with automated linting, parameter validation, and status lifecycle transitions (`DRAFT` → `PENDING` → `APPROVED`).
- **Engine 2: Custom Drag-and-Drop Responsive Email Builder:**
  - **Modular Block Library:** Instant block-based layout assembly including Header Banners, Hero Image Showcases, Rich Typography Paragraphs, Accent Call-to-Action Buttons, Customer Quote Callouts, Formal Sales Signatures, and Legal Unsubscribe Footers.
  - **Liquid Personalization Tags:** 1-click insertion of merge tags (`{{first_name}}`, `{{company_name}}`, `{{product_name}}`, `{{outstanding_amount}}`, `{{invoice_due_date}}`).
  - **Dual-Device Viewport Switcher:** Instant live preview toggle between **Desktop 640px** and **Mobile 375px** with responsive typography recalculation.
  - **Raw HTML Source Code Toggle:** Direct access to inspect and fine-tune compiled, bulletproof HTML email code.
  - **Live Test Send:** In-browser modal enabling SDRs and marketing managers to dispatch instant test emails to their inbox before launching campaigns.
- **Engine 3: PulseFlow Conversational Bot OS:**
  - **Visual Node Logic Canvas:** Multi-node execution graph supporting 6 specialized node types:
    1. *Trigger Node:* Inbound keyword detection (e.g. `DEMO`, `QUOTE`, `GST_AUDIT`, `HELP`, `FLEET_PILOT`).
    2. *Message Node:* Rich greeting and corporate value proposition dispatch.
    3. *Question Node:* Lead qualification prompts with auto-extraction of responses into lead attributes (e.g. fleet size, monthly budget, ERP software).
    4. *AI Agent Node:* Generative LLM reasoning using tenant product knowledge bases to answer complex technical inquiries.
    5. *Calendar Booking Node:* Autonomous meeting scheduling and calendar slot reservation.
    6. *SDR Handoff Node:* Escalation logic that flags high-intent prospects and pings human sales reps via Webhook / SMS.
  - **Bot Creator & Node Modal:** Interactive step-by-step bot creation modal and logic node appender for zero-code flow construction.
  - **Session State Machine:** Backend execution engine (`/studio/bots/{bot_id}/simulate`) that tracks conversation states, variable accumulation, and next-node transitions.
- **Engine 4: Interactive Live WhatsApp Smartphone Chat Simulator:**
  - Dedicated virtual device emulator in the UI enabling real-time two-way messaging with the active PulseFlow bot.
  - Clickable interactive buttons, simulated user reply bubbles, step-by-step state transition logs, and 1-click conversation reset.
- **Engine 5: Omnichannel Audience Broadcast & Blast Engine:**
  - **Audience Segmentation:** Pre-configured high-intent segments (*All Verified Leads*, *High-ICP GSTIN Corridor Registrations*, *Closed-Lost Resurrections*, *90-Day Contract Renewal Targets*).
  - **Delivery & Revenue Impact Telemetry:** Real-time metrics dashboard tracking Dispatched Volumes, Delivery Rates ($98.4\%$), Open Rates ($78.2\%$), Click-Through Rates ($34.1\%$), and Direct Pipeline Impact in ₹ INR.

---

### Pillar 6: Voice Calling, In-Browser WebCalling & Sarvam AI Autonomous Voice Agents
- **Tri-Modal Calling Operating System (`/telephony` & `/call/[id]`):**
  - Consolidates Carrier Telephony, In-Browser WebCalling, and Generative Indic AI Voice Agents into a unified command deck.
- **Engine 1: In-Browser WebCalling & Click-to-Call Link Generator:**
  - **In-Browser WebRTC Softphone:** Sales and support reps can make and receive crystal-clear HD voice calls directly inside their web browser using WebRTC (OPUS 48kHz stereo, 16ms latency) with zero carrier minute costs.
  - **Live Audio Waveform & In-Call Controls:** Real-time microphone audio visualizer, mic mute/unmute, call hold/resume, audio device selector, and DTMF keypad.
  - **Public Click-to-Call Link Engine (`POST /telephony/webcall/create-link`):**
    - Instantly creates dedicated, secure WebCalling URLs (e.g. `https://domain.com/call/webcall_...`) shareable via WhatsApp, Email, or embedded directly inside Digital Deal Rooms (`/deal-rooms`).
  - **Dedicated Buyer-Facing WebCall Portal (`/call/[id]`):**
    - Lightweight, mobile/desktop optimized browser room for prospects and buyers.
    - Displays company branding, security seal (*End-to-End Encrypted WebRTC Audio*), agent avatar (*Priya Sharma - Solutions Specialist*), and 1-click **"Start Web Voice Call"** button.
    - Seamless two-way audio streaming without phone charges or app installation.
- **Engine 2: Sarvam AI Indic Autonomous Voice Agents:**
  - **Autonomous Outbound Calling:** Deploys generative conversational AI voice agents capable of conducting natural sales qualification calls in 8 Indian languages:
    - 🇮🇳 Hindi (हिंदी), Indian English, Tamil (தமிழ்), Telugu (తెలుగు), Kannada (ಕನ್ನಡ), Marathi (मराठी), Bengali (বাংলা), Gujarati (ગુજરાતી).
  - **4 Conversational Personas:**
    1. *Kavya:* Warm, consultative SME operations specialist.
    2. *Arjun:* Authoritative enterprise telematics director.
    3. *Vikram:* Urgent AIS-140 compliance and state subsidy specialist.
    4. *Ananya:* Customer success and contract renewal specialist.
  - **Interactive Multi-Turn Speech Simulator:** In-browser testing canvas with real-time waveform, speech transcript bubbles, intent extraction (`pricing_inquiry`, `meeting_confirmation`, `callback_later`), and confidence scores ($96\%$).
  - **1-Click Batch Campaign Launcher (`POST /telephony/agent/batch-campaign`):** Dispatches autonomous AI voice outreach across dozens of target leads (e.g. newly incorporated GSTIN corridor entities) simultaneously.
- **Engine 3: Carrier PSTN Calling (Twilio / Exotel India / Plivo):**
  - **Multi-Carrier Selection:** Route calls through Exotel (India's premier 10-digit virtual business landlines and click-to-call) or Twilio (global programmable SIP trunking).
  - **International Dialpad:** High-fidelity dialer with Indian `+91` prefill, quick-dial shortcuts from CRM leads, active call timer, and live disposition tagging (`Connected - Interested`, `Briefing Booked`, `Callback Requested`, `Gatekeeper`).
  - **Inbound Webhook Engine (`POST /telephony/webhooks/incoming`):** Automatically matches caller-ID phone numbers against CRM leads, surfaces the Lead 360 profile, and triggers the softphone.
- **Engine 4: Call Intelligence & Recordings Vault:**
  - Searchable ledger consolidating Carrier Calls, WebCalls, and Sarvam AI Agent calls.
  - Embedded audio player with playback speed toggles ($1\times, 1.5\times, 2\times$), transcript drawer, and AI executive summaries with sentiment scoring (`Positive`, `Neutral`, `Urgent`).
- **Engine 5: Dynamic BYO Credentials Integration (`/settings/integrations`):**
  - Encrypted credential storage for Sarvam AI, Twilio, Exotel India, Plivo, and WebRTC Gateway with active connectivity ping verification.

---

### Pillar 7: Omnichannel Social Inbox & Conversation Intelligence
- **Unified Social Inbox (`/omnichannel`):**
  - Single unified feed consolidating customer conversations across WhatsApp Meta API, LinkedIn InMail, Instagram Direct, and Two-Way Corporate Email.
  - Real-time Server-Sent Events (SSE) stream for instant inbound message alerts.
- **Follow-Ups & Sequence Tracking (`/followups`):**
  - Inbox delivery monitoring, bounce rates, spam tracking, and automated multi-step outreach schedules.

---

### Pillar 8: Sales CRM Pipeline & Opportunity Forecasting
- **Visual Kanban Sales Pipeline (`/crm`):**
  - Multi-stage pipeline board with drag-and-drop opportunity cards, stage probabilities, and deal values in ₹ INR.
  - Probabilistic weighted revenue forecasting.
- **MEDDIC Opportunity Scoring Radar:**
  - Mathematical opportunity qualification model: $S = w_f \cdot F + w_i \cdot I + w_e \cdot E + w_r \cdot R$ (Fit, Intent, Engagement, Recency).
  - Transparent data gap indicators and recommended next actions.
- **Multi-Touch Revenue Attribution (`/analytics`):**
  - First-Touch, Last-Touch, Linear, Position-Based (40-20-40), and Time-Decay attribution models.

---

### Pillar 9: ClickUp-Grade Agile & Waterfall Project Delivery Suite
- **Agile Sprint Kanban & Waterfall Stage-Gates (`/projects`):**
  - Post-sales client onboarding and delivery board with columns: `Backlog`, `To Do`, `In Progress`, `Review & QA`, and `Completed`.
  - Supports dual project management methodologies:
    - **Agile Sprints:** Velocity tracking, sprint tasks, priority tags (`Urgent`, `High`, `Normal`, `Low`), target completion dates, and assignee avatars.
    - **Waterfall Milestones:** Phased sequential gates (e.g. Discovery & Architecture, Pilot Deployment, Enterprise Rollout) with dependency tracking.
- **Embedded Task Chat & Real-Time Communication Threads:**
  - Dedicated contextual message thread attached to each task card (`GET/POST /projects/tasks/{task_id}/comments`).
  - Cross-departmental handoffs between sales reps and implementation engineers with `@mention` tagging and file attachments.
- **Automated Handover from Deals:**
  - Closed-won opportunities automatically spawn a dedicated `DeliveryProject` with pre-populated milestones and customer contact linkage (`POST /projects/from-deal/{deal_id}`).

---

### Pillar 10: Digital Deal Rooms & Interactive CPQ Proposals
- **White-Labeled Buyer Portals (`/deal-rooms`):**
  - Dedicated web portal per prospect with customer branding, video walkthrough embeds, and executive proposals.
  - Real-time buyer access tracking (alerting sales reps the moment a CFO opens the proposal).
- **Interactive CPQ Pricing Configurator:**
  - Dynamic tier selectors (Starter, Growth, Enterprise), volume sliders, and optional add-on checkboxes recalculating net contract value in real time.

---

### Pillar 11: Pan-India Legal Aadhaar OTP E-Signature
- **Legally Binding Electronic Signatures:**
  - Integrates UIDAI / Leegality Aadhaar OTP workflow complying with the Indian Information Technology Act (2000).
  - Digital certificate generation with SHA-256 cryptographic verification and audit log.

---

### Pillar 12: Enterprise Razorpay Payments & Subscriptions Architecture
- **Instant B2B Checkout & Modal (`/commerce`):**
  - UPI QR codes, Google Pay/PhonePe, Netbanking, Corporate Credit Cards, and recurring subscription mandates.
  - Multi-tenant BYO keys loaded securely per tenant from `TenantIntegrationCredential` with seamless sandbox simulation fallback.
  - Interactive Razorpay Checkout Modal supporting 1-click test simulation authorization, dynamic `checkout.js` loading, and live gateway popups.
- **Dedicated Commerce Razorpay Endpoints:**
  - `POST /commerce/razorpay/order`: Rupee-to-paise conversion ($INR \times 100$), receipt numbering, notes tagging.
  - `POST /commerce/razorpay/verify-payment`: Validates HMAC-SHA256 signature ($order\_id + '|' + payment\_id$), transitions invoice to `paid`, sets `paid_at`, updates associated Quote, logs CRM timeline `Activity`.
  - `POST /commerce/razorpay/payment-link`: Generates hosted dynamic link (`rzp.io/...`) with SMS/WhatsApp notifications and automated reminder dispatch.
  - `POST /commerce/razorpay/subscription`: Creates recurring subscription plans & e-mandates for retainers and ARR contracts.
  - `POST /commerce/razorpay/refund`: Full and partial refund processing with invoice ledger annotation.
- **Cryptographic Webhook Verification:**
  - HMAC-SHA256 signature verification (`X-Razorpay-Signature`) against tenant's webhook secret preventing spoofed callbacks.
  - Automatic invoice status reconciliation upon payment settlement (`order.paid`, `payment.captured`, `subscription.charged`).
- **Platform InsightPilots SaaS Subscription Upgrades (`/settings/billing`):**
  - Tenant upgrades to Starter, Growth, and Enterprise plans via `POST /billing/razorpay/create-order` and `POST /billing/razorpay/verify-payment`.
- **Deal Room Payment Collection (`/deal-rooms`):**
  - 1-click `"⚡ Collect via Razorpay"` generates dynamic hosted checkout links directly from contracted digital sales rooms.

---

### Pillar 13: Customer Success, SLAs & Traditional Helpdesk Tickets
- **Traditional Support Helpdesk (`/customers` & `/portals`):**
  - Ticket management interface with priority filters (`Urgent`, `High`, `Normal`, `Low`) and statuses (`Open`, `In Progress`, `Pending`, `Resolved`).
  - Active SLA countdown clocks tracking First Response and Resolution time limits (Urgent: 4h, High: 12h, Medium: 48h).
  - **Automated Lifecycle Email Notifications (Traditional Enterprise Behavior):**
    - **Ticket Creation Acknowledgment:** Automatically sends formatted branded confirmation email to customer contact with SLA timer and tracking link.
    - **Agent Reply Dispatch:** Whenever a support rep posts a public update, the response is automatically emailed to `ticket.contact_email`.
    - **Ticket Resolution & CSAT Rating:** Sends resolution confirmation email with interactive 1-click CSAT rating links (5/5 Excellent, 3/5 Satisfactory).
- **Client Collaboration Portal (`/portals`):**
  - External self-service hub where customers view deliverables, track open tickets, submit new inquiries, and inspect paid invoice receipts.

---

### Pillar 14: 90/60/30-Day Customer Renewals & ARR Retention
- **Contract Renewal Surveillance (`/renewals`):**
  - Automated tracking of upcoming contract expiration dates categorized into 90-day, 60-day, and 30-day cohorts.
- **Health-Driven Churn Warning:**
  - Identifies at-risk accounts based on unresolved support tickets, declining usage, or overdue invoice balances.
  - Automated 1-click renewal contract dispatch and upsell proposals.

---

### Pillar 15: Universal Search & Omnipresent Ask AI Co-Builder
- **8-Dimensional Universal Search (`Cmd+K` / `Ctrl+K`):**
  - Searches Leads, Contacts, Deals, Projects, Tasks, Invoices, Ad Campaigns, Bot Flows, and Support Tickets in <10ms.
  - Natural language intent detection (`overdue`, `due`, `customers`, `sprint`, `whatsapp`, `ads`).
- **Omnipresent "Ask AI" Co-Builder Modal:**
  - Embedded into CRM, Projects, Studio, and Advertising workspaces.
  - Generates 6-stage sales journeys, 3-phase sprint plans with 5 prioritized tasks, WhatsApp bot flows, and high-CTR Google/Meta ad copy on the fly.

---

## Section 2: Complete UI Screen Inventory & Component Directory

### Master Route Inventory (50+ Pages)

| Route | Workspace / Title | Core Purpose & Primary Components |
|---|---|---|
| `/` | System Landing / Root | Authentication gate, redirect to Dashboard or Login |
| `/login` | Authentication Portal | Email/password login, JWT issue, tenant context initialization |
| `/register` | Organization Registration | Tenant organization creation, initial admin account setup |
| `/dashboard` | Executive GTM Workspace | Global pipeline overview, revenue KPIs, quick action cards |
| `/prospecting` | Multi-Source Prospector | Hyperlocal industrial radius search, MCA21 cross-check, Apollo enrichment |
| `/signals` | Market Signals & GSTIN Radar | 24/7 web crawlers, real-time GSTIN incorporations, 1-click auto-reach |
| `/market-intelligence` | Intelligence Feed | News, tenders, executive departures, CPPP tender gazettes |
| `/leads/[id]` | Unified Lead 360 Dossier | Company intelligence, direct email composer, meetings, MoM, Tesseract OCR ledger, PDF export |
| `/crm` | Sales Pipeline & Deals | Kanban board, stage-gate forecasting, MEDDIC opportunity scoring, AI Co-Builder |
| `/deal-rooms` | Digital Deal Rooms & CPQ | White-labeled buyer portals, interactive pricing tiers, Aadhaar e-sign |
| `/telephony` | Voice, WebCalling & Sarvam AI | In-browser WebRTC softphone, Click-to-Call link engine, Sarvam Indic AI voice agents (8 languages), carrier dialer (Twilio/Exotel), call recordings vault |
| `/call/[id]` | Public Buyer WebCalling Portal | Direct in-browser WebRTC audio calling room for buyers, zero phone charges, OPUS HD audio, end-to-end encryption |
| `/studio` | OmniFlow Bot & Template Studio | Meta WhatsApp template studio, visual responsive email builder, PulseFlow bot node flow OS, live smartphone emulator |
| `/omnichannel` | Unified Social Inbox | WhatsApp, Instagram, LinkedIn, and Email consolidated communication streams |
| `/followups` | Sequences & Deliverability | Multi-step outreach sequences, email tracking, bounce diagnostics |
| `/projects` | ClickUp-Grade Delivery Kanban | Sprint Kanban board, task chat threads with `@mentions`, milestone roadmaps |
| `/customers` | Customer Success & Helpdesk | Ticket queue, SLA countdown clocks, account health telemetry |
| `/renewals` | 90/60/30-Day Renewals | Contract expiration tracking, churn risk warning, upsell proposals |
| `/commerce` | Razorpay Billing & Payments | Instant checkout links, UPI mandates, payment settlement reconciliation |
| `/advertising` | Ad Acquisition & Attribution | Google & Meta ads sync, lead capture web forms, webhook simulator |
| `/analytics` | RevOps Intelligence & Analyst | Multi-touch revenue attribution, "Ask InsightPilots" natural language analyst |
| `/automation` | Background Automations | Scheduled workflows, trigger conditions, webhook dispatchers |
| `/settings` | Central Settings Gateway | Navigation hub for tenant settings, team, and security |
| `/settings/integrations`| BYO Credentials Vault | Encrypted tenant-specific API key vault for all third-party services |
| `/settings/privileges` | RBAC & Permissions Hub | Role presets (`Owner`, `Admin`, `Manager`, `Sales Rep`, `Viewer`), feature toggles |
| `/settings/team` | Team Member Management | User invites, role assignments, seat management |
| `/settings/billing` | SaaS Subscription Management | InsightPilots subscription tier, usage quotas, invoice history |
| `/settings/email-accounts` | Email Inboxes | SMTP/IMAP configurations, Google Workspace OAuth, Microsoft Graph |
| `/settings/health` | System Diagnostics | Redis, Postgres, Celery worker health status, container telemetry |
| `/settings/organization` | Organization Profile | Company name, logo, default currency, time zone |

---

## Section 3: End-to-End User Personas & Journey Flows

```mermaid
sequenceDiagram
    autonumber
    actor Partner as Tenant Admin / Reseller
    actor SDR as Sales Representative
    actor Finance as Finance / Operations
    actor Buyer as Client / Buyer
    actor Engine as InsightPilots Central Engine

    Note over Partner,Engine: 1. Setup & Tenant Onboarding
    Partner->>Engine: Logs in, inputs BYO API Keys (Meta, Sarvam AI, Razorpay)
    Partner->>Engine: Allocates Team Privileges & Roles

    Note over SDR,Engine: 2. Account Prospecting & Outreach
    Engine->>SDR: Alerts on newly incorporated GSTIN in Peenya
    SDR->>Engine: Clicks 1-Click "Auto-Reach" (Sarvam AI Hindi Call + WhatsApp)
    Engine->>Buyer: Dispatches Sarvam AI Voice Call & WhatsApp Pilot Offer
    Buyer-->>Engine: Agrees to 15-minute walkthrough

    Note over SDR,Buyer: 3. Demo, Proposal & Deal Room
    SDR->>Engine: Drags opportunity to "Proposal & CPQ" in CRM
    SDR->>Buyer: Sends White-Labeled Deal Room Link
    Buyer->>Engine: Toggles Enterprise Tier, reviews terms, e-signs with Aadhaar OTP
    Buyer->>Engine: Pays via Razorpay UPI QR

    Note over Finance,Engine: 4. Financial Auditing & OCR
    Finance->>Engine: Batch-uploads signed vendor contracts & invoices
    Engine->>Engine: Tesseract OCR extracts GSTIN, amounts & updates Lead records
    Finance->>Engine: Downloads certified Statement of Account PDF

    Note over SDR,Engine: 5. Handover & Delivery
    Engine->>Engine: Closed-Won deal spawns Delivery Project & Sprint Tasks
    SDR->>Engine: Posts handover notes in Task Chat (@mentioning delivery lead)
```

---

### Journey 1: The SaaS Customer / Partner Reseller Onboarding Flow
1. **Sign-up & Multi-Tenant Provisioning:**
   - Navigates to `/register` $\rightarrow$ enters company name, domain, admin email, password.
   - System atomically provisions an isolated `Organization` row and seeds initial CRM pipelines, default bot flows, and role templates.
2. **BYO Credentials Configuration:**
   - Admin visits `/settings/integrations`.
   - Adds organization-specific API keys for Sarvam AI, Meta Cloud WhatsApp, Google Ads, and Razorpay.
   - Keys are encrypted with Fernet AES-256 and stored in `TenantIntegrationCredential`.
3. **Privilege Allocation:**
   - Visits `/settings/privileges` to configure what sales reps and managers can view or execute.

---

### Journey 2: The High-Velocity SDR Lead Generation & Indic Voice Flow
1. **Radar Surveillance:**
   - SDR opens `/signals` $\rightarrow$ reviews real-time GSTIN incorporations from the Peenya industrial hub.
2. **Instant Multi-Channel Outreach:**
   - Clicks `"Auto-Reach"` on the new lead.
   - System triggers an autonomous Sarvam AI voice agent in Hindi (`hi-IN`) and sends a Meta-approved WhatsApp template with interactive buttons.
3. **Live Softphone Follow-Up:**
   - SDR opens `/telephony` softphone, connects to browser WebRTC, and conducts discovery calls with real-time transcription.
4. **CRM Pipeline Movement:**
   - SDR opens `/crm`, drags the lead into `"Discovery Completed"`, review opportunity scores, and triggers the Ask AI Co-Builder for recommended pitch strategies.

---

### Journey 3: The SME Commercial Finance & Invoice Ledger Flow
1. **Multi-Document Ingestion:**
   - Finance team visits Lead Profile at `/leads/[id]#ocr`.
   - Selects document type (`invoice`, `ledger`) and batch-uploads 5 scanned PDF and JPEG invoices.
2. **Tesseract OCR Extraction:**
   - Tesseract OCR v5.5 (`eng+hin`) parses Indian GSTINs, invoice numbers, tax totals, and payment due dates.
   - Autonomous agent computes cumulative invoiced volume, total outstanding balance, and determines financial health (`CRITICAL OVERDUE`, `ACTIVE EXPOSURE`, `HEALTHY`).
3. **Lead Record Auto-Sync:**
   - `Lead.revenue` and `Lead.extra['outstanding_amount']` automatically update; audit record logged to Activity timeline.
4. **Certified Statement Export:**
   - Finance clicks `"📥 Export Ledger PDF"`.
   - ReportLab renders a certified, publication-grade Statement of Account with cryptographic digital seal for immediate customer dispatch.

---

### Journey 4: The Delivery Manager & Sprint Kanban Flow
1. **Closed-Won Handover:**
   - When a deal is marked "Closed Won" in `/crm`, InsightPilots automatically spawns a `DeliveryProject` in `/projects`.
2. **Agile Sprint Execution:**
   - Delivery lead reviews Kanban columns (`Backlog`, `To Do`, `In Progress`, `Review & QA`, `Done`).
   - Uses the Ask AI Co-Builder to generate milestone breakdowns and prioritized sprint tasks.
3. **Collaborative Task Chat:**
   - Team members exchange updates directly within task cards using `@mention` tags, keeping delivery notes attached to the client record.

---

### Journey 5: The External Buyer Closing Flow
1. **Deal Room Discovery:**
   - Buyer receives an interactive white-labeled link (`/deal-rooms/[slug]`).
2. **CPQ Pricing Configuration:**
   - Buyer reviews executive summary, toggles contract tiers, and selects desired hardware units.
3. **Aadhaar OTP E-Sign:**
   - Buyer executes legal signature verified via Aadhaar OTP with SHA-256 tamper-evident seal.
4. **Instant Razorpay Checkout:**
   - Buyer scans dynamic UPI QR code or inputs corporate credit card.
   - Webhook reconciles payment immediately and notifies the sales team.

---

## Section 4: Current UI/UX Flow Audit & Gap Analysis

While InsightPilots possesses exceptional backend depth, an audit of the current user interface reveals specific flow friction points:

1. **Navigation Hierarchy Density:**
   - With 20+ top-level sidebar items, users can experience cognitive overload. Related tools (e.g. Prospecting, Signals, and Market Intelligence) are separated across distinct top-level links rather than grouped into unified workspaces.
2. **Disparate Financial Touchpoints:**
   - Financial operations were distributed between Commercial 360, Razorpay Commerce, and Document OCR. (Resolved with the new SME Financial Intelligence Ribbon and 1-click Ledger PDF export).
3. **Settings Fragmentation:**
   - Settings are spread across 9 individual sub-routes (`/settings/integrations`, `/settings/privileges`, `/settings/team`, `/settings/email-accounts`, etc.). A unified tabbed settings console improves navigation efficiency.
4. **Universal AI Accessibility:**
   - The Ask AI Co-Builder is currently modal-based. Elevating it into a persistent floating command dock or universal keyboard shortcut increases daily active engagement.

---

## Section 5: The InsightPilots Next-Gen UI Flow Architecture & Improvement Roadmap

To make InsightPilots intuitive, scalable, and visually elite, we structure the UI flow into **5 Consolidated Navigation Hubs**:

```mermaid
flowchart TD
    subgraph Hub1["1. Acquisition Hub"]
        A1["Account Prospector (Maps + Apollo)"]
        A2["Signal Radar & GSTIN Incorporations"]
        A3["Ad Acquisition & Inbound Web Forms"]
    end

    subgraph Hub2["2. Conversion Hub"]
        B1["CRM Pipeline & Opportunity Scoring"]
        B2["Lead 360 Dossier & Financial Ledger"]
        B3["Voice Telephony & Sarvam Indic AI"]
        B4["Digital Deal Rooms & CPQ E-Sign"]
    end

    subgraph Hub3["3. Studio & Omnichannel Hub"]
        C1["PulseFlow Conversational Bot OS & Chat Simulator"]
        C2["Meta Cloud WhatsApp Templates"]
        C3["Drag-and-Drop Visual Email Builder"]
        C4["Unified Social Inbox (WhatsApp/Email/LinkedIn)"]
    end

    subgraph Hub4["4. Operations & Retention Hub"]
        D1["ClickUp-Grade Project & Sprint Kanban"]
        D2["Customer SLA Support Ticketing"]
        D3["90/60/30-Day Contract Renewals"]
        D4["Razorpay Payments & Subscriptions"]
    end

    subgraph Hub5["5. Universal Platform & AI"]
        E1["Universal 8D Search (Cmd+K)"]
        E2["Omnipresent Ask AI Co-Builder Dock"]
        E3["Unified Settings Console (BYO Vault + RBAC)"]
    end
```

### Specific UI/UX Improvements to Implement:

1. **Unified 5-Hub Sidebar:**
   - Group the navigation bar into **Acquisition**, **Conversion**, **Studio & Inbox**, **Operations**, and **Settings**.
   - Collapsible sub-menus preserve screen real estate while keeping all 25+ workflows accessible in 1 click.
2. **Contextual Command Palette Breadcrumbs (`Cmd+K`):**
   - Provide visual tab pills directly inside the Command Palette (`[All]`, `[Leads]`, `[Deals]`, `[Invoices]`, `[Projects]`, `[Bots]`, `[Ads]`) allowing users to instantly filter cross-entity results.
3. **Omnipresent AI Command Dock:**
   - Add a persistent quick-action trigger in the bottom-right corner of every workspace, pre-populated with context-aware prompts (e.g. when on `/crm`, suggests *"Build a 6-stage fleet pipeline"*).
4. **Unified Settings Console:**
   - Consolidate all 9 settings sub-pages into a single master layout with left-hand tabbed navigation (`Integrations Vault`, `Privileges & RBAC`, `Team`, `Email Inboxes`, `Billing`, `Health`).
5. **Universal Toast & Notification System:**
   - Standardize notification feedback (e.g. *"Tesseract OCR completed 3 invoices"*, *"Sarvam AI call dispatched in Hindi"*, *"Ledger PDF downloaded"*) using smooth sliding toasts.

---

## Conclusion & Implementation Guide

This blueprint captures every feature, backend capability, and frontend touchpoint within InsightPilots. Use this document as the reference architecture when implementing UI flow harmonizations, designing user onboarding walk-throughs, and pitching InsightPilots to enterprise B2B customers and partner resellers.
