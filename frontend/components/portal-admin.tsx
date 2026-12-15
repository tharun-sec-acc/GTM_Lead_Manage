"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../lib/auth-context";
import { getApiBase } from "../lib/api-config";

const API_BASE = getApiBase();

type PortalType = "customer" | "partner" | "vendor";

interface PortalConfig {
  id: string;
  portal_type: PortalType;
  name: string;
  slug: string;
  description?: string | null;
  welcome_message?: string | null;
  is_active: boolean;
  enabled_modules: string[];
}

interface Invitation {
  id: string;
  email: string;
  name?: string | null;
  company_name?: string | null;
  status: string;
  expires_at?: string | null;
  created_at?: string | null;
}

interface Member {
  id: string;
  email: string;
  display_name?: string | null;
  company_name?: string | null;
  status: string;
  last_access_at?: string | null;
}

interface Deal {
  id: string;
  company_name: string;
  contact_name?: string | null;
  contact_email?: string | null;
  deal_value_cents: number;
  currency: string;
  status: string;
  notes?: string | null;
  created_at?: string | null;
}

interface ComplianceItem {
  id: string;
  document_type: string;
  document_number?: string | null;
  valid_until?: string | null;
  status: string;
  notes?: string | null;
  created_at?: string | null;
}

interface AdminDashboard {
  summary?: {
    active_members?: number;
    total_members?: number;
    pending_invitations?: number;
  };
  recent_deals?: Deal[];
  deal_counts?: Record<string, number>;
  pipeline_value_cents?: number;
  recent_compliance?: ComplianceItem[];
  compliance_counts?: Record<string, number>;
  recent_tickets?: { id: string; ticket_number: string; subject: string; status: string; priority: string }[];
  ticket_count?: number;
}

const DEFAULT_MODULES: Record<PortalType, string[]> = {
  customer: ["tickets", "invoices", "projects"],
  partner: ["deals", "revenue_share"],
  vendor: ["compliance", "procurement"],
};

const DEAL_STATUSES = ["submitted", "under_review", "approved", "rejected", "closed_won", "closed_lost"];
const COMPLIANCE_STATUSES = ["submitted", "under_review", "approved", "rejected"];

async function readError(res: Response, fallback: string): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) return body.detail.map((d: any) => d.msg).join(" ");
  } catch {
    // ignore
  }
  return fallback;
}

function formatMoney(cents: number, currency: string): string {
  try {
    return new Intl.NumberFormat("en-IN", { style: "currency", currency: currency || "INR", maximumFractionDigits: 0 }).format((cents || 0) / 100);
  } catch {
    return `${(cents || 0) / 100}`;
  }
}

const styles = {
  card: { background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 24 } as React.CSSProperties,
  section: { background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 18, marginTop: 16 } as React.CSSProperties,
  input: { width: "100%", padding: "8px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 } as React.CSSProperties,
  label: { display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 } as React.CSSProperties,
  button: { background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", padding: "9px 16px", borderRadius: 8, fontSize: 13, fontWeight: 600, cursor: "pointer" } as React.CSSProperties,
  ghost: { background: "var(--ip-surface)", color: "var(--ip-ink)", border: "1px solid var(--ip-line-strong)", padding: "6px 12px", borderRadius: 6, fontSize: 12, fontWeight: 600, cursor: "pointer" } as React.CSSProperties,
  danger: { background: "#fee2e2", color: "#991b1b", border: "1px solid #fecaca", padding: "6px 12px", borderRadius: 6, fontSize: 12, fontWeight: 600, cursor: "pointer" } as React.CSSProperties,
  badge: (color: string): React.CSSProperties => ({
    display: "inline-block",
    padding: "2px 8px",
    borderRadius: 10,
    fontSize: 11,
    fontWeight: 700,
    background: color,
    color: "#ffffff",
    textTransform: "capitalize",
  }),
};

const HEADINGS: Record<PortalType, { title: string; description: string; subtitle: string }> = {
  customer: {
    title: "Customer Portal",
    description: "Configure the customer self-service portal, invite customers and review the portal dashboard.",
    subtitle: "Customer portal",
  },
  partner: {
    title: "Partner & Reseller Portal",
    description: "Configure the partner portal, invite partners, review registered deals and approve or reject them.",
    subtitle: "Partner portal",
  },
  vendor: {
    title: "Vendor & Supplier Portal",
    description: "Configure the vendor portal, invite suppliers, review compliance submissions and approve or reject them.",
    subtitle: "Vendor portal",
  },
};

export default function PortalAdmin({ portalType }: { portalType: PortalType }) {
  const { fetchWithAuth } = useAuth();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [configs, setConfigs] = useState<PortalConfig[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [dashboard, setDashboard] = useState<AdminDashboard | null>(null);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [deals, setDeals] = useState<Deal[]>([]);
  const [compliance, setCompliance] = useState<ComplianceItem[]>([]);

  const [newName, setNewName] = useState("");
  const [newSlug, setNewSlug] = useState("");
  const [newDescription, setNewDescription] = useState("");
  const [newWelcome, setNewWelcome] = useState("");

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteName, setInviteName] = useState("");
  const [inviteCompany, setInviteCompany] = useState("");
  const [createdInviteUrl, setCreatedInviteUrl] = useState<string | null>(null);

  const [memberEmail, setMemberEmail] = useState("");
  const [memberName, setMemberName] = useState("");
  const [memberCompany, setMemberCompany] = useState("");
  const [createdPortalUrl, setCreatedPortalUrl] = useState<string | null>(null);

  const [busy, setBusy] = useState(false);

  const heading = HEADINGS[portalType];

  const loadPortal = useCallback(async (portalId: string) => {
    const [dashRes, invRes, memRes] = await Promise.all([
      fetchWithAuth(`${API_BASE}/portals/${portalId}/dashboard`),
      fetchWithAuth(`${API_BASE}/portals/${portalId}/invitations`),
      fetchWithAuth(`${API_BASE}/portals/${portalId}/members`),
    ]);
    if (dashRes.ok) setDashboard(await dashRes.json());
    if (invRes.ok) setInvitations(await invRes.json());
    if (memRes.ok) setMembers(await memRes.json());
    if (portalType === "partner") {
      const res = await fetchWithAuth(`${API_BASE}/portals/deals?portal_configuration_id=${portalId}`);
      if (res.ok) setDeals(await res.json());
    }
    if (portalType === "vendor") {
      const res = await fetchWithAuth(`${API_BASE}/portals/compliance?portal_configuration_id=${portalId}`);
      if (res.ok) setCompliance(await res.json());
    }
  }, [fetchWithAuth, portalType]);

  const loadAll = useCallback(async (preferId?: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchWithAuth(`${API_BASE}/portals?portal_type=${portalType}`);
      if (!res.ok) {
        setError(await readError(res, "Could not load portals."));
        return;
      }
      const data: PortalConfig[] = await res.json();
      setConfigs(data);
      const nextId = preferId || (data.find((c) => c.id === selectedId)?.id ?? data[0]?.id ?? "");
      setSelectedId(nextId);
      if (nextId) {
        await loadPortal(nextId);
      } else {
        setDashboard(null);
        setInvitations([]);
        setMembers([]);
        setDeals([]);
        setCompliance([]);
      }
    } catch {
      setError("Could not connect to the server.");
    } finally {
      setLoading(false);
    }
  }, [fetchWithAuth, portalType, selectedId, loadPortal]);

  useEffect(() => {
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [portalType]);

  const selected = configs.find((c) => c.id === selectedId) || null;

  const createPortal = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setStatus(null);
    try {
      const slug = (newSlug || newName.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")).slice(0, 100);
      const res = await fetchWithAuth(`${API_BASE}/portals`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          portal_type: portalType,
          name: newName.trim(),
          slug,
          description: newDescription.trim() || null,
          welcome_message: newWelcome.trim() || null,
          enabled_modules: DEFAULT_MODULES[portalType],
        }),
      });
      if (!res.ok) {
        setError(await readError(res, "Could not create the portal."));
        return;
      }
      const created: PortalConfig = await res.json();
      setNewName("");
      setNewSlug("");
      setNewDescription("");
      setNewWelcome("");
      setStatus(`Portal "${created.name}" created.`);
      await loadAll(created.id);
    } catch {
      setError("Could not connect to the server.");
    } finally {
      setBusy(false);
    }
  };

  const toggleActive = async () => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetchWithAuth(`${API_BASE}/portals/${selected.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: !selected.is_active }),
      });
      if (!res.ok) {
        setError(await readError(res, "Could not update the portal."));
        return;
      }
      await loadAll(selected.id);
      setStatus(selected.is_active ? "Portal deactivated." : "Portal activated.");
    } finally {
      setBusy(false);
    }
  };

  const createInvitation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    setCreatedInviteUrl(null);
    try {
      const res = await fetchWithAuth(`${API_BASE}/portals/${selected.id}/invitations`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: inviteEmail.trim(),
          name: inviteName.trim() || null,
          company_name: inviteCompany.trim() || null,
        }),
      });
      if (!res.ok) {
        setError(await readError(res, "Could not create the invitation."));
        return;
      }
      const data = await res.json();
      setCreatedInviteUrl(data.invite_url || null);
      setInviteEmail("");
      setInviteName("");
      setInviteCompany("");
      setStatus("Invitation created. Share the invite link with the contact.");
      await loadPortal(selected.id);
    } finally {
      setBusy(false);
    }
  };

  const revokeInvitation = async (id: string) => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetchWithAuth(`${API_BASE}/portals/${selected.id}/invitations/${id}`, { method: "DELETE" });
      if (!res.ok) {
        setError(await readError(res, "Could not revoke the invitation."));
        return;
      }
      await loadPortal(selected.id);
    } finally {
      setBusy(false);
    }
  };

  const addMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    setCreatedPortalUrl(null);
    try {
      const res = await fetchWithAuth(`${API_BASE}/portals/${selected.id}/members`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: memberEmail.trim(),
          display_name: memberName.trim() || null,
          company_name: memberCompany.trim() || null,
        }),
      });
      if (!res.ok) {
        setError(await readError(res, "Could not add the member."));
        return;
      }
      const data = await res.json();
      setCreatedPortalUrl(data.portal_url || null);
      setMemberEmail("");
      setMemberName("");
      setMemberCompany("");
      setStatus("Member added. Share the access link with the member.");
      await loadPortal(selected.id);
    } finally {
      setBusy(false);
    }
  };

  const rotateMember = async (id: string) => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetchWithAuth(`${API_BASE}/portals/members/${id}/rotate-token`, { method: "POST" });
      if (!res.ok) {
        setError(await readError(res, "Could not rotate the access token."));
        return;
      }
      const data = await res.json();
      setCreatedPortalUrl(data.portal_url || null);
      setStatus("New access link generated. The old link no longer works.");
      await loadPortal(selected.id);
    } finally {
      setBusy(false);
    }
  };

  const revokeMember = async (id: string) => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetchWithAuth(`${API_BASE}/portals/members/${id}/revoke`, { method: "POST" });
      if (!res.ok) {
        setError(await readError(res, "Could not revoke the member."));
        return;
      }
      await loadPortal(selected.id);
    } finally {
      setBusy(false);
    }
  };

  const reviewDeal = async (id: string, nextStatus: string) => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetchWithAuth(`${API_BASE}/portals/deals/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: nextStatus }),
      });
      if (!res.ok) {
        setError(await readError(res, "Could not review the deal."));
        return;
      }
      setStatus(`Deal marked ${nextStatus.replace("_", " ")}.`);
      await loadPortal(selected.id);
    } finally {
      setBusy(false);
    }
  };

  const reviewCompliance = async (id: string, nextStatus: string) => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetchWithAuth(`${API_BASE}/portals/compliance/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: nextStatus }),
      });
      if (!res.ok) {
        setError(await readError(res, "Could not review the compliance submission."));
        return;
      }
      setStatus(`Compliance submission marked ${nextStatus.replace("_", " ")}.`);
      await loadPortal(selected.id);
    } finally {
      setBusy(false);
    }
  };

  const copy = (text: string) => {
    navigator.clipboard.writeText(text);
    setStatus("Link copied.");
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={styles.card}>
        <h3 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 6px 0", color: "var(--ip-ink)" }}>{heading.title}</h3>
        <p style={{ fontSize: 13.5, color: "var(--ip-muted)", margin: "0 0 12px 0" }}>{heading.description}</p>
        {error && <div style={{ background: "#fee2e2", color: "#991b1b", padding: "8px 12px", borderRadius: 8, fontSize: 13, marginBottom: 10 }}>{error}</div>}
        {status && <div style={{ background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "8px 12px", borderRadius: 8, fontSize: 13, marginBottom: 10 }}>{status}</div>}
        {loading ? (
          <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>Loading {heading.subtitle}...</div>
        ) : configs.length === 0 ? (
          <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>No {heading.subtitle} is configured yet. Create one below.</div>
        ) : (
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
            {configs.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => { setSelectedId(c.id); setDashboard(null); setCreatedInviteUrl(null); setCreatedPortalUrl(null); loadPortal(c.id); }}
                style={{
                  ...styles.ghost,
                  borderColor: c.id === selectedId ? "var(--ip-primary)" : undefined,
                  color: c.id === selectedId ? "var(--ip-primary)" : undefined,
                }}
              >
                {c.name} ({c.is_active ? "active" : "inactive"})
              </button>
            ))}
          </div>
        )}
      </div>

      {selected && (
        <>
          <div style={styles.card}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
              <div>
                <div style={{ fontSize: 12, color: "var(--ip-muted)", fontWeight: 600 }}>Configured portal</div>
                <div style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)" }}>{selected.name}</div>
                <div style={{ fontSize: 12.5, color: "var(--ip-muted)" }}>
                  Slug: <code>{selected.slug}</code> &bull; Modules: {(selected.enabled_modules || []).join(", ") || "none"}
                </div>
              </div>
              <button type="button" style={styles.ghost} disabled={busy} onClick={toggleActive}>
                {selected.is_active ? "Deactivate portal" : "Activate portal"}
              </button>
            </div>
            {dashboard?.summary && (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 12, marginTop: 16 }}>
                <div style={styles.section}><div style={{ fontSize: 11, color: "var(--ip-muted)", fontWeight: 700 }}>ACTIVE MEMBERS</div><div style={{ fontSize: 22, fontWeight: 700 }}>{dashboard.summary.active_members ?? 0}</div></div>
                <div style={styles.section}><div style={{ fontSize: 11, color: "var(--ip-muted)", fontWeight: 700 }}>TOTAL MEMBERS</div><div style={{ fontSize: 22, fontWeight: 700 }}>{dashboard.summary.total_members ?? 0}</div></div>
                <div style={styles.section}><div style={{ fontSize: 11, color: "var(--ip-muted)", fontWeight: 700 }}>PENDING INVITATIONS</div><div style={{ fontSize: 22, fontWeight: 700 }}>{dashboard.summary.pending_invitations ?? 0}</div></div>
                {portalType === "partner" && (
                  <div style={styles.section}><div style={{ fontSize: 11, color: "var(--ip-muted)", fontWeight: 700 }}>PIPELINE VALUE</div><div style={{ fontSize: 22, fontWeight: 700 }}>{formatMoney(dashboard.pipeline_value_cents || 0, "INR")}</div></div>
                )}
              </div>
            )}
          </div>

          <div style={styles.card}>
            <h4 style={{ margin: "0 0 10px 0", fontSize: 15, fontWeight: 700, color: "var(--ip-ink)" }}>Invitations</h4>
            <form onSubmit={createInvitation} style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr auto", gap: 10, alignItems: "end" }}>
              <div><label style={styles.label}>Email *</label><input style={styles.input} type="email" required value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} placeholder="partner@example.com" /></div>
              <div><label style={styles.label}>Name</label><input style={styles.input} value={inviteName} onChange={(e) => setInviteName(e.target.value)} placeholder="Contact name" /></div>
              <div><label style={styles.label}>Company</label><input style={styles.input} value={inviteCompany} onChange={(e) => setInviteCompany(e.target.value)} placeholder="Company name" /></div>
              <button type="submit" style={styles.button} disabled={busy}>Invite</button>
            </form>
            {createdInviteUrl && (
              <div style={{ marginTop: 10, padding: 10, background: "var(--ip-success-soft)", borderRadius: 8, fontSize: 12.5, wordBreak: "break-all" }}>
                Invite link: <code>{createdInviteUrl}</code>{" "}
                <button type="button" style={styles.ghost} onClick={() => copy(createdInviteUrl)}>Copy link</button>
              </div>
            )}
            <div style={{ marginTop: 14, display: "flex", flexDirection: "column", gap: 8 }}>
              {invitations.length === 0 && <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>No invitations yet.</div>}
              {invitations.map((inv) => (
                <div key={inv.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, padding: "8px 12px", background: "var(--ip-paper)", borderRadius: 8 }}>
                  <div style={{ fontSize: 13 }}>
                    <strong>{inv.email}</strong>{inv.company_name ? ` · ${inv.company_name}` : ""} · <span style={{ textTransform: "capitalize" }}>{inv.status}</span>
                  </div>
                  {inv.status === "pending" && (
                    <button type="button" style={styles.danger} disabled={busy} onClick={() => revokeInvitation(inv.id)}>Revoke</button>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div style={styles.card}>
            <h4 style={{ margin: "0 0 10px 0", fontSize: 15, fontWeight: 700, color: "var(--ip-ink)" }}>Members with portal access</h4>
            <form onSubmit={addMember} style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr auto", gap: 10, alignItems: "end" }}>
              <div><label style={styles.label}>Email *</label><input style={styles.input} type="email" required value={memberEmail} onChange={(e) => setMemberEmail(e.target.value)} placeholder="member@example.com" /></div>
              <div><label style={styles.label}>Display name</label><input style={styles.input} value={memberName} onChange={(e) => setMemberName(e.target.value)} /></div>
              <div><label style={styles.label}>Company</label><input style={styles.input} value={memberCompany} onChange={(e) => setMemberCompany(e.target.value)} /></div>
              <button type="submit" style={styles.button} disabled={busy}>Add member</button>
            </form>
            {createdPortalUrl && (
              <div style={{ marginTop: 10, padding: 10, background: "var(--ip-success-soft)", borderRadius: 8, fontSize: 12.5, wordBreak: "break-all" }}>
                Portal access link: <code>{createdPortalUrl}</code>{" "}
                <button type="button" style={styles.ghost} onClick={() => copy(createdPortalUrl)}>Copy link</button>
              </div>
            )}
            <div style={{ marginTop: 14, display: "flex", flexDirection: "column", gap: 8 }}>
              {members.length === 0 && <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>No members yet.</div>}
              {members.map((m) => (
                <div key={m.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, padding: "8px 12px", background: "var(--ip-paper)", borderRadius: 8, flexWrap: "wrap" }}>
                  <div style={{ fontSize: 13 }}>
                    <strong>{m.display_name || m.email}</strong> ({m.email}){m.company_name ? ` · ${m.company_name}` : ""} · <span style={{ textTransform: "capitalize" }}>{m.status}</span>
                  </div>
                  <div style={{ display: "flex", gap: 8 }}>
                    <button type="button" style={styles.ghost} disabled={busy} onClick={() => rotateMember(m.id)}>New link</button>
                    {m.status === "active" && (
                      <button type="button" style={styles.danger} disabled={busy} onClick={() => revokeMember(m.id)}>Revoke</button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {portalType === "partner" && (
            <div style={styles.card}>
              <h4 style={{ margin: "0 0 10px 0", fontSize: 15, fontWeight: 700, color: "var(--ip-ink)" }}>Registered partner deals</h4>
              {deals.length === 0 && <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>No deal registrations yet. Partners can submit deals from their public portal.</div>}
              {deals.map((deal) => (
                <div key={deal.id} style={{ padding: 12, background: "var(--ip-paper)", borderRadius: 8, marginBottom: 8 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
                    <div style={{ fontSize: 13.5 }}>
                      <strong>{deal.company_name}</strong> · {formatMoney(deal.deal_value_cents, deal.currency)}
                      <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>
                        {deal.contact_name || "—"} {deal.contact_email ? `(${deal.contact_email})` : ""} · <span style={{ textTransform: "capitalize" }}>{deal.status.replace("_", " ")}</span>
                      </div>
                      {deal.notes && <div style={{ fontSize: 12, color: "var(--ip-muted)", marginTop: 4 }}>{deal.notes}</div>}
                    </div>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      {deal.status !== "approved" && (
                        <button type="button" style={styles.button} disabled={busy} onClick={() => reviewDeal(deal.id, "approved")}>Approve</button>
                      )}
                      {deal.status !== "rejected" && (
                        <button type="button" style={styles.danger} disabled={busy} onClick={() => reviewDeal(deal.id, "rejected")}>Reject</button>
                      )}
                    </div>
                  </div>
                </div>
              ))}
              {deals.length > 0 && (
                <div style={{ fontSize: 12, color: "var(--ip-muted)", marginTop: 6 }}>
                  Statuses available from the API: {DEAL_STATUSES.join(", ")}. Approving a deal creates a CRM lead.
                </div>
              )}
            </div>
          )}

          {portalType === "vendor" && (
            <div style={styles.card}>
              <h4 style={{ margin: "0 0 10px 0", fontSize: 15, fontWeight: 700, color: "var(--ip-ink)" }}>Vendor compliance submissions</h4>
              {compliance.length === 0 && <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>No compliance submissions yet. Vendors can submit documents from their public portal.</div>}
              {compliance.map((item) => (
                <div key={item.id} style={{ padding: 12, background: "var(--ip-paper)", borderRadius: 8, marginBottom: 8 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
                    <div style={{ fontSize: 13.5 }}>
                      <strong style={{ textTransform: "uppercase" }}>{item.document_type.replace("_", " ")}</strong>
                      {item.document_number ? ` · ${item.document_number}` : ""} · <span style={{ textTransform: "capitalize" }}>{item.status.replace("_", " ")}</span>
                      <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>
                        {item.valid_until ? `Valid until ${item.valid_until}` : "No expiry date"}{item.notes ? ` · ${item.notes}` : ""}
                      </div>
                    </div>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      {item.status !== "approved" && (
                        <button type="button" style={styles.button} disabled={busy} onClick={() => reviewCompliance(item.id, "approved")}>Approve</button>
                      )}
                      {item.status !== "rejected" && (
                        <button type="button" style={styles.danger} disabled={busy} onClick={() => reviewCompliance(item.id, "rejected")}>Reject</button>
                      )}
                    </div>
                  </div>
                </div>
              ))}
              {compliance.length > 0 && (
                <div style={{ fontSize: 12, color: "var(--ip-muted)", marginTop: 6 }}>
                  Statuses available from the API: {COMPLIANCE_STATUSES.join(", ")}.
                </div>
              )}
            </div>
          )}
        </>
      )}

      <div style={styles.card}>
        <h4 style={{ margin: "0 0 10px 0", fontSize: 15, fontWeight: 700, color: "var(--ip-ink)" }}>Create a new {heading.subtitle}</h4>
        <form onSubmit={createPortal} style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
          <div><label style={styles.label}>Portal name *</label><input style={styles.input} required value={newName} onChange={(e) => setNewName(e.target.value)} placeholder={portalType === "partner" ? "Partner Portal" : portalType === "vendor" ? "Vendor Portal" : "Customer Portal"} /></div>
          <div><label style={styles.label}>Slug (letters, numbers, dashes)</label><input style={styles.input} value={newSlug} onChange={(e) => setNewSlug(e.target.value)} placeholder="auto from name" /></div>
          <div><label style={styles.label}>Description</label><input style={styles.input} value={newDescription} onChange={(e) => setNewDescription(e.target.value)} /></div>
          <div><label style={styles.label}>Welcome message</label><input style={styles.input} value={newWelcome} onChange={(e) => setNewWelcome(e.target.value)} /></div>
          <div style={{ gridColumn: "1 / -1" }}>
            <button type="submit" style={styles.button} disabled={busy || !newName.trim()}>{busy ? "Saving..." : `Create ${heading.subtitle}`}</button>
          </div>
        </form>
      </div>
    </div>
  );
}
