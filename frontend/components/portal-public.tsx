"use client";

import React, { useCallback, useEffect, useState } from "react";
import { getApiBase } from "../lib/api-config";

const API_BASE = getApiBase();

interface PublicDashboard {
  portal: {
    name: string;
    portal_type: "customer" | "partner" | "vendor";
    welcome_message?: string | null;
    theme_color?: string | null;
  };
  membership: {
    email: string;
    display_name?: string | null;
    company_name?: string | null;
    portal_type: "customer" | "partner" | "vendor";
  };
  tickets?: { id: string; ticket_number: string; subject: string; status: string; priority: string }[];
  invoices?: { id: string; invoice_number: string; total_amount: number; currency: string; status: string }[];
  projects?: { id: string; name: string; status: string; budget?: number | null; currency?: string | null }[];
  deals?: { id: string; company_name: string; deal_value_cents: number; currency: string; status: string; notes?: string | null }[];
  compliance_submissions?: { id: string; document_type: string; document_number?: string | null; valid_until?: string | null; status: string }[];
  summary?: Record<string, any>;
}

interface InvitationInfo {
  invitation_id: string;
  email: string;
  name?: string | null;
  company_name?: string | null;
  portal: { id: string; name: string; portal_type: string; welcome_message?: string | null };
  expires_at?: string | null;
}

const card: React.CSSProperties = { background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 24, marginBottom: 16 };
const input: React.CSSProperties = { width: "100%", padding: "8px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 };
const label: React.CSSProperties = { display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 };
const primary: React.CSSProperties = { background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", padding: "9px 16px", borderRadius: 8, fontSize: 13, fontWeight: 600, cursor: "pointer" };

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

function readParams() {
  if (typeof window === "undefined") return { invite: null as string | null, token: null as string | null, access: null as string | null };
  const params = new URLSearchParams(window.location.search);
  return { invite: params.get("invite"), token: params.get("token"), access: params.get("access") };
}

export default function PortalPublic() {
  const [params, setParams] = useState(readParams());
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [invitation, setInvitation] = useState<InvitationInfo | null>(null);
  const [dashboard, setDashboard] = useState<PublicDashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [displayName, setDisplayName] = useState("");
  const [companyName, setCompanyName] = useState("");

  // Customer ticket form
  const [ticketSubject, setTicketSubject] = useState("");
  const [ticketDescription, setTicketDescription] = useState("");
  const [ticketPriority, setTicketPriority] = useState("medium");
  // Partner deal form
  const [dealCompany, setDealCompany] = useState("");
  const [dealContact, setDealContact] = useState("");
  const [dealEmail, setDealEmail] = useState("");
  const [dealValue, setDealValue] = useState("");
  const [dealNotes, setDealNotes] = useState("");
  // Vendor compliance form
  const [docType, setDocType] = useState("gst");
  const [docNumber, setDocNumber] = useState("");
  const [docValidUntil, setDocValidUntil] = useState("");
  const [docNotes, setDocNotes] = useState("");

  const loadDashboard = useCallback(async (token: string) => {
    try {
      const res = await fetch(`${API_BASE}/public/portals/access/${encodeURIComponent(token)}`);
      if (!res.ok) {
        setError(await readError(res, "This portal link is not valid or is no longer active."));
        setDashboard(null);
        return;
      }
      setDashboard(await res.json());
      setAccessToken(token);
    } catch {
      setError("Could not connect to the portal service.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const current = readParams();
    setParams(current);
    if (current.invite && current.token) {
      fetch(`${API_BASE}/public/portals/invitations/${encodeURIComponent(current.invite)}?token=${encodeURIComponent(current.token)}`)
        .then(async (res) => {
          if (!res.ok) {
            setError(await readError(res, "This invitation is not valid or has expired."));
            return;
          }
          const data: InvitationInfo = await res.json();
          setInvitation(data);
          setDisplayName(data.name || "");
          setCompanyName(data.company_name || "");
        })
        .catch(() => setError("Could not connect to the portal service."))
        .finally(() => setLoading(false));
    } else if (current.access) {
      loadDashboard(current.access);
    } else {
      setLoading(false);
    }
  }, [loadDashboard]);

  const acceptInvitation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!params.invite || !params.token) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/public/portals/invitations/${encodeURIComponent(params.invite)}/accept`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token: params.token,
          display_name: displayName.trim() || null,
          company_name: companyName.trim() || null,
        }),
      });
      if (!res.ok) {
        setError(await readError(res, "Could not accept the invitation."));
        return;
      }
      const data = await res.json();
      setInvitation(null);
      window.history.replaceState({}, "", `/portals?access=${encodeURIComponent(data.access_token)}`);
      await loadDashboard(data.access_token);
      setStatus("Welcome. Your portal access is active.");
    } catch {
      setError("Could not connect to the portal service.");
    } finally {
      setBusy(false);
    }
  };

  const submitTicket = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/public/portals/access/${encodeURIComponent(accessToken)}/tickets`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ subject: ticketSubject.trim(), description: ticketDescription.trim(), priority: ticketPriority }),
      });
      if (!res.ok) {
        setError(await readError(res, "Could not submit the ticket."));
        return;
      }
      const created = await res.json();
      setTicketSubject("");
      setTicketDescription("");
      setStatus(`Ticket #${created.ticket_number} submitted.`);
      await loadDashboard(accessToken);
    } finally {
      setBusy(false);
    }
  };

  const submitDeal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    setBusy(true);
    setError(null);
    try {
      const amount = Math.round(Number(dealValue || "0") * 100);
      const res = await fetch(`${API_BASE}/public/portals/access/${encodeURIComponent(accessToken)}/deals`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          company_name: dealCompany.trim(),
          contact_name: dealContact.trim() || null,
          contact_email: dealEmail.trim() || null,
          deal_value_cents: Number.isFinite(amount) ? Math.max(0, amount) : 0,
          notes: dealNotes.trim() || null,
        }),
      });
      if (!res.ok) {
        setError(await readError(res, "Could not register the deal."));
        return;
      }
      setDealCompany("");
      setDealContact("");
      setDealEmail("");
      setDealValue("");
      setDealNotes("");
      setStatus("Deal registered. The team will review it.");
      await loadDashboard(accessToken);
    } finally {
      setBusy(false);
    }
  };

  const submitCompliance = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/public/portals/access/${encodeURIComponent(accessToken)}/compliance`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          document_type: docType,
          document_number: docNumber.trim() || null,
          valid_until: docValidUntil || null,
          notes: docNotes.trim() || null,
        }),
      });
      if (!res.ok) {
        setError(await readError(res, "Could not submit the compliance document."));
        return;
      }
      setDocNumber("");
      setDocValidUntil("");
      setDocNotes("");
      setStatus("Compliance document submitted.");
      await loadDashboard(accessToken);
    } finally {
      setBusy(false);
    }
  };

  if (!params.invite && !params.access) return null;
  if (loading) return <div style={{ fontSize: 14, color: "var(--ip-muted)" }}>Loading portal...</div>;

  return (
    <div>
      {error && <div style={{ ...card, background: "#fee2e2", color: "#991b1b", borderColor: "#fecaca" }}>{error}</div>}
      {status && <div style={{ ...card, background: "var(--ip-success-soft)", color: "var(--ip-success)" }}>{status}</div>}

      {invitation && params.token && (
        <div style={card}>
          <h2 style={{ margin: "0 0 6px 0", fontSize: 20, fontWeight: 700, color: "var(--ip-ink)" }}>Join {invitation.portal.name}</h2>
          <p style={{ margin: "0 0 16px 0", fontSize: 13.5, color: "var(--ip-muted)" }}>
            {invitation.portal.welcome_message || "You were invited to this portal. Confirm your details to get access."}
          </p>
          <form onSubmit={acceptInvitation} style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <div><label style={label}>Email</label><input style={input} value={invitation.email} disabled /></div>
            <div><label style={label}>Display name</label><input style={input} value={displayName} onChange={(e) => setDisplayName(e.target.value)} placeholder="Your name" /></div>
            <div><label style={label}>Company</label><input style={input} value={companyName} onChange={(e) => setCompanyName(e.target.value)} placeholder="Company name" /></div>
            <div style={{ display: "flex", alignItems: "end" }}>
              <button type="submit" style={primary} disabled={busy}>{busy ? "Opening..." : "Accept invitation and open portal"}</button>
            </div>
          </form>
        </div>
      )}

      {dashboard && !invitation && (
        <>
          <div style={card}>
            <h2 style={{ margin: "0 0 6px 0", fontSize: 20, fontWeight: 700, color: "var(--ip-ink)" }}>{dashboard.portal.name}</h2>
            <p style={{ margin: 0, fontSize: 13.5, color: "var(--ip-muted)" }}>
              {dashboard.portal.welcome_message || "Welcome to your portal."}
            </p>
            <div style={{ fontSize: 12.5, color: "var(--ip-muted)", marginTop: 8 }}>
              Signed in as <strong>{dashboard.membership.display_name || dashboard.membership.email}</strong> ({dashboard.membership.email})
              {dashboard.membership.company_name ? ` · ${dashboard.membership.company_name}` : ""}
            </div>
          </div>

          {dashboard.portal.portal_type === "customer" && (
            <>
              <div style={card}>
                <h3 style={{ margin: "0 0 12px 0", fontSize: 16, fontWeight: 700, color: "var(--ip-ink)" }}>Open a support ticket</h3>
                <form onSubmit={submitTicket} style={{ display: "grid", gap: 10 }}>
                  <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: 10 }}>
                    <div><label style={label}>Subject *</label><input style={input} required value={ticketSubject} onChange={(e) => setTicketSubject(e.target.value)} /></div>
                    <div>
                      <label style={label}>Priority</label>
                      <select style={input} value={ticketPriority} onChange={(e) => setTicketPriority(e.target.value)}>
                        <option value="low">Low</option>
                        <option value="medium">Medium</option>
                        <option value="high">High</option>
                        <option value="urgent">Urgent</option>
                      </select>
                    </div>
                  </div>
                  <div><label style={label}>Description *</label><textarea style={{ ...input, minHeight: 80 }} required value={ticketDescription} onChange={(e) => setTicketDescription(e.target.value)} /></div>
                  <div><button type="submit" style={primary} disabled={busy}>Submit ticket</button></div>
                </form>
              </div>
              <div style={card}>
                <h3 style={{ margin: "0 0 10px 0", fontSize: 16, fontWeight: 700 }}>Your tickets ({(dashboard.tickets || []).length})</h3>
                {(dashboard.tickets || []).length === 0 && <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>No tickets yet.</div>}
                {(dashboard.tickets || []).map((t) => (
                  <div key={t.id} style={{ fontSize: 13, padding: "6px 0", borderBottom: "1px solid var(--ip-line)" }}>
                    <strong>#{t.ticket_number}</strong> {t.subject} · <span style={{ textTransform: "capitalize" }}>{t.status}</span> · {t.priority}
                  </div>
                ))}
                {(dashboard.invoices || []).length > 0 && (
                  <>
                    <h4 style={{ margin: "16px 0 6px 0", fontSize: 14, fontWeight: 700 }}>Invoices</h4>
                    {(dashboard.invoices || []).map((i) => (
                      <div key={i.id} style={{ fontSize: 13, padding: "4px 0" }}>
                        <strong>{i.invoice_number}</strong> · {i.currency} {i.total_amount} · <span style={{ textTransform: "capitalize" }}>{i.status}</span>
                      </div>
                    ))}
                  </>
                )}
                {(dashboard.projects || []).length > 0 && (
                  <>
                    <h4 style={{ margin: "16px 0 6px 0", fontSize: 14, fontWeight: 700 }}>Projects</h4>
                    {(dashboard.projects || []).map((p) => (
                      <div key={p.id} style={{ fontSize: 13, padding: "4px 0" }}>
                        <strong>{p.name}</strong> · <span style={{ textTransform: "capitalize" }}>{p.status}</span>
                      </div>
                    ))}
                  </>
                )}
              </div>
            </>
          )}

          {dashboard.portal.portal_type === "partner" && (
            <>
              <div style={card}>
                <h3 style={{ margin: "0 0 12px 0", fontSize: 16, fontWeight: 700, color: "var(--ip-ink)" }}>Register a new deal</h3>
                <form onSubmit={submitDeal} style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                  <div><label style={label}>Customer company *</label><input style={input} required value={dealCompany} onChange={(e) => setDealCompany(e.target.value)} /></div>
                  <div><label style={label}>Contact name</label><input style={input} value={dealContact} onChange={(e) => setDealContact(e.target.value)} /></div>
                  <div><label style={label}>Contact email</label><input style={input} type="email" value={dealEmail} onChange={(e) => setDealEmail(e.target.value)} /></div>
                  <div><label style={label}>Deal value (INR)</label><input style={input} type="number" min="0" value={dealValue} onChange={(e) => setDealValue(e.target.value)} /></div>
                  <div style={{ gridColumn: "1 / -1" }}><label style={label}>Notes</label><input style={input} value={dealNotes} onChange={(e) => setDealNotes(e.target.value)} /></div>
                  <div style={{ gridColumn: "1 / -1" }}><button type="submit" style={primary} disabled={busy}>Submit deal registration</button></div>
                </form>
              </div>
              <div style={card}>
                <h3 style={{ margin: "0 0 10px 0", fontSize: 16, fontWeight: 700 }}>Your registered deals ({(dashboard.deals || []).length})</h3>
                {(dashboard.deals || []).length === 0 && <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>No deals yet.</div>}
                {(dashboard.deals || []).map((d) => (
                  <div key={d.id} style={{ fontSize: 13, padding: "8px 0", borderBottom: "1px solid var(--ip-line)" }}>
                    <strong>{d.company_name}</strong> · {d.currency} {(d.deal_value_cents / 100).toLocaleString()} · <span style={{ textTransform: "capitalize" }}>{d.status.replace("_", " ")}</span>
                    {d.notes && <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>{d.notes}</div>}
                  </div>
                ))}
              </div>
            </>
          )}

          {dashboard.portal.portal_type === "vendor" && (
            <>
              <div style={card}>
                <h3 style={{ margin: "0 0 12px 0", fontSize: 16, fontWeight: 700, color: "var(--ip-ink)" }}>Submit a compliance document</h3>
                <form onSubmit={submitCompliance} style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                  <div>
                    <label style={label}>Document type</label>
                    <select style={input} value={docType} onChange={(e) => setDocType(e.target.value)}>
                      <option value="gst">GST certificate</option>
                      <option value="msme">MSME / Udyam</option>
                      <option value="pan">PAN</option>
                      <option value="iso">ISO certificate</option>
                      <option value="insurance">Insurance</option>
                      <option value="other">Other</option>
                    </select>
                  </div>
                  <div><label style={label}>Document number</label><input style={input} value={docNumber} onChange={(e) => setDocNumber(e.target.value)} /></div>
                  <div><label style={label}>Valid until</label><input style={input} type="date" value={docValidUntil} onChange={(e) => setDocValidUntil(e.target.value)} /></div>
                  <div><label style={label}>Notes</label><input style={input} value={docNotes} onChange={(e) => setDocNotes(e.target.value)} /></div>
                  <div style={{ gridColumn: "1 / -1" }}><button type="submit" style={primary} disabled={busy}>Submit document</button></div>
                </form>
              </div>
              <div style={card}>
                <h3 style={{ margin: "0 0 10px 0", fontSize: 16, fontWeight: 700 }}>Your submissions ({(dashboard.compliance_submissions || []).length})</h3>
                {(dashboard.compliance_submissions || []).length === 0 && <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>No submissions yet.</div>}
                {(dashboard.compliance_submissions || []).map((c) => (
                  <div key={c.id} style={{ fontSize: 13, padding: "8px 0", borderBottom: "1px solid var(--ip-line)" }}>
                    <strong style={{ textTransform: "uppercase" }}>{c.document_type.replace("_", " ")}</strong>
                    {c.document_number ? ` · ${c.document_number}` : ""} · <span style={{ textTransform: "capitalize" }}>{c.status.replace("_", " ")}</span>
                    {c.valid_until ? ` · valid until ${c.valid_until}` : ""}
                  </div>
                ))}
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
