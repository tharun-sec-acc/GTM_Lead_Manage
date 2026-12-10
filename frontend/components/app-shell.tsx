"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import BrandLink from "./brand-link";
import UiIcon, { type IconName } from "./ui-icon";
import ProductSelector from "./product-selector";
import CommandPalette from "./command-palette";
import { useAuth } from "../lib/auth-context";
import { getApiBase } from "../lib/api-config";

type WorkspaceNavItem = {
  id: string;
  label: string;
  href: string;
  icon: IconName;
  agentType: string;
  description: string;
  subItems: { href: string; label: string; description: string }[];
};

const workspaces: WorkspaceNavItem[] = [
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
    ],
  },
];

function initialsOf(name: string | undefined) {
  if (!name) return "SG";
  const parts = name.trim().split(/\s+/).filter(Boolean).slice(0, 2);
  const initials = parts.map(part => part[0]?.toUpperCase() ?? "").join("");
  return initials || "SG";
}

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { user, organization, organizations, logout, switchOrganization } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const [orgDropdownOpen, setOrgDropdownOpen] = useState(false);
  const [unreadAlertsCount, setUnreadAlertsCount] = useState<number>(0);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [aiOpen, setAiOpen] = useState(false);
  const [aiPrompt, setAiPrompt] = useState("");
  const [aiLoading, setAiLoading] = useState(false);
  const [aiReply, setAiReply] = useState<string | null>(null);
  const orgDropdownRef = useRef<HTMLDivElement>(null);

  // Close organization dropdown on outside click
  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (orgDropdownRef.current && !orgDropdownRef.current.contains(e.target as Node)) {
        setOrgDropdownOpen(false);
      }
    };
    if (orgDropdownOpen) {
      document.addEventListener("mousedown", handleOutsideClick);
    }
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, [orgDropdownOpen]);

  // Global shortcut: Ctrl+K or Cmd+K opens Command Palette
  useEffect(() => {
    const handleGlobalKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
      }
    };
    const handleOpenPaletteEvent = () => setPaletteOpen(true);

    window.addEventListener("keydown", handleGlobalKeyDown);
    window.addEventListener("open-command-palette", handleOpenPaletteEvent);
    return () => {
      window.removeEventListener("keydown", handleGlobalKeyDown);
      window.removeEventListener("open-command-palette", handleOpenPaletteEvent);
    };
  }, []);

  // Close the mobile drawer after navigating
  useEffect(() => {
    setMenuOpen(false);
  }, [pathname]);

  // Lock background scrolling while the mobile drawer is open
  useEffect(() => {
    if (!menuOpen) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, [menuOpen]);

  const isAccountPage = ["/login", "/register", "/forgot-password", "/reset-password", "/verify-email"].includes(pathname);
  const isPublicPage =
    pathname === "/" ||
    isAccountPage ||
    pathname.startsWith("/invite/") ||
    pathname.startsWith("/book/") ||
    pathname.startsWith("/public/") ||
    pathname.startsWith("/client-portal/");

  useEffect(() => {
    if (isPublicPage) return;
    const fetchUnread = async () => {
      try {
        const apiUrl = getApiBase();
        const res = await fetch(`${apiUrl}/api/market-intelligence/alerts?unread_only=true`, { cache: "no-store" });
        if (res.ok) {
          const alerts = await res.json();
          setUnreadAlertsCount(alerts.length);
        }
      } catch {
        // quiet ignore in local/offline
      }
    };
    fetchUnread();
    const interval = setInterval(fetchUnread, 15000);
    return () => clearInterval(interval);
  }, [pathname, isPublicPage]);

  if (isAccountPage) {
    return (
      <div id="workspace-content" className="account-surface">
        <header className="account-brandbar"><BrandLink /></header>
        <div className="account-view">{children}</div>
      </div>
    );
  }

  if (isPublicPage) {
    return <div id="workspace-content">{children}</div>;
  }

  // The field-friendly pilot is intentionally a focused surface. It keeps the mobile route limited to lead search, lead updates, and follow-ups.
  if (pathname === "/pilot") {
    return <div id="workspace-content" className="pilot-standalone">{children}</div>;
  }

  const activeWorkspace =
    workspaces.find((ws) =>
      ws.subItems.some((sub) =>
        sub.href === "/dashboard"
          ? pathname === "/dashboard"
          : sub.href === "/dashboard#companies"
            ? pathname.startsWith("/leads/")
            : pathname === sub.href || pathname.startsWith(`${sub.href}/`)
      )
    ) || workspaces[0];

  const currentSubItem = activeWorkspace.subItems.find((sub) =>
    sub.href === "/dashboard"
      ? pathname === "/dashboard"
      : sub.href === "/dashboard#companies"
        ? pathname.startsWith("/leads/")
        : pathname === sub.href || pathname.startsWith(`${sub.href}/`)
  );
  const current = {
    href: currentSubItem?.href || activeWorkspace.href,
    label: currentSubItem?.label || activeWorkspace.label,
  };

  async function handleAskWorkspaceAI(e: React.FormEvent) {
    e.preventDefault();
    if (!aiPrompt.trim()) return;
    setAiLoading(true);
    setAiReply(null);
    try {
      const apiUrl = getApiBase();
      const res = await fetch(`${apiUrl}/api/agents/invoke`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          agent_type: activeWorkspace.agentType,
          workspace: activeWorkspace.label,
          prompt: aiPrompt.trim(),
        }),
      });
      const data = await res.json();
      setAiReply(data.output_summary || data.detail || "No response returned.");
    } catch {
      setAiReply("Unable to reach Universal AI Layer.");
    } finally {
      setAiLoading(false);
    }
  }

  return (
    <div className={`app-shell${menuOpen ? " menu-open" : ""}`} onKeyDown={event => {
      if (event.key === "Escape") setMenuOpen(false);
    }}>
      <a className="skip-link" href="#workspace-content">Skip to content</a>

      {menuOpen && (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label="Close navigation"
          tabIndex={-1}
          onClick={() => setMenuOpen(false)}
        />
      )}

      <aside className="sidebar" id="workspace-sidebar">
        {/* Top Fixed Header: Brand & Organization Switcher */}
        <div className="sidebar-top">
          <BrandLink href="/dashboard" onClick={() => setMenuOpen(false)} />

          {/* Organization Switcher */}
          {organization && (
            <div ref={orgDropdownRef} className="org-switcher">
              <button
                type="button"
                className="org-trigger"
                onClick={() => setOrgDropdownOpen(!orgDropdownOpen)}
                aria-haspopup="listbox"
                aria-expanded={orgDropdownOpen}
                title={organization.name}
              >
                <UiIcon name="companies" size={15} />
                <span className="org-name">{organization.name}</span>
                <UiIcon name="arrow" size={13} style={{ transform: "rotate(90deg)" }} />
              </button>

              {orgDropdownOpen && organizations.length > 0 && (
                <div className="org-menu" role="listbox" aria-label="Switch organization">
                  <div className="org-menu-label">Switch organization</div>
                  {organizations.map((org) => {
                    const isActive = org.id === organization.id;
                    return (
                      <button
                        key={org.id}
                        type="button"
                        role="option"
                        aria-selected={isActive}
                        onClick={() => {
                          switchOrganization(org.id);
                          setOrgDropdownOpen(false);
                        }}
                        className={`org-menu-item${isActive ? " active" : ""}`}
                      >
                        <span className="org-name">{org.name}</span>
                        {isActive && <UiIcon name="check" size={14} />}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Middle Scrollable Navigation: RevOS Workspaces */}
        <div className="sidebar-scrollable" tabIndex={0} role="region" aria-label="Sidebar navigation">
          <p className="nav-caption" style={{ marginTop: 2, marginBottom: 6 }}>
            WORKSPACES
          </p>
          <nav aria-label="Workspaces">
            {workspaces.map((ws) => {
              const isWsActive = activeWorkspace.id === ws.id;
              return (
                <div key={ws.id}>
                  <Link
                    href={ws.href}
                    title={ws.description}
                    aria-current={isWsActive ? "page" : undefined}
                    className={`nav-link${isWsActive ? " active" : ""}`}
                    onClick={() => setMenuOpen(false)}
                  >
                    <UiIcon name={ws.icon} />
                    <span>{ws.label}</span>
                    {ws.id === "acquisition" && unreadAlertsCount > 0 && (
                      <span
                        style={{
                          marginLeft: "auto",
                          background: "var(--red, #e11d48)",
                          color: "#ffffff",
                          fontSize: 10,
                          fontWeight: 700,
                          padding: "1px 6px",
                          borderRadius: 999,
                          display: "inline-flex",
                          alignItems: "center",
                          lineHeight: "14px",
                        }}
                      >
                        {unreadAlertsCount}
                      </span>
                    )}
                  </Link>
                  {isWsActive && ws.subItems.length > 1 && (
                    <div style={{ paddingLeft: 18, marginTop: 2, marginBottom: 6, display: "flex", flexDirection: "column", gap: 2 }}>
                      {ws.subItems.map((sub) => (
                        <Link
                          key={sub.href}
                          href={sub.href}
                          title={sub.description}
                          className={`nav-link${current.href === sub.href ? " active" : ""}`}
                          style={{ fontSize: 12.5, padding: "5px 10px" }}
                          onClick={() => setMenuOpen(false)}
                        >
                          <span>{sub.label}</span>
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </nav>

          <div className="sidebar-guide">
            <span className="icon-tile"><UiIcon name="link" /></span>
            <strong>Evidence before outreach.</strong>
            <p>Research the company. Review the sources. Make every conversation relevant.</p>
            <Link href="/intelligence" onClick={() => setMenuOpen(false)}>
              Research a company <UiIcon name="arrow" size={15} />
            </Link>
          </div>
        </div>

        {/* Bottom Fixed Footer: User Profile & Session Controls */}
        <div className="sidebar-bottom-fixed">
          <span className="user-avatar" aria-hidden="true">{initialsOf(user?.full_name)}</span>
          <div className="sidebar-user">
            <strong title={user ? user.full_name : "Not signed in"}>{user ? user.full_name : "Not signed in"}</strong>
            <small title={user ? user.email : "Sign in to continue"}>{user ? user.email : "Sign in to continue"}</small>
          </div>
          {user ? (
            <button type="button" className="sidebar-signout" onClick={() => logout()} title="Sign out">
              Sign out
            </button>
          ) : (
            <Link href="/login" style={{ fontSize: 12, color: "#4f46e5", textDecoration: "none", fontWeight: 650 }}>
              Sign in
            </Link>
          )}
        </div>
      </aside>

      <div className="app-content">
        <header className="workspace-topbar">
          <div className="topbar-left">
            <button
              className="icon-button mobile-menu"
              aria-label="Toggle navigation"
              aria-expanded={menuOpen}
              aria-controls="workspace-sidebar"
              onClick={() => setMenuOpen(!menuOpen)}
            >
              <UiIcon name="menu" />
            </button>
            <span className="topbar-brand"><BrandLink href="/dashboard" /></span>
            <div className="topbar-breadcrumb">
              <span className="topbar-org">{organization ? organization.name : "InsightPilots"}</span>
              <span className="breadcrumb-divider">/</span>
              <strong className="topbar-view-title">{current?.label || "Workspace"}</strong>
            </div>
          </div>

          <button
            type="button"
            className="topbar-search"
            onClick={() => setPaletteOpen(true)}
            aria-label="Search your workspace"
            title="Find contacts, deals or invoices, or ask InsightPilots AI"
          >
            <UiIcon name="search" size={17} />
            <span className="topbar-search-text">Search or ask InsightPilots…</span>
            <kbd>⌘K</kbd>
          </button>

          <div className="topbar-actions">
            <ProductSelector />
            <Link href="/settings/profile" className="topbar-profile" title={user ? user.full_name : "Account settings"}>
              <span className="user-avatar sm" aria-hidden="true">{initialsOf(user?.full_name)}</span>
              <span className="topbar-profile-name">{user ? user.full_name : "Account"}</span>
            </Link>
            <span className="workspace-label">
              <span className="local-dot-pulse" />
              <span>{organization?.plan || "Workspace"}</span>
            </span>
          </div>
        </header>
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
            padding: "8px 20px",
            borderBottom: "1px solid var(--border, #e5e7eb)",
            background: "var(--surface-muted, #fafafa)",
            flexWrap: "wrap",
          }}
          aria-label={`${activeWorkspace.label} workspace navigation`}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
            <strong style={{ fontSize: 12, color: "var(--text-muted, #64748b)", marginRight: 6 }}>
              {activeWorkspace.label}
            </strong>
            {activeWorkspace.subItems.map((sub) => {
              const isSubActive = current.href === sub.href;
              return (
                <Link
                  key={sub.href}
                  href={sub.href}
                  title={sub.description}
                  style={{
                    fontSize: 13,
                    fontWeight: isSubActive ? 600 : 500,
                    padding: "4px 10px",
                    borderRadius: 6,
                    textDecoration: "none",
                    color: isSubActive ? "#1d4ed8" : "#334155",
                    background: isSubActive ? "#eff6ff" : "transparent",
                  }}
                >
                  {sub.label}
                </Link>
              );
            })}
          </div>
          <button
            type="button"
            onClick={() => setAiOpen((prev) => !prev)}
            style={{
              fontSize: 12,
              fontWeight: 600,
              padding: "5px 12px",
              borderRadius: 999,
              border: "1px solid #c7d2fe",
              background: aiOpen ? "#4f46e5" : "#eef2ff",
              color: aiOpen ? "#ffffff" : "#4338ca",
              cursor: "pointer",
            }}
          >
            Ask AI ({activeWorkspace.agentType})
          </button>
        </div>
        {aiOpen && (
          <div
            style={{
              padding: "12px 20px",
              borderBottom: "1px solid #e2e8f0",
              background: "#f8fafc",
            }}
          >
            <form onSubmit={handleAskWorkspaceAI} style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
              <input
                type="text"
                value={aiPrompt}
                onChange={(e) => setAiPrompt(e.target.value)}
                placeholder={`Ask the ${activeWorkspace.label} (${activeWorkspace.agentType}) AI agent...`}
                style={{
                  flex: 1,
                  minWidth: 220,
                  padding: "7px 12px",
                  borderRadius: 6,
                  border: "1px solid #cbd5e1",
                  fontSize: 13,
                }}
              />
              <button
                type="submit"
                disabled={aiLoading}
                style={{
                  padding: "7px 14px",
                  borderRadius: 6,
                  background: "#4f46e5",
                  color: "#ffffff",
                  border: "none",
                  fontSize: 13,
                  fontWeight: 600,
                  cursor: "pointer",
                }}
              >
                {aiLoading ? "Running..." : "Ask"}
              </button>
            </form>
            {aiReply && (
              <div style={{ marginTop: 8, fontSize: 13, color: "#1e293b", background: "#ffffff", padding: "8px 12px", borderRadius: 6, border: "1px solid #e2e8f0" }}>
                {aiReply}
              </div>
            )}
          </div>
        )}
        <div id="workspace-content" tabIndex={-1}>{children}</div>
      </div>
      <CommandPalette isOpen={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
}
