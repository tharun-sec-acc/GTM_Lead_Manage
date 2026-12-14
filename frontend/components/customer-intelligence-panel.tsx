"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../lib/auth-context";
import { getApiBase } from "../lib/api-config";

const API_BASE = getApiBase();

interface Ctx {
  lead?: Record<string, any>;
  contacts?: any[];
  identities?: any[];
  conversations?: any[];
  recent_calls?: any[];
  opportunities?: any[];
  open_tasks?: any[];
  pinned_notes?: any[];
  last_inbound_at?: string | null;
  briefing?: { version: number; content: string; generated_by: string; generated_at: string } | null;
}
interface TimelineItem { type: string; channel?: string; direction?: string; subject?: string; body?: string; status?: string; occurred_at?: string; source_id?: string }
interface Signal { kind?: string; severity?: string; message?: string; detail?: string }
interface Fact { id: string; fact_type?: string; fact_text: string; status: string; confidence?: number; source_type?: string }
interface Note { id: string; subject?: string; body?: string; category?: string; pinned?: boolean; occurred_at?: string; author_id?: string }
interface Duplicate { id: string; company_name?: string; domain?: string; email?: string; phone?: string; reasons: string[]; deterministic: boolean }
interface MergePreview {
  survivor: Record<string, any>;
  sources: { lead: { id: string; company_name?: string }; counts: Record<string, number>; field_differences: Record<string, any> }[];
  conflicts: { source_id?: string; issue: string }[];
  totals: Record<string, number>;
}

const sectionStyle: React.CSSProperties = {
  borderTop: "1px solid var(--ip-line)", paddingTop: 10, marginTop: 4,
};
const h4Style: React.CSSProperties = {
  fontSize: 11, fontWeight: 800, color: "var(--ip-primary)",
  textTransform: "uppercase", letterSpacing: "0.06em", margin: "0 0 6px",
};

function fmtTime(iso?: string | null) {
  if (!iso) return "—";
  try { return new Date(iso).toLocaleString(); } catch { return iso; }
}
function money(cents?: number, currency?: string) {
  if (cents == null) return "";
  return `${currency || ""} ${(cents / 100).toLocaleString()}`.trim();
}

/**
 * Right-panel customer intelligence for the omnichannel workspace.
 * Backed by /api/customer/* — deterministic context, cached briefing,
 * attention signals, facts and collaborative notes.
 */
export default function CustomerIntelligencePanel({ leadId }: { leadId: string }) {
  const { fetchWithAuth } = useAuth();
  const [ctx, setCtx] = useState<Ctx | null>(null);
  const [timeline, setTimeline] = useState<TimelineItem[]>([]);
  const [signals, setSignals] = useState<Signal[]>([]);
  const [facts, setFacts] = useState<Fact[]>([]);
  const [notes, setNotes] = useState<Note[]>([]);
  const [noteText, setNoteText] = useState("");
  const [noteCategory, setNoteCategory] = useState("general");
  const [showTimeline, setShowTimeline] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [duplicates, setDuplicates] = useState<Duplicate[]>([]);
  const [mergePreview, setMergePreview] = useState<MergePreview | null>(null);
  const [mergeSourceId, setMergeSourceId] = useState<string | null>(null);
  const [merging, setMerging] = useState(false);

  const load = useCallback(async () => {
    if (!leadId) return;
    setLoading(true);
    setError(null);
    try {
      const [c, t, s, f, n, d] = await Promise.all([
        fetchWithAuth(`${API_BASE}/api/customer/leads/${leadId}/context`),
        fetchWithAuth(`${API_BASE}/api/customer/leads/${leadId}/timeline?limit=25`),
        fetchWithAuth(`${API_BASE}/api/customer/leads/${leadId}/signals`),
        fetchWithAuth(`${API_BASE}/api/customer/leads/${leadId}/facts`),
        fetchWithAuth(`${API_BASE}/api/customer/leads/${leadId}/notes`),
        fetchWithAuth(`${API_BASE}/api/customer/leads/${leadId}/duplicates`),
      ]);
      if (c.ok) setCtx(await c.json());
      if (t.ok) { const j = await t.json(); setTimeline(Array.isArray(j) ? j : j?.items || []); }
      if (s.ok) setSignals((await s.json())?.signals || []);
      if (f.ok) setFacts(await f.json() || []);
      if (n.ok) { const j = await n.json(); setNotes(Array.isArray(j) ? j : j?.items || []); }
      if (d.ok) setDuplicates(await d.json() || []);
    } catch {
      setError("Customer intelligence unavailable.");
    } finally {
      setLoading(false);
    }
  }, [leadId, fetchWithAuth]);

  useEffect(() => { void load(); }, [load]);

  const refreshBriefing = async () => {
    setRefreshing(true);
    try {
      await fetchWithAuth(`${API_BASE}/api/customer/leads/${leadId}/briefing/refresh`, { method: "POST" });
      await load();
    } finally { setRefreshing(false); }
  };

  const addNote = async () => {
    if (!noteText.trim()) return;
    const res = await fetchWithAuth(`${API_BASE}/api/customer/notes`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        lead_id: leadId, body: noteText.trim(),
        category: noteCategory, activity_type: "note",
      }),
    });
    if (res.ok) { setNoteText(""); await load(); }
  };

  const togglePin = async (note: Note) => {
    await fetchWithAuth(`${API_BASE}/api/customer/notes/${note.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pinned: !note.pinned }),
    });
    await load();
  };

  const factAction = async (factId: string, action: "confirm" | "dispute") => {
    await fetchWithAuth(`${API_BASE}/api/customer/facts/${factId}/${action}`, { method: "POST" });
    await load();
  };

  const openMergePreview = async (sourceId: string) => {
    setMergeSourceId(sourceId);
    const res = await fetchWithAuth(`${API_BASE}/api/customer/leads/merge-preview`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ survivor_lead_id: leadId, source_lead_ids: [sourceId] }),
    });
    if (res.ok) setMergePreview(await res.json());
  };

  const dismissDuplicate = async (otherId: string) => {
    await fetchWithAuth(`${API_BASE}/api/customer/leads/${leadId}/duplicates/${otherId}/dismiss`, { method: "POST" });
    await load();
  };

  const executeMerge = async () => {
    if (!mergeSourceId) return;
    setMerging(true);
    try {
      const res = await fetchWithAuth(`${API_BASE}/api/customer/leads/merge`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ survivor_lead_id: leadId, source_lead_ids: [mergeSourceId], field_overrides: {} }),
      });
      if (res.ok) { setMergePreview(null); setMergeSourceId(null); await load(); }
    } finally { setMerging(false); }
  };

  if (!leadId) return null;
  if (loading && !ctx) {
    return <div style={{ padding: 14, color: "var(--ip-muted)", fontSize: 12 }}>Loading customer intelligence…</div>;
  }
  if (error && !ctx) {
    return <div style={{ padding: 14, color: "var(--ip-error)", fontSize: 12 }}>{error}</div>;
  }
  if (!ctx) return null;

  const lead = ctx.lead || {};
  const contacts = ctx.contacts || [];
  const identities = ctx.identities || [];
  const opportunities = ctx.opportunities || [];
  const openTasks = ctx.open_tasks || [];
  const recentCalls = ctx.recent_calls || [];
  const pinnedNotes = ctx.pinned_notes || [];
  const aiFacts = facts.filter(f => f.status === "ai_inferred");
  const confirmedFacts = facts.filter(f => f.status === "human_confirmed");

  return (
    <div data-testid="customer-intelligence" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {/* Attention signals */}
      {signals.length > 0 && (
        <div style={{ background: "var(--ip-warning-soft, #fffbeb)", border: "1px solid #fde68a", borderRadius: 10, padding: 10 }}>
          <h4 style={h4Style}>Needs attention</h4>
          {signals.slice(0, 4).map((s, i) => (
            <div key={i} style={{ fontSize: 12, color: "var(--ip-ink)", marginBottom: 3 }}>
              {s.message || s.detail || s.kind}
            </div>
          ))}
        </div>
      )}

      {/* Communication identities */}
      <section style={sectionStyle}>
        <h4 style={h4Style}>Contact methods</h4>
        {contacts.map((c: any) => (
          <div key={c.id} style={{ fontSize: 12, marginBottom: 4 }}>
            <strong>{c.name}</strong>
            {c.title && <span style={{ color: "var(--ip-muted)" }}> — {c.title}</span>}
            <div style={{ color: "var(--ip-muted)", fontSize: 11 }}>
              {c.email && <div>{c.email}</div>}{c.phone && <div>{c.phone}</div>}
            </div>
          </div>
        ))}
        {identities.map((i: any) => (
          <div key={i.id} style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5, padding: "2px 0" }}>
            <span style={{ color: "var(--ip-muted)" }}>{i.channel}: {i.address}</span>
            <span style={{
              fontSize: 9.5, fontWeight: 800, padding: "1px 6px", borderRadius: 4,
              background: i.verified ? "var(--ip-success-soft)" : i.status === "unresolved" ? "#fef3c7" : "var(--ip-surface-2)",
              color: i.verified ? "var(--ip-success)" : "var(--ip-muted)",
            }}>{i.verified ? "verified" : i.status}</span>
          </div>
        ))}
        {lead.phone && <div style={{ fontSize: 11.5, color: "var(--ip-muted)", marginTop: 4 }}>Phone: {lead.phone}</div>}
        {lead.email && <div style={{ fontSize: 11.5, color: "var(--ip-muted)" }}>Email: {lead.email}</div>}
      </section>

      {/* Stage / qualification */}
      <section style={sectionStyle}>
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
          <span style={{ color: "var(--ip-muted)" }}>Stage:</span>
          <strong>{lead.lifecycle_stage || "—"}</strong>
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginTop: 3 }}>
          <span style={{ color: "var(--ip-muted)" }}>Qualification:</span>
          <strong>{lead.qualification_status || "—"}</strong>
        </div>
        {ctx.last_inbound_at && (
          <div style={{ fontSize: 11, color: "var(--ip-muted)", marginTop: 4 }}>
            Last inbound: {fmtTime(ctx.last_inbound_at)}
          </div>
        )}
      </section>

      {/* Opportunities */}
      {opportunities.length > 0 && (
        <section style={sectionStyle}>
          <h4 style={h4Style}>Opportunities</h4>
          {opportunities.map((o: any) => (
            <div key={o.id} style={{ fontSize: 12, marginBottom: 4 }}>
              <strong>{o.name}</strong>
              <span style={{ color: "var(--ip-muted)" }}> — {o.status}{money(o.amount_cents, o.currency) ? ` · ${money(o.amount_cents, o.currency)}` : ""}</span>
            </div>
          ))}
        </section>
      )}

      {/* Open tasks */}
      {openTasks.length > 0 && (
        <section style={sectionStyle}>
          <h4 style={h4Style}>Open tasks</h4>
          {openTasks.slice(0, 6).map((t: any) => (
            <div key={t.id} style={{ fontSize: 12, marginBottom: 3 }}>
              {t.title}
              {t.due_at && <span style={{ color: "var(--ip-muted)" }}> · due {fmtTime(t.due_at)}</span>}
            </div>
          ))}
        </section>
      )}

      {/* Recent calls */}
      {recentCalls.length > 0 && (
        <section style={sectionStyle}>
          <h4 style={h4Style}>Recent calls</h4>
          {recentCalls.slice(0, 5).map((c: any) => (
            <div key={c.id} style={{ fontSize: 11.5, marginBottom: 3, color: "var(--ip-muted)" }}>
              {c.direction} · {c.status} · {c.duration_seconds || 0}s
              {c.disposition_code && ` · ${c.disposition_code}`}
              {c.simulated && " · simulated"}
              <div style={{ fontSize: 10.5 }}>{fmtTime(c.created_at)}</div>
            </div>
          ))}
        </section>
      )}

      {/* Pinned notes */}
      {pinnedNotes.length > 0 && (
        <section style={sectionStyle}>
          <h4 style={h4Style}>Pinned notes</h4>
          {pinnedNotes.map((n: any) => (
            <div key={n.id} style={{ fontSize: 12, marginBottom: 5, background: "var(--ip-paper)", borderRadius: 8, padding: "6px 8px" }}>
              {n.subject && <strong style={{ display: "block", fontSize: 11.5 }}>{n.subject}</strong>}
              <span style={{ color: "var(--ip-ink)" }}>{n.body}</span>
            </div>
          ))}
        </section>
      )}

      {/* AI briefing */}
      <section style={sectionStyle}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
          <h4 style={{ ...h4Style, margin: 0 }}>AI briefing</h4>
          <button type="button" onClick={refreshBriefing} disabled={refreshing}
            style={{ fontSize: 10.5, padding: "2px 8px", borderRadius: 6, border: "1px solid var(--ip-line)", background: "var(--ip-surface)", cursor: "pointer" }}>
            {refreshing ? "Refreshing…" : "Refresh"}
          </button>
        </div>
        {ctx.briefing ? (
          <div style={{ fontSize: 12, color: "var(--ip-ink)", whiteSpace: "pre-wrap" }}>
            {ctx.briefing.content}
            <div style={{ fontSize: 10, color: "var(--ip-muted)", marginTop: 4 }}>
              v{ctx.briefing.version} · {ctx.briefing.generated_by} · {fmtTime(ctx.briefing.generated_at)}
            </div>
          </div>
        ) : (
          <p style={{ fontSize: 12, color: "var(--ip-muted)", margin: 0 }}>No briefing yet — refresh to generate.</p>
        )}
      </section>

      {/* Customer facts */}
      {(confirmedFacts.length + aiFacts.length) > 0 && (
        <section style={sectionStyle}>
          <h4 style={h4Style}>Known facts</h4>
          {confirmedFacts.map(f => (
            <div key={f.id} style={{ fontSize: 12, marginBottom: 4 }}>
              <span style={{ color: "var(--ip-ink)" }}>{f.fact_text}</span>
              <span style={{ fontSize: 9.5, marginLeft: 6, color: "var(--ip-success)" }}>confirmed</span>
            </div>
          ))}
          {aiFacts.map(f => (
            <div key={f.id} style={{ fontSize: 12, marginBottom: 4, opacity: 0.85 }}>
              <span style={{ color: "var(--ip-ink)" }}>{f.fact_text}</span>
              <span style={{ fontSize: 9.5, marginLeft: 6, color: "var(--ip-muted)" }}>AI-inferred</span>
              <span style={{ marginLeft: 6 }}>
                <button type="button" onClick={() => factAction(f.id, "confirm")}
                  style={{ fontSize: 10, padding: "0 5px", borderRadius: 4, border: "1px solid var(--ip-line)", background: "none", cursor: "pointer" }}>✓</button>
                <button type="button" onClick={() => factAction(f.id, "dispute")}
                  style={{ fontSize: 10, padding: "0 5px", borderRadius: 4, border: "1px solid var(--ip-line)", background: "none", cursor: "pointer", marginLeft: 3 }}>✗</button>
              </span>
            </div>
          ))}
        </section>
      )}

      {/* Unified timeline (lazy) */}
      <section style={sectionStyle}>
        <button type="button" onClick={() => setShowTimeline(v => !v)}
          style={{ fontSize: 11, fontWeight: 800, color: "var(--ip-primary)", textTransform: "uppercase", background: "none", border: "none", cursor: "pointer", padding: 0 }}>
          {showTimeline ? "▾ Hide" : "▸ Show"} unified timeline ({timeline.length})
        </button>
        {showTimeline && (
          <div style={{ marginTop: 8, maxHeight: 260, overflowY: "auto" }}>
            {timeline.length === 0 && <p style={{ fontSize: 12, color: "var(--ip-muted)" }}>No cross-channel activity yet.</p>}
            {timeline.map((it, i) => (
              <div key={i} style={{ fontSize: 11.5, padding: "4px 0", borderBottom: "1px solid var(--ip-surface-2)" }}>
                <span style={{ color: "var(--ip-muted)" }}>[{it.type}{it.channel ? ` · ${it.channel}` : ""}{it.direction ? ` · ${it.direction}` : ""}]</span>{" "}
                <strong>{it.subject || it.status || ""}</strong>
                {it.body && <div style={{ color: "var(--ip-muted)", fontSize: 11 }}>{String(it.body).slice(0, 120)}</div>}
                <div style={{ fontSize: 10, color: "var(--ip-muted)" }}>{fmtTime(it.occurred_at)}</div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Duplicate detection + merge */}
      {duplicates.length > 0 && (
        <section style={sectionStyle}>
          <h4 style={h4Style}>Possible duplicates ({duplicates.length})</h4>
          {duplicates.map(d => (
            <div key={d.id} style={{ fontSize: 12, marginBottom: 6, background: "var(--ip-paper)", borderRadius: 8, padding: "6px 8px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong style={{ fontSize: 11.5 }}>{d.company_name || d.id}</strong>
                {d.deterministic
                  ? <span style={{ fontSize: 9.5, color: "var(--ip-success)" }}>exact match</span>
                  : <span style={{ fontSize: 9.5, color: "var(--ip-muted)" }}>possible</span>}
              </div>
              <div style={{ fontSize: 10.5, color: "var(--ip-muted)" }}>
                {d.reasons.join(" · ")}{d.email ? ` · ${d.email}` : ""}
              </div>
              <div style={{ marginTop: 4, display: "flex", gap: 6 }}>
                <button type="button" onClick={() => openMergePreview(d.id)}
                  style={{ fontSize: 10.5, padding: "2px 8px", borderRadius: 6, border: "1px solid var(--ip-line)", background: "var(--ip-surface)", cursor: "pointer" }}>
                  Review merge
                </button>
                <button type="button" onClick={() => dismissDuplicate(d.id)}
                  style={{ fontSize: 10.5, padding: "2px 8px", borderRadius: 6, border: "1px solid var(--ip-line)", background: "none", cursor: "pointer", color: "var(--ip-muted)" }}>
                  Dismiss
                </button>
              </div>
            </div>
          ))}
        </section>
      )}

      {/* Merge preview modal */}
      {mergePreview && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.35)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 60 }}
          onClick={() => { setMergePreview(null); setMergeSourceId(null); }}>
          <div style={{ background: "var(--ip-surface)", borderRadius: 12, padding: 18, width: 420, maxHeight: "80vh", overflowY: "auto" }}
            onClick={e => e.stopPropagation()}>
            <h3 style={{ margin: "0 0 10px", fontSize: 14 }}>Merge preview</h3>
            <p style={{ fontSize: 12, color: "var(--ip-muted)", margin: "0 0 10px" }}>
              Survivor: <strong>{mergePreview.survivor?.company_name || mergePreview.survivor?.id}</strong>
            </p>
            {mergePreview.sources.map(s => (
              <div key={s.lead.id} style={{ fontSize: 12, marginBottom: 10, border: "1px solid var(--ip-line)", borderRadius: 8, padding: 8 }}>
                <strong>{s.lead.company_name || s.lead.id}</strong> will be merged in:
                <div style={{ color: "var(--ip-muted)", fontSize: 11, marginTop: 4 }}>
                  {Object.entries(s.counts).filter(([, v]) => v > 0)
                    .map(([k, v]) => `${v} ${k}`).join(" · ") || "no records"}
                </div>
                {Object.keys(s.field_differences).length > 0 && (
                  <div style={{ fontSize: 10.5, color: "var(--ip-muted)", marginTop: 4 }}>
                    Conflicting fields: {Object.keys(s.field_differences).join(", ")}
                  </div>
                )}
              </div>
            ))}
            {mergePreview.conflicts.length > 0 && (
              <p style={{ fontSize: 11.5, color: "var(--ip-danger, #b91c1c)" }}>
                {mergePreview.conflicts.map(c => c.issue).join("; ")}
              </p>
            )}
            <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
              <button type="button" onClick={executeMerge} disabled={merging || mergePreview.conflicts.length > 0}
                style={{ flex: 1, fontSize: 12, fontWeight: 700, padding: "7px 0", borderRadius: 8, border: "none",
                  background: mergePreview.conflicts.length ? "var(--ip-muted)" : "var(--ip-primary)",
                  color: "var(--ip-on-primary)", cursor: merging ? "wait" : "pointer" }}>
                {merging ? "Merging…" : "Confirm merge"}
              </button>
              <button type="button" onClick={() => { setMergePreview(null); setMergeSourceId(null); }}
                style={{ fontSize: 12, padding: "7px 14px", borderRadius: 8, border: "1px solid var(--ip-line)", background: "none", cursor: "pointer" }}>
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Notes composer + list */}
      <section style={sectionStyle}>
        <h4 style={h4Style}>Internal notes</h4>
        <div style={{ display: "flex", gap: 6, marginBottom: 6 }}>
          <select value={noteCategory} onChange={e => setNoteCategory(e.target.value)}
            style={{ fontSize: 11, padding: "4px 6px", borderRadius: 6, border: "1px solid var(--ip-line)", background: "var(--ip-surface)" }}>
            {["general", "customer_requirement", "sales_opportunity", "pricing_discussion", "objection", "meeting_summary", "support_issue", "risk", "follow_up"].map(c => (
              <option key={c} value={c}>{c.replace(/_/g, " ")}</option>
            ))}
          </select>
        </div>
        <textarea value={noteText} onChange={e => setNoteText(e.target.value)}
          placeholder="Add an internal note (never sent to the customer)…"
          rows={2}
          style={{ width: "100%", fontSize: 12, padding: 8, borderRadius: 8, border: "1px solid var(--ip-line)", resize: "vertical", boxSizing: "border-box" }} />
        <button type="button" onClick={addNote} disabled={!noteText.trim()}
          style={{ marginTop: 4, fontSize: 11.5, fontWeight: 700, padding: "5px 12px", borderRadius: 8, border: "none", background: "var(--ip-primary)", color: "var(--ip-on-primary)", cursor: "pointer" }}>
          Add note
        </button>
        {notes.slice(0, 8).map(n => (
          <div key={n.id} style={{ fontSize: 12, marginTop: 8, background: "var(--ip-paper)", borderRadius: 8, padding: "6px 8px", borderLeft: "3px solid var(--ip-primary)" }}>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ fontSize: 10.5, color: "var(--ip-muted)" }}>{n.category || "general"}{n.pinned ? " · 📌" : ""}</span>
              <button type="button" onClick={() => togglePin(n)} title={n.pinned ? "Unpin" : "Pin"}
                style={{ background: "none", border: "none", cursor: "pointer", fontSize: 11 }}>{n.pinned ? "📌" : "☆"}</button>
            </div>
            {n.subject && <strong style={{ fontSize: 11.5 }}>{n.subject}</strong>}
            <div>{n.body}</div>
            <div style={{ fontSize: 10, color: "var(--ip-muted)" }}>{fmtTime(n.occurred_at)}</div>
          </div>
        ))}
      </section>
    </div>
  );
}
