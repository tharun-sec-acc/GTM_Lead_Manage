"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import UiIcon from "../../components/ui-icon";
import { getApiBase } from "../../lib/api-config";
import { useAuth } from "../../lib/auth-context";

type Signal = {
 id: string;
 organization_id: string;
 lead_id: string;
 company_name: string;
 signal_type: string;
 title: string;
 description: string;
 source_url: string | null;
 publisher: string | null;
 confidence_score: number;
 status: string;
 action_taken: string | null;
 metadata_payload: Record<string, unknown>;
 detected_at: string;
};

type SignalStats = {
 total_signals: number;
 new_signals: number;
 followup_tasks: number;
 leadership_triggers: number;
 filing_triggers: number;
 competitor_triggers: number;
};

function RecordSignalForm({ onRecorded }: { onRecorded: () => void }) {
 const { fetchWithAuth } = useAuth();
 const [search, setSearch] = useState("");
 const [accounts, setAccounts] = useState<{ id: string; company_name: string }[]>([]);
 const [accountId, setAccountId] = useState("");
 const [searchStatus, setSearchStatus] = useState("");
 const [error, setError] = useState("");
 const [saving, setSaving] = useState(false);

 useEffect(() => {
   const controller = new AbortController();
   setSearchStatus("Looking up accounts…");
   const timeout = window.setTimeout(async () => {
     try {
       const query = new URLSearchParams({ query: search.trim(), limit: "25" });
       const response = await fetchWithAuth(`${getApiBase()}/crm/leads?${query}`, { signal: controller.signal });
       if (!response.ok) throw new Error("Lookup failed");
       const matches = await response.json();
       if (controller.signal.aborted) return;
       setAccounts(matches);
       setSearchStatus(matches.length ? "" : "No accounts found.");
     } catch {
       if (!controller.signal.aborted) setSearchStatus("Could not load accounts.");
     }
   }, 250);
   return () => {
     window.clearTimeout(timeout);
     controller.abort();
   };
 }, [search]);

 const submit = async (event: FormEvent<HTMLFormElement>) => {
   event.preventDefault();
   const fields = new FormData(event.currentTarget);
   setError("");
   setSaving(true);
   try {
     const response = await fetchWithAuth(`${getApiBase()}/api/signals`, {
       method: "POST",
       headers: { "Content-Type": "application/json" },
       body: JSON.stringify({
         lead_id: accountId,
         signal_type: fields.get("signal_type"),
         title: String(fields.get("title")).trim(),
         description: String(fields.get("description")).trim(),
         source_url: fields.get("source_url") || null,
         publisher: String(fields.get("publisher")).trim() || null,
       }),
     });
     if (!response.ok) throw new Error("Signal could not be saved");
     onRecorded();
   } catch {
     setError("Could not save the signal. Check the account, details, and source link.");
   } finally {
     setSaving(false);
   }
 };

 return (
   <form onSubmit={submit} style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 240px), 1fr))", gap: 16, background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 20, marginBottom: 22 }}>
     <label>Find an account
       <input value={search} onChange={(event) => { setSearch(event.target.value); setAccountId(""); setAccounts([]); }} type="search" placeholder="Company name or domain" />
     </label>
     <label>Account
       <select name="account" value={accountId} onChange={(event) => setAccountId(event.target.value)} required>
         <option value="">{searchStatus || "Choose an account"}</option>
         {accounts.map((account) => <option key={account.id} value={account.id}>{account.company_name}</option>)}
       </select>
     </label>
     <label>Type of update
       <select name="signal_type">
         <option value="market_update">General update</option>
         <option value="leadership_change">Leadership change</option>
         <option value="rfq_filing">Tender or request for quote</option>
         <option value="funding_round">Funding</option>
         <option value="company_expansion">Company expansion</option>
         <option value="hiring_activity">Hiring activity</option>
       </select>
     </label>
     <label>Title<input name="title" required maxLength={300} /></label>
     <label>Source link<input name="source_url" type="url" maxLength={500} placeholder="https://" /></label>
     <label>Publisher<input name="publisher" maxLength={120} /></label>
     <label style={{ gridColumn: "1 / -1" }}>What happened?<textarea name="description" required rows={3} maxLength={5000} /></label>
     <div style={{ gridColumn: "1 / -1" }}>
       <button type="submit" disabled={saving || !accountId}>{saving ? "Saving…" : "Save signal"}</button>
       {error && <p role="alert" style={{ color: "#9a3412" }}>{error}</p>}
     </div>
   </form>
 );
}

export default function SignalRadarPage() {
 const { fetchWithAuth, organization, user } = useAuth();
 const canWrite = Boolean(user?.is_superadmin || (organization?.role && organization.role !== "read_only"));
 const [showRecordForm, setShowRecordForm] = useState(false);
 const [signals, setSignals] = useState<Signal[]>([]);
 const [stats, setStats] = useState<SignalStats | null>(null);
 const [signalError, setSignalError] = useState(false);
 const [taxonomy, setTaxonomy] = useState<{ signal_type: string; opportunity: string }[]>([]);
 const [alertRules, setAlertRules] = useState<{ id: string; name: string; min_confidence: number }[]>([]);
 const [newRuleName, setNewRuleName] = useState("");
 const [filter, setFilter] = useState<string>("all");
 const [loading, setLoading] = useState<boolean>(true);
 const [actionNotice, setActionNotice] = useState<string>("");

 const API = getApiBase();

 const loadData = async () => {
 try {
 const headers: Record<string, string> = { Accept: "application/json" };

 const [resSignals, resStats] = await Promise.all([
 fetchWithAuth(`${API}/api/signals`, { headers, cache: "no-store" }),
 fetchWithAuth(`${API}/api/signals/stats`, { headers, cache: "no-store" }),
 ]);

 setSignalError(!resSignals.ok);
 if (resSignals.ok) {
 setSignals(await resSignals.json());
 }
 if (resStats.ok) {
 setStats(await resStats.json());
 }
 } catch {
 setSignalError(true);
 } finally {
 setLoading(false);
 }
 };

 useEffect(() => {
 loadData();
 const interval = setInterval(loadData, 30000);
 return () => clearInterval(interval);
 }, [organization?.id]);

 const handleAction = async (signalId: string) => {
 try {
 const headers: Record<string, string> = {
        "Content-Type": "application/json",
 Accept: "application/json",
 };

 const res = await fetchWithAuth(`${API}/api/signals/${signalId}/action`, {
 method: "POST",
 headers,
 body: JSON.stringify({ action_type: "create_task" }),
 });
 if (!res.ok) throw new Error("Could not create a CRM task.");
 setActionNotice("Follow-up added to CRM tasks.");
 void loadData();
 } catch {
 setActionNotice("Could not add the follow-up. Refresh the signals list and try again.");
 }
 };

 const handleDismiss = async (signalId: string) => {
 try {
 const headers: Record<string, string> = { Accept: "application/json" };

 const res = await fetchWithAuth(`${API}/api/signals/${signalId}/dismiss`, { method: "POST", headers });
 if (!res.ok) throw new Error("Could not dismiss signal.");
 setActionNotice("Signal dismissed.");
 void loadData();
 } catch {
 setActionNotice("Could not dismiss the signal. Refresh the list and try again.");
 }
 };

 const filteredSignals = signals.filter((s) => {
 if (filter === "all") return true;
 if (filter === "leadership") return s.signal_type === "leadership_change";
 if (filter === "filings") return ["rfq_filing", "mca_gst_change", "patent_grant"].includes(s.signal_type);
 if (filter === "competitors") return ["competitor_renewal", "competitor_review"].includes(s.signal_type);
 if (filter === "reviewed") return s.status !== "new";
 return true;
 });

 const getSignalBadge = (type: string) => {
 switch (type) {
 case "leadership_change":
 return { label: "Executive Leadership Change", bg: "#eff6ff", text: "#1d4ed8", border: "#bfdbfe", icon: "" };
 case "rfq_filing":
 return { label: "Tender / RFQ Procurement Filing", bg: "#f0fdf4", text: "#15803d", border: "var(--ip-success-soft)", icon: "" };
 case "competitor_renewal":
 return { label: "Competitor Renewal Window", bg: "#fefce8", text: "#a16207", border: "#fef08a", icon: "" };
 case "competitor_review":
 return { label: "Incumbent Negative Review Spike", bg: "#fff1f2", text: "#be123c", border: "#fecdd3", icon: "" };
 default:
 return { label: "Market Signal", bg: "#f8fafc", text: "#475569", border: "var(--ip-line)", icon: "" };
 }
 };

 return (
    <main style={{ padding: "28px 36px", maxWidth: 1440, margin: "0 auto", minHeight: "100vh" }}>
 {/* Top Header */}
      <div
 style={{
 background: "linear-gradient(135deg, #090d16 0%, #151b2e 50%, #1e1b4b 100%)",
 borderRadius: 18,
 padding: "30px 36px",
 color: "#ffffff",
 marginBottom: 24,
 boxShadow: "0 12px 30px -8px rgba(15, 23, 42, 0.4)",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 20,
 position: "relative",
 overflow: "hidden",
 }}
 >
 {/* Animated Radar Graphic */}
        <div style={{ position: "absolute", right: 28, top: "50%", transform: "translateY(-50%)", width: 150, height: 150, pointerEvents: "none", opacity: 0.25 }}>
          <div style={{ width: "100%", height: "100%", borderRadius: "50%", border: "2px solid #818cf8", position: "relative" }}>
            <div style={{ position: "absolute", inset: 22, borderRadius: "50%", border: "1px dashed #a5b4fc" }} />
            <div style={{ position: "absolute", inset: 48, borderRadius: "50%", border: "1px solid var(--ip-line-strong)" }} />
            <div style={{ position: "absolute", top: "50%", left: "50%", width: 9, height: 9, borderRadius: "50%", background: "#10b981", transform: "translate(-50%, -50%)" }} />
            <div
              style={{
                position: "absolute",
                top: 0,
                left: "50%",
                width: "50%",
                height: "50%",
                transformOrigin: "bottom left",
                background: "linear-gradient(45deg, rgba(99, 102, 241, 0.7) 0%, transparent 70%)",
                animation: "radarSweepAnim 4s linear infinite",
              }}
            />
          </div>
        </div>

        <div style={{ position: "relative", zIndex: 2, maxWidth: 860 }}>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "5px 14px", borderRadius: 999, background: "rgba(16, 185, 129, 0.15)", border: "1px solid rgba(16, 185, 129, 0.35)", color: "#6ee7b7", fontSize: 11.5, fontWeight: 700, marginBottom: 10, letterSpacing: "0.06em", textTransform: "uppercase" }}>
            <span style={{ width: 8, height: 8, borderRadius: "50%", background: "#10b981", display: "inline-block", boxShadow: "0 0 8px #10b981" }} />
 Sales intelligence
          </div>
          <h1 style={{ margin: "0 0 10px 0", fontSize: 28, fontWeight: 800, color: "#ffffff", letterSpacing: "-0.02em" }}>
 Market signals
          </h1>
          <p style={{ margin: 0, color: "#cbd5e1", fontSize: 14.5, lineHeight: 1.6 }}>
 Review updates about your accounts, check their sources, and create CRM follow-ups.
          </p>
        </div>

      </div>

 {actionNotice && (
        <div role="status"
 style={{
 background: "var(--ip-success-soft)",
 border: "1px solid var(--ip-success-soft)",
 color: "var(--ip-success)",
 padding: "14px 18px",
 borderRadius: 10,
 marginBottom: 22,
 fontSize: 14,
 fontWeight: 600,
 display: "flex",
 alignItems: "center",
 gap: 10,
 boxShadow: "0 2px 8px rgba(16, 185, 129, 0.1)",
 }}
 >
          {actionNotice}
        </div>
 )}

 {/* =========================================================
 TARGET ACCOUNT TRIGGERS & RESURRECTION
 ========================================================= */}
        <>
          {canWrite && <div style={{ display: "flex", justifyContent: "flex-end", marginBottom: 14 }}>
            <button type="button" aria-expanded={showRecordForm} onClick={() => setShowRecordForm(!showRecordForm)}>
              {showRecordForm ? "Close form" : "Record a signal"}
            </button>
          </div>}
          {canWrite && showRecordForm && <RecordSignalForm onRecorded={() => {
            setShowRecordForm(false);
            setFilter("all");
            setActionNotice("Signal recorded. Existing signals with the same source are reused.");
            void loadData();
          }} /> }
 {/* KPI Cards */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 14, marginBottom: 24 }}>
            <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
              <small style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>Recorded signals</small>
              <div style={{ fontSize: 24, fontWeight: 800, color: "var(--ip-ink)", marginTop: 4 }}>{stats ? stats.total_signals : "—"}</div>
              <span style={{ fontSize: 12, color: "#059669", fontWeight: 600 }}>In this workspace</span>
            </div>
            <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
              <small style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>New Unaddressed Triggers</small>
              <div style={{ fontSize: 24, fontWeight: 800, color: "#e11d48", marginTop: 4 }}>{stats ? stats.new_signals : "—"}</div>
              <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>Requiring rep action</span>
            </div>
            <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
              <small style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>Follow-ups created</small>
              <div style={{ fontSize: 24, fontWeight: 800, color: "var(--ip-primary)", marginTop: 4 }}>{stats ? stats.followup_tasks : "—"}</div>
              <span style={{ fontSize: 12, color: "var(--ip-primary)", fontWeight: 600 }}>Added to CRM tasks</span>
            </div>
            <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
              <small style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>Leadership &amp; Filings</small>
              <div style={{ fontSize: 24, fontWeight: 800, color: "var(--ip-ink)", marginTop: 4 }}>{stats ? stats.leadership_triggers + stats.filing_triggers : "—"}</div>
              <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>Recorded updates</span>
            </div>
          </div>

 {/* Filter Tabs */}
          <div style={{ display: "flex", gap: 8, marginBottom: 20, borderBottom: "1px solid var(--ip-line)", paddingBottom: 10, flexWrap: "wrap" }}>
 {[
 { id: "all", label: "All Triggers" },
 { id: "leadership", label: "Leadership Moves" },
 { id: "filings", label: "Tenders & Filings" },
 { id: "competitors", label: "Competitor Renewals" },
 { id: "reviewed", label: "Reviewed" },
 ].map((tab) => (
              <button
 key={tab.id}
 type="button"
 onClick={() => setFilter(tab.id)}
 style={{
 padding: "7px 14px",
 borderRadius: 8,
 border: "1px solid",
 borderColor: filter === tab.id ? "#4f46e5" : "#e2e8f0",
 background: filter === tab.id ? "#eef2ff" : "#ffffff",
 color: filter === tab.id ? "#4338ca" : "#475569",
 fontSize: 13,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 {tab.label}
              </button>
 ))}
          </div>

 {/* Triggers Stream */}
 {loading ? (
            <div style={{ textAlign: "center", padding: "60px 20px", color: "var(--ip-faint)" }}>
 Loading account signals…
            </div>
 ) : signalError ? (
            <div role="status" style={{ padding: 24, color: "#9a3412" }}>
              Could not load account signals. Try again in a moment.
            </div>
 ) : filteredSignals.length === 0 ? (
            <div style={{ textAlign: "center", padding: "60px 20px", background: "var(--ip-surface)", borderRadius: 12, border: "1px solid var(--ip-line)", color: "var(--ip-muted)" }}>
 No signals match this filter.
            </div>
 ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
 {filteredSignals.map((sig) => {
 const badge = getSignalBadge(sig.signal_type);
 const sourceUrl = sig.source_url && /^https?:\/\//i.test(sig.source_url) ? sig.source_url : null;
 const followupId = sig.action_taken === "CRM follow-up task created" && typeof sig.metadata_payload.followup_task_id === "string" ? sig.metadata_payload.followup_task_id : null;
 return (
                  <div
 key={sig.id}
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 12,
 padding: "18px 22px",
 display: "flex",
 flexDirection: "column",
 gap: 12,
 boxShadow: "0 2px 6px rgba(15, 23, 42, 0.04)",
 }}
 >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 12 }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                        <span
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 5,
 padding: "3px 10px",
 borderRadius: 6,
 background: badge.bg,
 color: badge.text,
 border: `1px solid ${badge.border}`,
 fontSize: 11.5,
 fontWeight: 700,
 }}
 >
                          <span>{badge.icon}</span> {badge.label}
                        </span>
                        <strong style={{ fontSize: 15, color: "var(--ip-ink)" }}>{sig.company_name}</strong>
                        <span style={{ fontSize: 11.5, color: "#059669", background: "var(--ip-success-soft)", border: "1px solid var(--ip-success-soft)", padding: "2px 8px", borderRadius: 999, fontWeight: 700 }}>
 {sourceUrl ? "Source linked" : "No source link"}
                        </span>
 {sig.status === "resurrected" && (
                          <span style={{ fontSize: 11.5, color: "var(--ip-primary)", background: "var(--ip-primary-soft)", border: "1px solid var(--ip-line-strong)", padding: "2px 8px", borderRadius: 999, fontWeight: 700 }}>
 Previously reviewed
                          </span>
 )}
                      </div>
                      <span style={{ fontSize: 12, color: "var(--ip-faint)" }}>
 Detected {new Date(sig.detected_at).toLocaleDateString()}
                      </span>
                    </div>

                    <div>
                      <h3 style={{ margin: "0 0 6px 0", fontSize: 16.5, fontWeight: 700, color: "var(--ip-ink)" }}>{sig.title}</h3>
                      <p style={{ margin: 0, color: "var(--ip-muted)", fontSize: 14, lineHeight: 1.6 }}>{sig.description}</p>
                    </div>

                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, borderTop: "1px solid #f1f5f9", paddingTop: 12 }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5, color: "var(--ip-muted)" }}>
                        <span>Source:</span>
 {sourceUrl ? (
                          <a href={sourceUrl} target="_blank" rel="noopener noreferrer" style={{ color: "var(--ip-primary)", fontWeight: 600, textDecoration: "underline" }}>
 {sig.publisher || "Open source"} <UiIcon name="arrowUpRight" size={12} />
                          </a>
 ) : (
                          <span style={{ fontWeight: 600 }}>{sig.publisher || "Publisher not recorded"}</span>
 )}
                      </div>

                      <div style={{ display: "flex", gap: 8 }}>
 {sig.status === "new" && canWrite ? (
                          <>
                            <button
 type="button"
 className="secondary"
 onClick={() => handleDismiss(sig.id)}
 style={{ padding: "7px 14px", borderRadius: 7, border: "1px solid var(--ip-line-strong)", background: "var(--ip-surface)", color: "var(--ip-muted)", fontSize: 12.5, fontWeight: 600, cursor: "pointer" }}
 >
 Dismiss
                            </button>
                            <button
 type="button"
 onClick={() => handleAction(sig.id)}
 style={{ padding: "7px 16px", borderRadius: 7, border: "none", background: "var(--ip-primary)", color: "var(--ip-on-primary)", fontSize: 12.5, fontWeight: 650, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 6 }}
 >
 Create CRM follow-up
                            </button>
                          </>
 ) : followupId ? (
                          <Link href={`/crm?task=${encodeURIComponent(followupId)}#open-tasks`} style={{ fontSize: 12.5, color: "var(--ip-primary)", fontWeight: 650 }}>
                            Open CRM follow-up
                          </Link>
 ) : (
                          <span style={{ fontSize: 12.5, color: "var(--ip-muted)", fontWeight: 650 }}>
                            {sig.status === "dismissed" ? "Dismissed" : sig.status === "new" ? "Needs review" : "Previously reviewed"}
                          </span>
 )}
                      </div>
                    </div>
                  </div>
 );
 })}
            </div>
 )}
        </>

      {/* Multi-Source 12-Signal Taxonomy & Configurable Alert Rules */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 16, marginTop: 24 }}>
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 18 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <h3 style={{ fontSize: 15, fontWeight: 700, margin: 0 }}>12-Signal Intelligence Taxonomy</h3>
            <button
              type="button"
              onClick={async () => {
                const res = await fetchWithAuth(`${getApiBase()}/signals/taxonomy`);
                if (res.ok) setTaxonomy((await res.json()).signals || []);
              }}
              style={{ fontSize: 12, padding: "4px 8px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", background: "var(--ip-surface)", cursor: "pointer" }}
            >
              Load
            </button>
          </div>
          <ul style={{ margin: 0, padding: "0 0 0 18px", fontSize: 12.5, color: "var(--ip-muted)" }}>
            {taxonomy.map((t) => <li key={t.signal_type}><strong>{t.signal_type}</strong>: {t.opportunity}</li>)}
            {taxonomy.length === 0 && <li style={{ color: "var(--ip-faint)" }}>Click Load to inspect all 12 supported buying signals.</li>}
          </ul>
        </div>

        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 18 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <h3 style={{ fontSize: 15, fontWeight: 700, margin: 0 }}>Signal Alert Rules</h3>
            <button
              type="button"
              onClick={async () => {
                const res = await fetchWithAuth(`${getApiBase()}/signals/alert-rules`);
                if (res.ok) setAlertRules(await res.json());
              }}
              style={{ fontSize: 12, padding: "4px 8px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", background: "var(--ip-surface)", cursor: "pointer" }}
            >
              Load
            </button>
          </div>
          <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
            <input
              type="text"
              value={newRuleName}
              onChange={(e) => setNewRuleName(e.target.value)}
              placeholder="Alert rule name..."
              style={{ flex: 1, padding: "6px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
            />
            <button
              type="button"
              onClick={async () => {
                if (!newRuleName.trim()) return;
                const res = await fetchWithAuth(`${getApiBase()}/signals/alert-rules`, {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ name: newRuleName.trim(), signal_types: ["government_tender", "funding_announcement"] }),
                });
                if (res.ok) {
                  const created = await res.json();
                  setAlertRules((prev) => [...prev, { ...created, min_confidence: 0.6 }]);
                  setNewRuleName("");
                }
              }}
              style={{ padding: "6px 12px", borderRadius: 6, background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
            >
              Add Rule
            </button>
          </div>
          <ul style={{ margin: 0, padding: "0 0 0 18px", fontSize: 13, color: "var(--ip-muted)" }}>
            {alertRules.map((r) => <li key={r.id}>{r.name} (min conf {r.min_confidence})</li>)}
            {alertRules.length === 0 && <li style={{ color: "var(--ip-faint)" }}>No alert rules configured yet.</li>}
          </ul>
        </div>
      </div>
    </main>
 );
}
