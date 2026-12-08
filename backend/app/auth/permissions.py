"""Central RBAC, Privilege Allocation, and Permission Registry for InsightPilots.

Provides granular module capability definitions, default role presets,
data scope definitions, and resolution logic for per-user access control.
"""
from typing import Any


SYSTEM_PERMISSION_MODULES = [
    {
        "id": "crm",
        "name": "CRM & Account 360",
        "icon": "building",
        "description": "Lead lifecycle, company hierarchies, contact management, and deal stages.",
        "permissions": [
            {
                "key": "crm.view",
                "label": "View Leads & Accounts",
                "description": "View CRM accounts, lead records, and contact rosters.",
                "level": "read",
            },
            {
                "key": "crm.create_edit",
                "label": "Create & Update Leads",
                "description": "Create new leads, edit stages, update custom fields, and log activities.",
                "level": "write",
            },
            {
                "key": "crm.assign",
                "label": "Re-assign Account Ownership",
                "description": "Change account owners and delegate leads across team members.",
                "level": "write",
            },
            {
                "key": "crm.export",
                "label": "Export Data (CSV / Excel)",
                "description": "Download filtered account lists, contact emails, and phone numbers.",
                "level": "admin",
            },
            {
                "key": "crm.delete",
                "label": "Delete Leads & Contacts",
                "description": "Permanently delete lead records, contacts, and opportunities.",
                "level": "destructive",
            },
        ],
    },
    {
        "id": "prospecting",
        "name": "Multi-Source Prospector & Geo-Radar",
        "icon": "target",
        "description": "Internal lead gen engine: Google Maps, Apollo, Tracxn, Clay Waterfall & OSINT.",
        "permissions": [
            {
                "key": "prospecting.google_maps",
                "label": "Google Maps Geo-Prospector",
                "description": "Scan physical industrial corridors, radius geocoding, and business discovery.",
                "level": "read",
            },
            {
                "key": "prospecting.apollo",
                "label": "Apollo B2B Buying Committee",
                "description": "Query 73M+ decision makers, direct dials, and verified emails.",
                "level": "read",
            },
            {
                "key": "prospecting.tracxn",
                "label": "Tracxn Venture Radar",
                "description": "Track Series A/B/C rounds, cap tables, valuations, and institutional investors.",
                "level": "read",
            },
            {
                "key": "prospecting.clay_waterfall",
                "label": "Clay Waterfall Enrichment",
                "description": "Execute 5-stage cascading enrichment with MX/SPF deliverability checks.",
                "level": "write",
            },
            {
                "key": "prospecting.osint",
                "label": "OSINT Corporate & Regulatory Gateway",
                "description": "Scrape official MCA21 CIN, GSTIN, ZaubaCorp, and Director DIN filings.",
                "level": "read",
            },
            {
                "key": "prospecting.batch_import",
                "label": "1-Click Batch CRM Import",
                "description": "Directly batch-import discovered prospects into CRM leads & contacts.",
                "level": "write",
            },
        ],
    },
    {
        "id": "omnichannel",
        "name": "Omnichannel Inbox & Live Messaging",
        "icon": "message-square",
        "description": "Unified 3-panel threads across Email, WhatsApp Business API, and LinkedIn.",
        "permissions": [
            {
                "key": "omnichannel.view",
                "label": "View Omnichannel Threads",
                "description": "Read all customer conversations across Email, WhatsApp, and LinkedIn.",
                "level": "read",
            },
            {
                "key": "omnichannel.send_email",
                "label": "Send Direct Emails",
                "description": "Dispatch single and sequence emails via connected Gmail / Outlook mailboxes.",
                "level": "write",
            },
            {
                "key": "omnichannel.send_whatsapp",
                "label": "Send WhatsApp Cloud HSM Messages",
                "description": "Broadcast pre-approved Meta WhatsApp templates and interactive buttons.",
                "level": "write",
            },
            {
                "key": "omnichannel.send_linkedin",
                "label": "Send LinkedIn InMail",
                "description": "Trigger automated connection requests and personalized InMail touchpoints.",
                "level": "write",
            },
            {
                "key": "omnichannel.edit_lead_360",
                "label": "Modify Lead 360 from Inbox",
                "description": "Update company notes, pipeline stages, and contact info inside the drawer.",
                "level": "write",
            },
        ],
    },
    {
        "id": "intelligence",
        "name": "Autonomous Market Intelligence & Signal Radar",
        "icon": "activity",
        "description": "Background surveillance, competitor monitoring, cited research, and trigger radar.",
        "permissions": [
            {
                "key": "intelligence.view_reports",
                "label": "View Intelligence & Research Dossiers",
                "description": "Read evidence-grounded company profiles, executive bios, and MEDDIC summaries.",
                "level": "read",
            },
            {
                "key": "intelligence.run_research",
                "label": "Trigger Autonomous Research Jobs",
                "description": "Launch deep-dive web crawlers and financial filing extractors on target accounts.",
                "level": "write",
            },
            {
                "key": "intelligence.signals_radar",
                "label": "Signal Radar & Competitor Surveillance",
                "description": "Monitor executive job changes, MCA filings, tender awards, and competitor renewals.",
                "level": "read",
            },
        ],
    },
    {
        "id": "deal_rooms",
        "name": "Digital Sales Rooms & Mutual Action Plans",
        "icon": "briefcase",
        "description": "Interactive buyer collaboration portals, milestone checklists, and e-sign contracts.",
        "permissions": [
            {
                "key": "deal_rooms.create",
                "label": "Generate Digital Deal Rooms",
                "description": "Provision interactive client deal portals for proposal stage opportunities.",
                "level": "write",
            },
            {
                "key": "deal_rooms.edit_map",
                "label": "Edit Mutual Action Plans (MAP)",
                "description": "Add milestone checklists, legal redline targets, and stakeholder assignments.",
                "level": "write",
            },
            {
                "key": "deal_rooms.view_telemetry",
                "label": "View Buyer Engagement Telemetry",
                "description": "See exact dwell time per pricing page, forward chains, and stakeholder opens.",
                "level": "read",
            },
            {
                "key": "deal_rooms.request_esign",
                "label": "Request Legal e-Signatures",
                "description": "Dispatch binding Leegality Aadhaar or DocuSign digital envelopes.",
                "level": "write",
            },
        ],
    },
    {
        "id": "commerce",
        "name": "Commerce, CPQ & Dynamic Pricebooks",
        "icon": "shopping-bag",
        "description": "Quotations, GST e-invoices, dual-currency catalog, and payment collection links.",
        "permissions": [
            {
                "key": "commerce.create_quote",
                "label": "Generate CPQ Quotations",
                "description": "Create formal estimates, price proposals, and line-item configurations.",
                "level": "write",
            },
            {
                "key": "commerce.apply_discounts",
                "label": "Approve Pricing Discounts & Margin Overrides",
                "description": "Exceed standard discount thresholds and approve custom payment terms.",
                "level": "admin",
            },
            {
                "key": "commerce.generate_invoice",
                "label": "Issue GST e-Invoices & Payment Links",
                "description": "Generate statutory GST tax invoices and Razorpay/Stripe checkout links.",
                "level": "write",
            },
        ],
    },
    {
        "id": "telephony",
        "name": "Telephony, Meetings & AI Transcripts",
        "icon": "phone",
        "description": "VoIP calling, calendar sync, automatic recording, and MEDDIC/BANT auto-fill.",
        "permissions": [
            {
                "key": "telephony.make_calls",
                "label": "Place Outbound VoIP Calls",
                "description": "Click-to-call leads via Twilio / Exotel cloud telephony bridge.",
                "level": "write",
            },
            {
                "key": "telephony.view_transcripts",
                "label": "Access Call Audio & AI Transcripts",
                "description": "Listen to call recordings, view transcripts, and read MEDDIC meeting notes.",
                "level": "read",
            },
        ],
    },
    {
        "id": "analytics",
        "name": "Executive BI & Revenue Analytics",
        "icon": "pie-chart",
        "description": "Predictive deal risk, AI commit forecasts, velocity cohorts, and rep leaderboards.",
        "permissions": [
            {
                "key": "analytics.view_dashboard",
                "label": "View Revenue Analytics & Slippage Warnings",
                "description": "Access macro revenue dashboards, pipeline velocity, and deal risk alerts.",
                "level": "read",
            },
            {
                "key": "analytics.custom_reports",
                "label": "Build Custom Cohort & Rep Performance Reports",
                "description": "Create custom revenue cuts, rep quota tracking, and CAC/LTV models.",
                "level": "admin",
            },
        ],
    },
    {
        "id": "admin",
        "name": "Central Administration & Security",
        "icon": "shield",
        "description": "User privileges, team management, integrations, billing, and system health.",
        "permissions": [
            {
                "key": "admin.manage_team",
                "label": "Manage Team & Invitations",
                "description": "Invite new teammates, remove inactive members, and view roster.",
                "level": "admin",
            },
            {
                "key": "admin.manage_privileges",
                "label": "Allocate User Privileges (Central RBAC)",
                "description": "Configure granular module privileges and data scopes for any user.",
                "level": "admin",
            },
            {
                "key": "admin.manage_integrations",
                "label": "Manage Integrations & API Keys",
                "description": "Configure CRM sync, Tally/Zoho ERP connectors, and WhatsApp webhook credentials.",
                "level": "admin",
            },
            {
                "key": "admin.manage_billing",
                "label": "Manage Billing, Tiers & Seats",
                "description": "Upgrade subscription tier, purchase additional seats, and download tax invoices.",
                "level": "admin",
            },
            {
                "key": "admin.system_health",
                "label": "Inspect System Health & Telemetry",
                "description": "View Celery queue depth, Redis broker, and background job logs.",
                "level": "admin",
            },
        ],
    },
]

# Extract flat list of all valid permission keys
ALL_PERMISSION_KEYS = [
    perm["key"]
    for mod in SYSTEM_PERMISSION_MODULES
    for perm in mod["permissions"]
]

# Role Presets Baseline Configurations
ROLE_PRESETS: dict[str, dict[str, Any]] = {
    "owner": {
        "title": "Organization Owner / Super Admin",
        "badge_color": "#4338ca",
        "badge_bg": "#eef2ff",
        "description": "Full unconstrained administrative authority across every single module, billing, and security settings.",
        "data_scope": "org_wide",
        "permissions": {key: True for key in ALL_PERMISSION_KEYS},
    },
    "admin": {
        "title": "Administrator / RevOps Director",
        "badge_color": "#065f46",
        "badge_bg": "#ecfdf5",
        "description": "Full access to all CRM, prospecting, omnichannel, and operational workflows; cannot delete org or transfer ownership.",
        "data_scope": "org_wide",
        "permissions": {
            key: True
            for key in ALL_PERMISSION_KEYS
            if key not in ("crm.delete",)
        },
    },
    "manager": {
        "title": "Sales Manager / Team Lead",
        "badge_color": "#1e40af",
        "badge_bg": "#dbeafe",
        "description": "Manages department pipeline, team deal rooms, quotations, and rep performance analytics.",
        "data_scope": "team",
        "permissions": {
            "crm.view": True,
            "crm.create_edit": True,
            "crm.assign": True,
            "crm.export": True,
            "crm.delete": False,
            "prospecting.google_maps": True,
            "prospecting.apollo": True,
            "prospecting.tracxn": True,
            "prospecting.clay_waterfall": True,
            "prospecting.osint": True,
            "prospecting.batch_import": True,
            "omnichannel.view": True,
            "omnichannel.send_email": True,
            "omnichannel.send_whatsapp": True,
            "omnichannel.send_linkedin": True,
            "omnichannel.edit_lead_360": True,
            "intelligence.view_reports": True,
            "intelligence.run_research": True,
            "intelligence.signals_radar": True,
            "deal_rooms.create": True,
            "deal_rooms.edit_map": True,
            "deal_rooms.view_telemetry": True,
            "deal_rooms.request_esign": True,
            "commerce.create_quote": True,
            "commerce.apply_discounts": True,
            "commerce.generate_invoice": True,
            "telephony.make_calls": True,
            "telephony.view_transcripts": True,
            "analytics.view_dashboard": True,
            "analytics.custom_reports": True,
            "admin.manage_team": True,
            "admin.manage_privileges": False,
            "admin.manage_integrations": False,
            "admin.manage_billing": False,
            "admin.system_health": False,
        },
    },
    "rep": {
        "title": "Account Executive (AE / Closer)",
        "badge_color": "#92400e",
        "badge_bg": "#fef3c7",
        "description": "Focused on executing pipeline, customer outreach, deal room presentations, and closing deals.",
        "data_scope": "org_wide",
        "permissions": {
            "crm.view": True,
            "crm.create_edit": True,
            "crm.assign": False,
            "crm.export": False,
            "crm.delete": False,
            "prospecting.google_maps": True,
            "prospecting.apollo": True,
            "prospecting.tracxn": False,
            "prospecting.clay_waterfall": False,
            "prospecting.osint": True,
            "prospecting.batch_import": True,
            "omnichannel.view": True,
            "omnichannel.send_email": True,
            "omnichannel.send_whatsapp": True,
            "omnichannel.send_linkedin": True,
            "omnichannel.edit_lead_360": True,
            "intelligence.view_reports": True,
            "intelligence.run_research": True,
            "intelligence.signals_radar": True,
            "deal_rooms.create": True,
            "deal_rooms.edit_map": True,
            "deal_rooms.view_telemetry": True,
            "deal_rooms.request_esign": True,
            "commerce.create_quote": True,
            "commerce.apply_discounts": False,
            "commerce.generate_invoice": True,
            "telephony.make_calls": True,
            "telephony.view_transcripts": True,
            "analytics.view_dashboard": True,
            "analytics.custom_reports": False,
            "admin.manage_team": False,
            "admin.manage_privileges": False,
            "admin.manage_integrations": False,
            "admin.manage_billing": False,
            "admin.system_health": False,
        },
    },
    "sdr": {
        "title": "Business Development / SDR Prospector",
        "badge_color": "#6b21a8",
        "badge_bg": "#f3e8ff",
        "description": "High-velocity outbound engine: Hyperlocal Maps, Apollo, Tracxn, Clay Waterfall, and cold outreach.",
        "data_scope": "own_only",
        "permissions": {
            "crm.view": True,
            "crm.create_edit": True,
            "crm.assign": False,
            "crm.export": False,
            "crm.delete": False,
            "prospecting.google_maps": True,
            "prospecting.apollo": True,
            "prospecting.tracxn": True,
            "prospecting.clay_waterfall": True,
            "prospecting.osint": True,
            "prospecting.batch_import": True,
            "omnichannel.view": True,
            "omnichannel.send_email": True,
            "omnichannel.send_whatsapp": True,
            "omnichannel.send_linkedin": True,
            "omnichannel.edit_lead_360": True,
            "intelligence.view_reports": True,
            "intelligence.run_research": True,
            "intelligence.signals_radar": True,
            "deal_rooms.create": False,
            "deal_rooms.edit_map": False,
            "deal_rooms.view_telemetry": False,
            "deal_rooms.request_esign": False,
            "commerce.create_quote": False,
            "commerce.apply_discounts": False,
            "commerce.generate_invoice": False,
            "telephony.make_calls": True,
            "telephony.view_transcripts": False,
            "analytics.view_dashboard": False,
            "analytics.custom_reports": False,
            "admin.manage_team": False,
            "admin.manage_privileges": False,
            "admin.manage_integrations": False,
            "admin.manage_billing": False,
            "admin.system_health": False,
        },
    },
    "read_only": {
        "title": "Auditor / Read-Only Analyst",
        "badge_color": "#334155",
        "badge_bg": "#f1f5f9",
        "description": "Read-only surveillance across CRM, reports, and deal velocity. All dispatch and mutating actions blocked.",
        "data_scope": "org_wide",
        "permissions": {
            key: ("view" in key or "read" in key or "signals" in key or "telemetry" in key)
            for key in ALL_PERMISSION_KEYS
        },
    },
    "custom": {
        "title": "Custom Bespoke Configuration",
        "badge_color": "#0284c7",
        "badge_bg": "#e0f2fe",
        "description": "Tailored permission set configured individually by the Organization Admin.",
        "data_scope": "own_only",
        "permissions": {},
    },
}

DATA_SCOPE_DEFINITIONS = [
    {
        "id": "org_wide",
        "name": "Organization-Wide (360° Omniscient)",
        "icon": "globe",
        "badge": "Full Org View",
        "description": "Member can view and interact with all accounts, revenue pipeline, deals, and activities across every team member in the tenant.",
    },
    {
        "id": "team",
        "name": "Department / Team Scope",
        "icon": "users",
        "badge": "Team Filtered",
        "description": "Member can view accounts, opportunities, and activities owned by themselves or colleagues in their assigned team.",
    },
    {
        "id": "own_only",
        "name": "Assigned Leads Only (Strict Data Isolation)",
        "icon": "lock",
        "badge": "Strict Privacy",
        "description": "Strict tenant privacy firewall: rep can only view and interact with leads and contacts where they are explicitly designated as the Account Owner.",
    },
]


def get_role_default_permissions(role: str) -> dict[str, bool]:
    """Retrieve baseline permissions dictionary for a designated role."""
    preset = ROLE_PRESETS.get(role.lower(), ROLE_PRESETS["rep"])
    return dict(preset.get("permissions", {}))


def resolve_effective_permissions(member_role: str, user_permissions: dict | None) -> dict[str, bool]:
    """
    Merge the role preset with explicit user overrides.
    Explicit keys in user_permissions take precedence over the role baseline.
    """
    base = get_role_default_permissions(member_role)
    if user_permissions:
        for k, v in user_permissions.items():
            if k in ALL_PERMISSION_KEYS:
                base[k] = bool(v)
    return base


def get_permissions_matrix() -> dict[str, Any]:
    """Structured payload for rendering the central permission management interface."""
    return {
        "modules": SYSTEM_PERMISSION_MODULES,
        "role_presets": ROLE_PRESETS,
        "data_scopes": DATA_SCOPE_DEFINITIONS,
        "total_privileges": len(ALL_PERMISSION_KEYS),
    }
