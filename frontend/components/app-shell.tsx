"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import BrandLink from "./brand-link";
import UiIcon, { type IconName } from "./ui-icon";
import ProductSelector from "./product-selector";
import ExplorerGeometry from "./explorer-geometry";
import RecentWorkspaceRecords from "./recent-workspace-records";
import CommandPalette from "./command-palette";
import NotificationBell from "./notification-bell";
import SoftphoneDock from "./softphone-dock";
import { useAuth } from "../lib/auth-context";
import { getApiBase } from "../lib/api-config";
import { workspaces } from "../lib/workspace-nav";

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
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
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
      } else if (e.key === "Escape") {
        setPaletteOpen(false);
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

  useEffect(() => {
    try {
      if (localStorage.getItem("ip-sidebar-collapsed") === "1") setSidebarCollapsed(true);
    } catch {}
  }, []);

  const isAccountPage = ["/login", "/register", "/forgot-password", "/reset-password", "/verify-email"].includes(pathname);
  const isPublicPage =
    pathname === "/" ||
    pathname === "/pilot" ||
    pathname === "/demo" ||
    isAccountPage ||
    pathname.startsWith("/invite/") ||
    pathname.startsWith("/book/") ||
    pathname.startsWith("/invoice/") ||
    pathname.startsWith("/p/") ||
    pathname.startsWith("/call/") ||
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
        <div className="account-layout">
          <aside className="account-brand-panel">
            <ExplorerGeometry className="account-geometry" />
            <p>See further.<br />Move smarter.</p>
          </aside>
          <div className="account-view">{children}</div>
        </div>
      </div>
    );
  }

  if (isPublicPage) {
    return <div id="workspace-content" className={pathname === "/" || pathname === "/demo" ? undefined : "public-workspace"}>{children}</div>;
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
    <div className={`app-shell${menuOpen ? " menu-open" : ""}${sidebarCollapsed ? " sidebar-collapsed" : ""}`} onKeyDown={event => {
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

      {sidebarCollapsed && (
        <button
          type="button"
          className="sidebar-expand-fab"
          aria-label={organization ? `Show sidebar — ${organization.name}` : "Show sidebar"}
          title={organization ? `${organization.name} — show sidebar` : "Show sidebar"}
          onClick={() => {
            setSidebarCollapsed(false);
            try { localStorage.setItem("ip-sidebar-collapsed", "0"); } catch {}
          }}
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/insightpilot-logo.svg" alt="InsightPilots" width={20} height={20} style={{ display: "block", flexShrink: 0 }} />
        </button>
      )}

      <aside className="sidebar" id="workspace-sidebar">
        {/* Top Fixed Header: Brand & Organization Switcher */}
        <div className="sidebar-top">
          <BrandLink href="/dashboard" onClick={() => setMenuOpen(false)} />
          <button
            type="button"
            className="sidebar-collapse-btn"
            aria-label={sidebarCollapsed ? "Show sidebar" : "Hide sidebar"}
            title={sidebarCollapsed ? "Show sidebar" : "Hide sidebar"}
            aria-pressed={sidebarCollapsed}
            onClick={() => {
              setSidebarCollapsed(prev => {
                const next = !prev;
                try { localStorage.setItem("ip-sidebar-collapsed", next ? "1" : "0"); } catch {}
                return next;
              });
            }}
          >
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              {sidebarCollapsed
                ? <><path d="m6 17 5-5-5-5"/><path d="m13 17 5-5-5-5"/></>
                : <><path d="m11 17-5-5 5-5"/><path d="m18 17-5-5 5-5"/></>}
            </svg>
          </button>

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

          <RecentWorkspaceRecords onNavigate={() => setMenuOpen(false)} />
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
            <Link href="/login" style={{ fontSize: 12, color: "var(--ip-primary)", textDecoration: "none", fontWeight: 650 }}>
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
            <NotificationBell />
            <ProductSelector />
            <Link href="/settings/profile" className="topbar-profile" title={user ? user.full_name : "Account settings"}>
              <span className="user-avatar sm" aria-hidden="true">{initialsOf(user?.full_name)}</span>
              <span className="topbar-profile-name">{user ? user.full_name : "Account"}</span>
            </Link>
            {organization?.plan && <span className="workspace-label">{organization.plan}</span>}
          </div>
        </header>
        <nav className="workspace-context" aria-label={`${activeWorkspace.label} workspace navigation`}>
          <div className="workspace-context-links">
            <strong>{activeWorkspace.label}</strong>
            {activeWorkspace.subItems.map((sub) => (
              <Link
                key={sub.href}
                href={sub.href}
                title={sub.description}
                aria-current={current.href === sub.href ? "page" : undefined}
              >
                {sub.label}
              </Link>
            ))}
          </div>
          <button
            className="workspace-ai-toggle"
            type="button"
            aria-expanded={aiOpen}
            aria-controls="workspace-ai-panel"
            onClick={() => setAiOpen((prev) => !prev)}
          >
            Ask AI ({activeWorkspace.agentType})
          </button>
        </nav>
        {aiOpen && (
          <div
            id="workspace-ai-panel"
            style={{
              padding: "12px 20px",
              borderBottom: "1px solid var(--ip-line)",
              background: "var(--ip-paper)",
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
                  border: "1px solid var(--ip-control-border)",
                  fontSize: 13,
                }}
              />
              <button
                type="submit"
                disabled={aiLoading}
                style={{
                  padding: "7px 14px",
                  borderRadius: 6,
                  background: "var(--ip-primary)",
                  color: "var(--ip-on-primary)",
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
              <div style={{ marginTop: 8, fontSize: 13, color: "var(--ip-ink)", background: "var(--ip-surface)", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line)" }}>
                {aiReply}
              </div>
            )}
          </div>
        )}
        <div id="workspace-content" tabIndex={-1}>{children}</div>
      </div>
      <CommandPalette isOpen={paletteOpen} onClose={() => setPaletteOpen(false)} />
      <SoftphoneDock />
    </div>
  );
}
