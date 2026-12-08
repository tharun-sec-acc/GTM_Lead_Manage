# UI/UX Improvement Plan & Design System Specifications

**Document Version:** 1.0.0  
**Status:** Approved & Implemented  
**Scope:** Global Navigation, Command Palette, Unified Search, Data Presentation & Accessibility

---

## 1. Executive Vision

GTMProspecting has evolved from an ad-hoc MVP to a multi-channel SaaS enterprise platform spanning prospecting, CRM, softphone calling, marketing automation, CPQ commerce, customer 360, and project delivery. 

The goal of this UI/UX implementation is to provide a cohesive, lightning-fast, and distraction-free user experience with:
1. **Unified Global Command Palette (`Ctrl+K` / `Cmd+K`):** Instant keyboard-first navigation and real-time tenant-isolated entity search across leads, contacts, deals, tickets, projects, and invoices.
2. **Deterministic Information Architecture:** Clear separation between operational workspaces (daily execution) and tenant administration (settings, team, billing, health telemetry).
3. **Consistent Micro-Interactions & Loading States:** Live status badges, pulse indicators, responsive layouts, and zero visual layout shifts (CLS).
4. **Accessible WCAG 2.1 AA Compliance:** ARIA combo-boxes, keyboard focus traps, high-contrast labels, and clear hierarchical typography.

---

## 2. Design Tokens & Visual Hierarchy

| Token | Value | Purpose |
| :--- | :--- | :--- |
| **Surface (Primary)** | `#ffffff` | Modals, tables, card backgrounds |
| **Surface (Subtle)** | `#f8fafc` | Input backgrounds, table headers, sidebar active states |
| **Surface (Dark Brand)** | `#0f172a` | Workspace brand header, modal backdrops |
| **Accent Primary** | `#6366f1` / `#4338ca` | Brand highlights, focus states, interactive action triggers |
| **Accent Alert / Error** | `#e11d48` / `#fee2e2` | Urgent tickets, validation errors, destructive actions |
| **Accent Success** | `#059669` / `#d1fae5` | Paid invoices, healthy cluster nodes, active members |
| **Accent Warning** | `#d97706` / `#fef3c7` | Deals in progress, pending approvals, degraded services |
| **Border Neutral** | `#e2e8f0` / `#cbd5e1` | Card dividers, input outlines, table row separators |

---

## 3. Command Palette (`Ctrl+K`) Architecture

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Palette as CommandPalette (React)
    participant Auth as AuthContext
    participant API as Backend (/search)
    participant DB as PostgreSQL 17

    User->>Palette: Press Ctrl+K (or click Quick Search)
    Palette->>User: Display Glassmorphism Modal with Quick Actions
    User->>Palette: Type query ("Acme")
    Palette->>Auth: fetchWithAuth("/search?q=Acme")
    Auth->>API: GET /search?q=Acme (with Bearer Token & Org ID)
    API->>DB: Multi-entity queries WHERE organization_id = ctx.org_id
    DB-->>API: Leads, Contacts, Deals, Tickets, Projects, Invoices
    API-->>Palette: JSON { total: 6, results: [...] }
    Palette->>User: Render categorized result cards with badges
    User->>Palette: ArrowDown + Enter
    Palette->>User: Route to /leads/{id} or /crm or /customers
```

### 3.1 Features Implemented
- **Keyboard Shortcut:** `Ctrl+K` / `Cmd+K` activates the palette from any page; `Escape` closes it.
- **Debounced Fetch:** 220ms debounce prevents unnecessary backend request thrashing.
- **Categorized Results:** Colored badges and intuitive icons for Leads (`🏢`), Contacts (`👤`), Deals (`💼`), Tickets (`🎫`), Projects (`📦`), and Invoices (`📄`).
- **Keyboard Navigation:** Native ArrowUp (`↑`) and ArrowDown (`↓`) navigation with highlighted focus and Enter (`↵`) key routing.
- **Multi-Tenant Security:** All results are scoped strictly to the user's active organization ID, preventing cross-tenant leakage.

---

## 4. Reusable Data Table & Form Standards

To maintain consistency across all modules:
1. **Table Headers:** Sticky uppercase captions (`fontSize: 11px`, `fontWeight: 700`, `letterSpacing: 0.05em`) with sort indicators.
2. **Empty States:** When a table contains zero records, render an illustrative icon, a descriptive explanation, and an actionable call-to-action button (e.g. "Create your first quote").
3. **Optimistic Updates & Feedback:** Interactive toggles (such as system maintenance or sequence enrollments) update state immediately with subtle progress toasts.
4. **Filter & Search Toolbars:** Module headers provide search inputs, status filter chips, and primary action buttons right-aligned.

---

## 5. Mobile & Responsive Layout

- **Mobile Viewports (<768px):** Sidebar collapses into an off-canvas drawer controlled by the hamburger menu icon.
- **Quick Search Button:** Adapts on smaller screens to display the magnifying glass icon and shortcut badge without truncating topbar controls.
- **Command Palette:** Full-width modal on mobile devices with touch-friendly selection targets (`minHeight: 44px`).
