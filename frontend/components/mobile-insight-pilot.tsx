"use client";

import { useEffect, useMemo, useState } from "react";
import { getApiBase } from "../lib/api-config";
import { useAuth } from "../lib/auth-context";
import BrandLink from "./brand-link";

type Lead = {
  id: string;
  company_name: string;
  email: string | null;
  phone: string | null;
  lifecycle_stage: string | null;
  qualification_status: string | null;
  remarks: string | null;
  location: string | null;
};

type Followup = {
  id: string;
  title: string;
  description?: string | null;
  status: string;
  priority: string;
  due_at?: string | null;
  lead_id?: string | null;
  company_name?: string | null;
};

const API = getApiBase();

function dateLabel(value?: string | null) {
  if (!value) return "No due date";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "No due date" : date.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

export default function MobileInsightPilot() {
  const { fetchWithAuth } = useAuth();
  const [query, setQuery] = useState("");
  const [leads, setLeads] = useState<Lead[]>([]);
  const [selected, setSelected] = useState<Lead | null>(null);
  const [followups, setFollowups] = useState<Followup[]>([]);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const [completingId, setCompletingId] = useState<string | null>(null);
  const [draft, setDraft] = useState({ lifecycle_stage: "lead", qualification_status: "unqualified", remarks: "" });

  const openFollowups = useMemo(() => followups.filter(item => item.status === "open"), [followups]);

  async function searchLeads(value = query) {
    if (!value.trim()) {
      setLeads([]);
      setNotice("Enter a company, domain, or email to search.");
      return;
    }
    setLoading(true);
    setNotice("");
    try {
      const response = await fetchWithAuth(`${API}/api/crm/leads?query=${encodeURIComponent(value.trim())}&limit=20`);
      if (!response.ok) throw new Error("Could not search leads.");
      setLeads(await response.json());
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not search leads.");
    } finally {
      setLoading(false);
    }
  }

  async function loadFollowups() {
    try {
      const response = await fetchWithAuth(`${API}/api/crm/tasks?status=open&limit=50`);
      if (response.ok) setFollowups(await response.json());
    } catch {
      setNotice("Follow-ups are unavailable right now.");
    }
  }

  useEffect(() => {
    loadFollowups();
    (async () => {
      try {
        const response = await fetchWithAuth(`${API}/api/crm/leads?limit=8`);
        if (response.ok) setLeads(await response.json());
      } catch { /* recent leads are best-effort */ }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function chooseLead(lead: Lead) {
    setSelected(lead);
    setDraft({
      lifecycle_stage: lead.lifecycle_stage || "lead",
      qualification_status: lead.qualification_status || "unqualified",
      remarks: lead.remarks || "",
    });
    setNotice("");
  }

  async function saveLead() {
    if (!selected) return;
    setSaving(true);
    setNotice("");
    try {
      const response = await fetchWithAuth(`${API}/api/crm/leads/${selected.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(draft),
      });
      if (!response.ok) throw new Error("Could not update this lead.");
      const updated = await response.json();
      setSelected(updated);
      setLeads(items => items.map(item => item.id === updated.id ? updated : item));
      setNotice("Lead updated");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not update this lead.");
    } finally {
      setSaving(false);
    }
  }

  async function completeFollowup(id: string) {
    setCompletingId(id);
    try {
      const response = await fetchWithAuth(`${API}/api/crm/tasks/${id}/complete`, { method: "POST" });
      if (!response.ok) throw new Error("Could not complete this follow-up.");
      setFollowups(items => items.filter(item => item.id !== id));
      setNotice("Follow-up completed");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not complete this follow-up.");
    } finally {
      setCompletingId(null);
    }
  }

  return (
    <main className="mobile-pilot" aria-label="Insight Pilot mobile workspace">
      <header className="mobile-pilot-header">
        <div>
          <BrandLink href="/dashboard" />
          <h1>Today&apos;s selling desk</h1>
          <p>Search a lead, update it, and stay on top of follow-ups.</p>
          <p className="mobile-pilot-meta" style={{ marginTop: 6 }}>
            {openFollowups.length} open follow-up{openFollowups.length === 1 ? "" : "s"}
            {" · "}{leads.length} lead{leads.length === 1 ? "" : "s"} in view
          </p>
        </div>
      </header>

      <section className="mobile-pilot-search" aria-labelledby="mobile-pilot-search-title">
        <label id="mobile-pilot-search-title" htmlFor="pilot-lead-search">Search leads</label>
        <form className="mobile-pilot-search-row" onSubmit={event => { event.preventDefault(); searchLeads(); }}>
          <input id="pilot-lead-search" value={query} onChange={event => setQuery(event.target.value)} onKeyDown={event => event.key === "Enter" && searchLeads()} placeholder="Company, domain, or email" />
          {query && <button type="button" className="mobile-pilot-clear" onClick={() => { setQuery(""); setLeads([]); setNotice(""); }} aria-label="Clear lead search">×</button>}
          <button type="submit" disabled={loading || !query.trim()}>{loading ? "Searching…" : "Search"}</button>
        </form>
        {notice && !selected && <p className="mobile-pilot-inline-notice" role="status">{notice}</p>}
        {leads.length > 0 && (
          <div className="mobile-pilot-results">
            {leads.map(lead => <button type="button" key={lead.id} onClick={() => chooseLead(lead)} className={selected?.id === lead.id ? "selected" : ""}>
              <strong>{lead.company_name}</strong><span>{lead.location || lead.email || "Open lead"}</span>
            </button>)}
          </div>
        )}
      </section>

      {selected && (
        <section className="mobile-pilot-card" aria-labelledby="mobile-pilot-lead-title">
          <div className="mobile-pilot-card-heading"><div><span className="mobile-pilot-label">Selected lead</span><h2 id="mobile-pilot-lead-title">{selected.company_name}</h2></div><button type="button" className="mobile-pilot-text-button" onClick={() => setSelected(null)}>Close</button></div>
          <div className="mobile-pilot-meta">{selected.email || "No email"} {selected.phone ? `· ${selected.phone}` : ""}</div>
          <label>Lifecycle stage<select value={draft.lifecycle_stage} onChange={event => setDraft({ ...draft, lifecycle_stage: event.target.value })}><option value="lead">Lead</option><option value="qualified">Qualified</option><option value="opportunity">Opportunity</option><option value="customer">Customer</option></select></label>
          <label>Qualification<select value={draft.qualification_status} onChange={event => setDraft({ ...draft, qualification_status: event.target.value })}><option value="unqualified">Unqualified</option><option value="qualified">Qualified</option><option value="disqualified">Disqualified</option></select></label>
          <label>Notes<textarea value={draft.remarks} onChange={event => setDraft({ ...draft, remarks: event.target.value })} rows={3} placeholder="Add a useful note" /></label>
          <button type="button" className="mobile-pilot-primary" onClick={saveLead} disabled={saving}>{saving ? "Saving…" : "Save lead update"}</button>
        </section>
      )}

      <section className="mobile-pilot-card mobile-pilot-followups" aria-labelledby="mobile-pilot-followups-title">
        <div className="mobile-pilot-card-heading"><div><span className="mobile-pilot-label">Your queue</span><h2 id="mobile-pilot-followups-title">Follow-ups</h2></div><div className="mobile-pilot-heading-actions"><button type="button" className="mobile-pilot-text-button" onClick={loadFollowups}>Refresh</button><span className="mobile-pilot-count">{openFollowups.length}</span></div></div>
        {openFollowups.length === 0 ? <p className="mobile-pilot-empty">Nothing due — enjoy the quiet, or search a lead above to get ahead.</p> : openFollowups.map(item => {
            const due = item.due_at ? new Date(item.due_at).getTime() : null;
            const overdue = due !== null && due < Date.now();
            const dueToday = due !== null && !overdue && due < Date.now() + 86400000;
            return <article key={item.id} className="mobile-pilot-followup"><div><strong>{item.title}</strong><span>{item.company_name || "General follow-up"}</span><small style={overdue ? { color: "#dc2626", fontWeight: 700 } : dueToday ? { color: "#d97706", fontWeight: 700 } : undefined}>{dateLabel(item.due_at)}{overdue ? " · overdue" : dueToday ? " · due today" : ""} · {item.priority} priority</small></div><button type="button" onClick={() => completeFollowup(item.id)} disabled={completingId === item.id} aria-label={`Complete ${item.title}`}>{completingId === item.id ? "…" : "Done"}</button></article>;
          })}
      </section>

      {notice && <p className="mobile-pilot-notice" role="status">{notice}</p>}
    </main>
  );
}
