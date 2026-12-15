import type { IconName } from "../components/ui-icon";

export type WorkspaceNavItem = {
  id: string;
  label: string;
  href: string;
  icon: IconName;
  agentType: string;
  description: string;
  subItems: { href: string; label: string; description: string }[];
};

export const workspaces: WorkspaceNavItem[] = [
  {
    id: "overview",
    label: "Overview",
    href: "/dashboard",
    icon: "grid",
    agentType: "analyst",
    description: "Business activity, connected customer journey and shortcuts",
    subItems: [
      { href: "/dashboard", label: "Overview", description: "Executive summary and workspace activity" },
      { href: "/dashboard#companies", label: "Companies & Contacts", description: "Review companies and contacts" },
      { href: "/pilot", label: "Insight Pilot", description: "Mobile lead search and quick updates" },
    ],
  },
  {
    id: "acquisition",
    label: "Acquisition",
    href: "/prospecting",
    icon: "target",
    agentType: "prospecting",
    description: "Prospect discovery, company intelligence and buying signals",
    subItems: [
      { href: "/prospecting", label: "Find Leads", description: "Discover companies and contacts" },
      { href: "/intelligence", label: "Company Research", description: "Source-grounded account intelligence" },
      { href: "/market-intelligence", label: "Market Research", description: "Industry news and market trends" },
      { href: "/signals", label: "Buying Signals", description: "High-intent signal monitoring" },
    ],
  },
  {
    id: "sales",
    label: "Sales",
    href: "/crm",
    icon: "spark",
    agentType: "sales",
    description: "Pipeline, forecasting, deal rooms and meeting bookings",
    subItems: [
      { href: "/crm", label: "Deals & Forecasts", description: "Pipeline, forecast and deal risks" },
      { href: "/deal-rooms", label: "Deal Rooms", description: "Digital sales rooms and e-sign" },
      { href: "/meetings", label: "Meetings & Bookings", description: "Booking links and meeting notes" },
    ],
  },
  {
    id: "marketing",
    label: "Marketing",
    href: "/advertising",
    icon: "globe",
    agentType: "marketing",
    description: "Campaigns, ad attribution, forms and Bot/Email Studio",
    subItems: [
      { href: "/advertising", label: "Campaigns & Funnel", description: "Google/Meta ads, forms and ROAS funnel" },
      { href: "/landing", label: "Landing Pages", description: "Hosted acquisition pages with lead capture" },
      { href: "/studio", label: "Bot & Email Studio", description: "WhatsApp bots and email templates" },
    ],
  },
  {
    id: "communication",
    label: "Communication",
    href: "/omnichannel",
    icon: "mail",
    agentType: "voice",
    description: "Omnichannel inbox, email sequences and cloud telephony",
    subItems: [
      { href: "/omnichannel", label: "Shared Inbox", description: "WhatsApp, email and social channels" },
      { href: "/followups", label: "Email & Follow-ups", description: "Campaign sequences and reply sync" },
      { href: "/telephony", label: "Calls & AI Voice", description: "PSTN, WebRTC and AI voice assistants" },
    ],
  },
  {
    id: "automation",
    label: "Automation",
    href: "/automation",
    icon: "bolt",
    agentType: "automation",
    description: "Universal event-driven workflows, segments and replay",
    subItems: [
      { href: "/automation", label: "Workflow Engine", description: "Triggers, branches, approvals and replay" },
      { href: "/agents", label: "AI Agents", description: "Configurable agents with real actions, approvals and logs" },
    ],
  },
  {
    id: "operations",
    label: "Operations",
    href: "/projects",
    icon: "file",
    agentType: "project",
    description: "Project delivery, milestones, tasks and profitability",
    subItems: [
      { href: "/projects", label: "Projects & Delivery", description: "Milestones, tasks and finance summary" },
    ],
  },
  {
    id: "finance",
    label: "Finance",
    href: "/commerce",
    icon: "grid",
    agentType: "finance",
    description: "CPQ quotes, tax invoices, payment verification and AR aging",
    subItems: [
      { href: "/commerce", label: "Quotes & Invoices", description: "CPQ, invoicing, payment verification and AR" },
    ],
  },
  {
    id: "support",
    label: "Support",
    href: "/customers",
    icon: "user",
    agentType: "support",
    description: "Helpdesk, knowledge base, incidents, portals and renewals",
    subItems: [
      { href: "/customers", label: "Support & Knowledge Base", description: "Tickets, KB, incidents and feedback" },
      { href: "/renewals", label: "Success & Renewals", description: "Health scores, ARR/MRR and QBRs" },
      { href: "/portals", label: "Client Portals", description: "Customer self-service portal" },
    ],
  },
  {
    id: "intelligence",
    label: "Intelligence",
    href: "/analytics",
    icon: "spark",
    agentType: "supervisor",
    description: "BI reports, cohorts, decision engine and Universal AI layer",
    subItems: [
      { href: "/analytics", label: "BI & Universal AI", description: "Reports, cohorts, decision engine and AI traces" },
    ],
  },
  {
    id: "settings",
    label: "Settings",
    href: "/settings/integrations",
    icon: "shield",
    agentType: "supervisor",
    description: "Connected tools, team roles, billing and system health",
    subItems: [
      { href: "/settings/integrations", label: "Connected Tools", description: "BYO credentials vault & telemetry" },
      { href: "/settings/email-accounts", label: "Email Accounts", description: "Gmail & Outlook senders" },
      { href: "/settings/team", label: "Team & Roles", description: "Member invitations and RBAC" },
      { href: "/settings/privileges", label: "Access Permissions", description: "Role-based access control" },
      { href: "/settings/billing", label: "Billing & Plan", description: "Subscription and usage" },
      { href: "/settings/organization", label: "Company Settings", description: "Workspace profile" },
      { href: "/settings/health", label: "System Health", description: "Runtime diagnostics" },
      { href: "/admin/quality", label: "Quality Registry", description: "Automated feature verification registry" },
      { href: "/zoho", label: "Zoho CRM", description: "Two-way Zoho sync" },
      { href: "/industries", label: "Industry Edition", description: "Industry lifecycle, terminology, fields and modules" },
    ],
  },
];
