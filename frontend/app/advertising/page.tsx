"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";
import AICoBuilderModal, { type AICoBuilderResult } from "../../components/ai-co-builder";
import UiIcon from "../../components/ui-icon";

const API_BASE = getApiBase();

interface ProviderInfo {
 provider: string;
 name: string;
 app_configured: boolean;
 capabilities: string[];
 writes_supported: boolean;
 simulation_enabled?: boolean;
 requires: string[];
}

interface Connection {
 id: string;
 provider: string;
 external_account_id: string;
 account_name: string | null;
 status: string;
 has_credentials: boolean;
 last_synced_at: string | null;
 last_error: string | null;
}

interface CampaignRow {
 id: string;
 provider: string;
 external_id: string;
 name: string;
 status: string | null;
 currency: string;
 spend_cents: number;
 impressions: number;
 clicks: number;
 provider_leads: number;
 crm_leads: number;
 qualified_leads: number;
 opportunities: number;
 won_deals: number;
 won_value_cents: number;
 cost_per_lead_cents: number | null;
 cost_per_qualified_lead_cents: number | null;
 paid_values_by_currency: Record<string, number>;
 won_values_by_currency: Record<string, number>;
 recorded_paid_roas: number | null;
 roas: number | null;
}

interface CurrencyReport {
 currency: string;
 spend_cents: number;
 won_value_cents: number;
 recorded_paid_value_cents: number;
 ctr_pct: number | null;
 cost_per_click_cents: number | null;
 cost_per_mille_cents: number | null;
 cost_per_lead_cents: number | null;
 cost_per_qualified_lead_cents: number | null;
 cost_per_won_customer_cents: number | null;
 recorded_paid_roas: number | null;
}

interface CampaignReport {
 campaigns: CampaignRow[];
 totals: {
  impressions: number;
  clicks: number;
  provider_leads: number;
  crm_leads: number;
  qualified_leads: number;
  opportunities: number;
  won_deals: number;
  won_customers: number;
  recorded_paid_invoices: number;
 };
 currencies: CurrencyReport[];
 cohort: { start: string | null; end: string | null };
 attribution_model: string;
 caveat: string;
}

interface CaptureForm {
 id: string;
 name: string;
 slug: string;
 provider: string;
 provider_form_id: string | null;
 submission_count: number;
 is_active: boolean;
 requires_consent: boolean;
}

const EMPTY_FORM_DRAFT = {
 name: "",
 slug: "",
 provider: "website",
 provider_form_id: "",
 consent_text: "",
};

function money(cents: number | null, currency = "INR"): string {
 if (cents === null || cents === undefined) return "—";
 const symbol = currency === "INR" ? "₹" : `${currency} `;
 return `${symbol}${(cents / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
}

function when(value: string | null): string {
 if (!value) return "Never";
 const date = new Date(value);
 if (Number.isNaN(date.getTime())) return "—";
 return date.toLocaleString(undefined, {
 day: "numeric",
 month: "short",
 hour: "2-digit",
 minute: "2-digit",
 });
}

const panel: React.CSSProperties = {
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 12,
 padding: 20,
 marginBottom: 20,
};

const subtle: React.CSSProperties = { fontSize: 13, color: "var(--ip-muted)", margin: 0 };

const input: React.CSSProperties = {
 padding: "8px 10px",
 borderRadius: 8,
 border: "1px solid var(--ip-line-strong)",
 fontSize: 13,
 width: "100%",
};

const th: React.CSSProperties = {
 textAlign: "left",
 fontSize: 11,
 textTransform: "uppercase",
 letterSpacing: "0.04em",
 color: "var(--ip-muted)",
 padding: "8px 10px",
 borderBottom: "1px solid var(--ip-line)",
 whiteSpace: "nowrap",
};

const td: React.CSSProperties = {
 padding: "10px",
 fontSize: 13,
 color: "var(--ip-ink)",
 borderBottom: "1px solid #f1f5f9",
 whiteSpace: "nowrap",
};

export default function AdvertisingPage() {
 const { organization, fetchWithAuth } = useAuth();
 const [providers, setProviders] = useState<ProviderInfo[]>([]);
 const [connections, setConnections] = useState<Connection[]>([]);
 const [report, setReport] = useState<CampaignReport | null>(null);
 const [dateDraft, setDateDraft] = useState({ start: "", end: "" });
 const [dateRange, setDateRange] = useState({ start: "", end: "" });
 const [forms, setForms] = useState<CaptureForm[]>([]);
 const [loading, setLoading] = useState(true);
 const [busy, setBusy] = useState<string | null>(null);
 const [error, setError] = useState<string | null>(null);
 const [status, setStatus] = useState<string | null>(null);
 const [snippet, setSnippet] = useState<string | null>(null);
 const [connect, setConnect] = useState({
 provider: "meta",
 external_account_id: "",
 account_name: "",
 access_token: "",
 login_customer_id: "",
 developer_token: "",
 });
 const [formDraft, setFormDraft] = useState(EMPTY_FORM_DRAFT);
 const [simulating, setSimulating] = useState(false);
 const [simProvider, setSimProvider] = useState<"google" | "meta">("google");
 const [simLead, setSimLead] = useState({
 lead_name: "Rohan Deshmukh",
 lead_email: "rohan.deshmukh@enterprisegrid.io",
 lead_phone: "+919876543210",
 company_name: "EnterpriseGrid AI",
 job_title: "Head of Engineering",
 });
 const [simResult, setSimResult] = useState<{ status: string; message: string; lead_id?: string; form_name?: string } | null>(null);
 const [showAiModal, setShowAiModal] = useState(false);
 const [aiAdStrategy, setAiAdStrategy] = useState<any | null>(null);
 const [origin, setOrigin] = useState("");
 useEffect(() => {
  setOrigin(window.location.origin);
 }, []);

 const role = organization?.role || "";
 const canManage = ["owner", "admin", "super_admin", "manager"].includes(role);

 const handleApplyAiAdCampaign = (result: AICoBuilderResult) => {
 setAiAdStrategy(result.generated_content);
 setError(null);
 const form = result.generated_content?.lead_form;
 if (!form) {
 setStatus("Your ad copy is ready to review.");
 return;
 }
 setFormDraft({
 ...EMPTY_FORM_DRAFT,
 name: form.name || result.name,
 slug: form.slug || `demo-${Date.now()}`,
 consent_text: form.consent_text || "",
 });
 setStatus("Your ad copy and form draft are ready. Review the form before creating it.");
 };

 const load = useCallback(async () => {
 try {
 const query = new URLSearchParams();
 if (dateRange.start) query.set("start", dateRange.start);
 if (dateRange.end) query.set("end", dateRange.end);
 const [providersRes, connectionsRes, reportRes, formsRes] = await Promise.all([
 fetchWithAuth(`${API_BASE}/advertising/providers`),
 fetchWithAuth(`${API_BASE}/advertising/connections`),
 fetchWithAuth(`${API_BASE}/advertising/reports/campaigns?${query}`),
 fetchWithAuth(`${API_BASE}/advertising/forms`),
 ]);
 if (providersRes.ok) setProviders(await providersRes.json());
 if (connectionsRes.ok) setConnections(await connectionsRes.json());
 if (reportRes.ok) {
   setReport(await reportRes.json());
 } else {
   setReport(null);
   throw new Error("Could not load campaign performance.");
 }
 if (formsRes.ok) setForms(await formsRes.json());
 setError(null);
 } catch {
 setError("Could not reach the advertising workspace.");
 } finally {
 setLoading(false);
 }
 }, [fetchWithAuth, dateRange]);

 useEffect(() => {
 load();
 }, [load]);

 const saveConnection = async (event: React.FormEvent) => {
 event.preventDefault();
 setBusy("connect");
 setError(null);
 setStatus(null);
 try {
 const res = await fetchWithAuth(`${API_BASE}/advertising/connections`, {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({
 provider: connect.provider,
 external_account_id: connect.external_account_id.trim(),
 account_name: connect.account_name.trim() || null,
 access_token: connect.access_token.trim() || null,
 login_customer_id: connect.login_customer_id.trim() || null,
 }),
 });
 const payload = await res.json();
 if (!res.ok) throw new Error(payload.detail || "Could not save the account.");
 setStatus(
 payload.status === "connected"
 ? "Advertising account saved with encrypted credentials."
 : "Account saved. Add a provider-approved token to enable sync.",
 );
 setConnect({
 provider: connect.provider,
 external_account_id: "",
 account_name: "",
 access_token: "",
 login_customer_id: "",
 developer_token: "",
 });
 await load();
 } catch (err) {
 setError(err instanceof Error ? err.message : "Could not save the account.");
 } finally {
 setBusy(null);
 }
 };

 const runSimulator = async () => {
 setSimulating(true);
 setSimResult(null);
 setError(null);
 setStatus(null);
 try {
 const res = await fetchWithAuth(`${API_BASE}/advertising/simulate-webhook`, {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({
 provider: simProvider,
 lead_name: simLead.lead_name,
 lead_email: simLead.lead_email,
 lead_phone: simLead.lead_phone,
 company_name: simLead.company_name,
 job_title: simLead.job_title,
 }),
 });
 const data = await res.json();
 if (!res.ok) throw new Error(data.detail || "Simulation failed");
 setSimResult(data);
 setStatus(`✓ Webhook simulated successfully! Lead created with ID: ${data.lead_id}`);
 await load();
 } catch (err) {
 setError(err instanceof Error ? err.message : "Simulation failed");
 } finally {
 setSimulating(false);
 }
 };

 const syncConnection = async (connection: Connection) => {
 setBusy(connection.id);
 setError(null);
 setStatus(null);
 try {
 const res = await fetchWithAuth(
        `${API_BASE}/advertising/connections/${connection.id}/sync`,
 { method: "POST" },
 );
 const payload = await res.json();
 if (!res.ok) throw new Error(payload.detail || "Provider sync failed.");
 setStatus(
        `Synced ${payload.created + payload.updated} campaign(s) from ${connection.provider}.`,
 );
 await load();
 } catch (err) {
 setError(err instanceof Error ? err.message : "Provider sync failed.");
 await load();
 } finally {
 setBusy(null);
 }
 };

 const syncLeads = async (connection: Connection) => {
 setBusy(`${connection.id}:leads`);
 setError(null);
 setStatus(null);
 try {
 const res = await fetchWithAuth(
        `${API_BASE}/advertising/connections/${connection.id}/sync-leads`,
 { method: "POST" },
 );
 const payload = await res.json();
 if (!res.ok) throw new Error(payload.detail || "Lead form sync failed.");
 setStatus(
        `LinkedIn lead sync: ${payload.accepted} new, ${payload.duplicates} duplicate, ${payload.rejected} rejected.`,
 );
 await load();
 } catch (err) {
 setError(err instanceof Error ? err.message : "Lead form sync failed.");
 } finally {
 setBusy(null);
 }
 };

 const disconnect = async (connection: Connection) => {
 setBusy(connection.id);
 setError(null);
 try {
 const res = await fetchWithAuth(
        `${API_BASE}/advertising/connections/${connection.id}`,
 { method: "DELETE" },
 );
 const payload = await res.json();
 if (!res.ok) throw new Error(payload.detail || "Could not disconnect the account.");
 setStatus("Credentials removed. Provider records are kept for reporting.");
 await load();
 } catch (err) {
 setError(err instanceof Error ? err.message : "Could not disconnect the account.");
 } finally {
 setBusy(null);
 }
 };

 const createForm = async (event: React.FormEvent) => {
 event.preventDefault();
 setBusy("form");
 setError(null);
 setStatus(null);
 try {
 const res = await fetchWithAuth(`${API_BASE}/advertising/forms`, {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({
 name: formDraft.name.trim(),
 slug: formDraft.slug.trim(),
 provider: formDraft.provider,
 provider_form_id: formDraft.provider === "website" ? null : formDraft.provider_form_id.trim() || null,
 consent_text: formDraft.provider === "website" ? formDraft.consent_text.trim() || null : null,
 }),
 });
 const payload = await res.json();
 if (!res.ok) throw new Error(payload.detail || "Could not create the form.");
 setStatus(payload.provider === "website"
   ? `Form "${payload.name}" is ready. Open its embed snippet to add it to your website.`
   : `Form "${payload.name}" was linked.`);
 setFormDraft(EMPTY_FORM_DRAFT);
 await load();
 } catch (err) {
 setError(err instanceof Error ? err.message : "Could not create the form.");
 } finally {
 setBusy(null);
 }
 };

 const showEmbed = async (form: CaptureForm) => {
 setBusy(form.id);
 setError(null);
 try {
 const res = await fetchWithAuth(`${API_BASE}/advertising/forms/${form.id}/embed`);
 const payload = await res.json();
 if (!res.ok) throw new Error(payload.detail || "Could not build the embed snippet.");
 setSnippet(payload.snippet);
 } catch (err) {
 setError(err instanceof Error ? err.message : "Could not build the embed snippet.");
 } finally {
 setBusy(null);
 }
 };

 const copySnippet = async () => {
 if (!snippet) return;
 try {
 await navigator.clipboard.writeText(snippet);
 setStatus("Embed snippet copied to the clipboard.");
 } catch {
 setError("Clipboard access was blocked. Select the snippet text and copy it manually.");
 }
 };

 const totals = report?.totals;

 return (
    <div style={{ maxWidth: 1240, margin: "0 auto", padding: "32px 24px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 16, marginBottom: 24 }}>
        <div>
          <h1 style={{ fontSize: 26, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 8px 0" }}>
 Advertising &amp; lead capture
          </h1>
          <p style={subtle}>
 Connect paid channels, capture every lead into the CRM, and see which campaigns produce
 qualified pipeline and won revenue for {organization?.name || "this organization"}.
          </p>
        </div>
        <button
 type="button"
 onClick={() => setShowAiModal(true)}
 disabled={!canManage}
 style={{
 padding: "10px 18px",
 background: canManage ? "linear-gradient(135deg, #f59e0b 0%, #ea580c 100%)" : "#e2e8f0",
 color: canManage ? "#ffffff" : "#64748b",
 border: "none",
 borderRadius: 8,
 fontSize: 13,
 fontWeight: 700,
 cursor: canManage ? "pointer" : "default",
 display: "inline-flex",
 alignItems: "center",
 gap: 8,
 boxShadow: canManage ? "0 4px 12px rgba(245, 158, 11, 0.35)" : "none",
 }}
 >
          <span><UiIcon name="spark" size={16} /></span>
          <span>Draft ads &amp; a lead form</span>
        </button>
      </div>

 {/* AI Ad Strategy Card */}
 {aiAdStrategy && (
        <div style={{ background: "linear-gradient(135deg, var(--ip-warning-soft) 0%, var(--ip-warning-soft) 100%)", border: "1px solid var(--ip-warning-soft)", borderRadius: 14, padding: "20px 24px", marginBottom: 20 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ fontSize: 18 }}><UiIcon name="target" size={16} /></span>
              <h3 style={{ margin: 0, fontSize: 16, fontWeight: 800, color: "var(--ip-warning)" }}>
 AI Ad Campaign Strategy: {aiAdStrategy.campaign_name}
              </h3>
            </div>
            <button
 onClick={() => setAiAdStrategy(null)}
 style={{ background: "none", border: "none", fontSize: 14, color: "#b45309", cursor: "pointer", fontWeight: 700 }}
 >
 ✕ Dismiss
            </button>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 14 }}>
            <div style={{ background: "var(--ip-surface)", padding: 14, borderRadius: 10, border: "1px solid #fef08a" }}>
              <strong style={{ fontSize: 12.5, color: "#b45309", display: "block", marginBottom: 6 }}>
 Google Search ad headlines
              </strong>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12, color: "var(--ip-ink)", lineHeight: 1.6 }}>
 {aiAdStrategy.google_ads?.headlines?.map((h: string, idx: number) => (
                  <li key={idx}>{h}</li>
 ))}
              </ul>
              <div style={{ marginTop: 8, fontSize: 11.5, color: "var(--ip-muted)" }}>
                <strong>Description:</strong> {aiAdStrategy.google_ads?.descriptions?.[0]}
              </div>
            </div>

            <div style={{ background: "var(--ip-surface)", padding: 14, borderRadius: 10, border: "1px solid #fef08a" }}>
              <strong style={{ fontSize: 12.5, color: "#b45309", display: "block", marginBottom: 6 }}>
 Meta Sponsored Feed Copy:
              </strong>
              <p style={{ margin: 0, fontSize: 12, color: "var(--ip-ink)", fontStyle: "italic", lineHeight: 1.5 }}>
                "{aiAdStrategy.meta_ads?.primary_texts?.[0]}"
              </p>
              <div style={{ marginTop: 8, fontSize: 11.5, color: "var(--ip-muted)" }}>
                <strong>Headline:</strong> {aiAdStrategy.meta_ads?.headline} | <strong>CTA:</strong> {aiAdStrategy.meta_ads?.call_to_action}
              </div>
            </div>
          </div>
          {aiAdStrategy.lead_form && <a href="#lead-forms" className="text-link" style={{ marginTop: 12 }}>Review the lead form <UiIcon name="arrow" size={16} /></a>}
        </div>
 )}

 {error && (
        <div role="alert" style={{ background: "var(--ip-error-soft)", color: "var(--ip-error)", border: "1px solid var(--ip-error-soft)", padding: "12px 16px", borderRadius: 8, marginBottom: 16, fontSize: 14 }}>
 {error}
        </div>
 )}
 {status && (
        <div role="status" style={{ background: "var(--ip-success-soft)", color: "var(--ip-success)", border: "1px solid var(--ip-success-soft)", padding: "12px 16px", borderRadius: 8, marginBottom: 16, fontSize: 14 }}>
 ✓ {status}
        </div>
 )}

      <section style={{ ...panel, background: "linear-gradient(135deg, var(--ip-surface) 0%, var(--ip-surface-2) 100%)" }} aria-label="Advertising revenue funnel">
        <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 14 }}>
          <div>
            <h2 style={{ margin: "0 0 6px", fontSize: 21 }}>Advertising revenue funnel</h2>
            <p style={subtle}>{report?.cohort?.start || report?.cohort?.end ? `${report.cohort.start || "Earliest record"} to ${report.cohort.end || "Latest record"}` : "All recorded activity"}</p>
          </div>
          <form onSubmit={event => { event.preventDefault(); setDateRange(dateDraft); }} style={{ display: "flex", alignItems: "end", flexWrap: "wrap", gap: 8 }}>
            <label>From<input type="date" max={dateDraft.end || undefined} value={dateDraft.start} onChange={e => setDateDraft({ ...dateDraft, start: e.target.value })} /></label>
            <label>Through<input type="date" min={dateDraft.start || undefined} value={dateDraft.end} onChange={e => setDateDraft({ ...dateDraft, end: e.target.value })} /></label>
            <button type="submit">Apply dates</button>
            {(dateRange.start || dateRange.end) && <button type="button" className="secondary" onClick={() => {
              const allTime = { start: "", end: "" };
              setDateDraft(allTime);
              setDateRange(allTime);
            }}>All time</button>}
          </form>
        </div>
        {totals && (
          <dl style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(145px, 1fr))", gap: 10 }}>
            {[
              ["Ad impressions", totals.impressions], ["Ad clicks", totals.clicks],
              ["Captured CRM leads", totals.crm_leads], ["Qualified leads", totals.qualified_leads],
              ["Opportunities", totals.opportunities], ["Won customers", totals.won_customers],
            ].map(([label, value]) => (
              <div key={label} style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 14 }}>
                <dt style={{ fontSize: 12, color: "var(--ip-muted)" }}>{label}</dt>
                <dd style={{ margin: "4px 0 0", fontSize: 24, color: "var(--ip-ink)", fontWeight: 700 }}>{Number(value || 0).toLocaleString()}</dd>
              </div>
            ))}
          </dl>
        )}
        {(report?.currencies || []).length > 0 && (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 255px), 1fr))", gap: 12 }}>
            {report?.currencies.map(currency => (
              <div key={currency.currency} style={{ padding: 14, border: "1px solid var(--ip-line)", background: "var(--ip-surface)", borderRadius: 12 }}>
                <h3 style={{ marginTop: 0, fontSize: 15 }}>{currency.currency} performance</h3>
                <dl style={{ display: "grid", gridTemplateColumns: "1fr auto", gap: 7, fontSize: 13 }}>
                  {[
                    ["Ad spend", money(currency.spend_cents, currency.currency)],
                    ["Won deal value", money(currency.won_value_cents, currency.currency)],
                    ["Recorded paid invoices", money(currency.recorded_paid_value_cents, currency.currency)],
                    ["Paid invoice value / spend", currency.recorded_paid_roas == null ? "—" : `${currency.recorded_paid_roas}×`],
                    ["Click-through rate", currency.ctr_pct == null ? "—" : `${currency.ctr_pct}%`],
                    ["Cost per click", money(currency.cost_per_click_cents, currency.currency)],
                    ["Cost per thousand impressions", money(currency.cost_per_mille_cents, currency.currency)],
                    ["Cost per provider lead", money(currency.cost_per_lead_cents, currency.currency)],
                    ["Cost per won customer", money(currency.cost_per_won_customer_cents, currency.currency)],
                  ].map(([label, value]) => <React.Fragment key={label}><dt>{label}</dt><dd style={{ margin: 0, textAlign: "right", fontWeight: 650 }}>{value}</dd></React.Fragment>)}
                </dl>
              </div>
            ))}
          </div>
        )}
        {report?.caveat && <p style={{ ...subtle, marginBottom: 0 }}>{report.caveat}</p>}
      </section>

      <div style={panel}>
        <h2 style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 6px 0" }}>Connected accounts</h2>
        <p style={{ ...subtle, marginBottom: 14 }}>
 Read-only access. GTMProspecting never changes a budget, pauses a campaign or spends money.
        </p>
 {connections.length === 0 ? (
          <p style={subtle}>No ad accounts connected yet.</p>
 ) : (
          <div style={{ display: "grid", gap: 10 }}>
 {connections.map((connection) => (
              <div key={connection.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", border: "1px solid var(--ip-line)", borderRadius: 10, padding: "12px 14px" }}>
                <div>
                  <div style={{ fontSize: 14, fontWeight: 600, color: "var(--ip-ink)" }}>
 {connection.account_name || connection.external_account_id}{" "}
                    <span style={{ fontSize: 11, color: "var(--ip-muted)", textTransform: "uppercase" }}>{connection.provider}</span>
                  </div>
                  <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>
 {connection.status.replace("_", " ")} · last sync {when(connection.last_synced_at)}
 {connection.last_error ? ` · ${connection.last_error}` : ""}
                  </div>
                </div>
 {canManage && (
                  <div style={{ display: "flex", gap: 8 }}>
                    <button
 type="button"
 onClick={() => syncConnection(connection)}
 disabled={busy === connection.id || !connection.has_credentials}
 style={{ padding: "8px 14px", borderRadius: 8, border: "none", background: connection.has_credentials ? "#4f46e5" : "#e2e8f0", color: connection.has_credentials ? "#fff" : "#64748b", fontSize: 13, fontWeight: 600, cursor: connection.has_credentials ? "pointer" : "default" }}
 >
 {busy === connection.id ? "Working…" : "Sync now"}
                    </button>
 {connection.provider === "linkedin" && (
                    <button
 type="button"
 onClick={() => syncLeads(connection)}
 disabled={busy === `${connection.id}:leads` || !connection.has_credentials}
 style={{ padding: "8px 14px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", background: "var(--ip-surface)", color: "var(--ip-ink)", fontSize: 13, fontWeight: 600, cursor: connection.has_credentials ? "pointer" : "default" }}
 >
 {busy === `${connection.id}:leads` ? "Syncing…" : "Sync leads"}
                    </button>
 )}
                    <button
 type="button"
 onClick={() => disconnect(connection)}
 disabled={busy === connection.id}
 style={{ padding: "8px 14px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", background: "var(--ip-surface)", color: "var(--ip-ink)", fontSize: 13, cursor: "pointer" }}
 >
 Disconnect
                    </button>
                  </div>
 )}
              </div>
 ))}
          </div>
 )}

 {canManage && (
          <form onSubmit={saveConnection} style={{ marginTop: 16, display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12 }}>
            <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
 Provider
              <select
 value={connect.provider}
 onChange={(event) => setConnect({ ...connect, provider: event.target.value })}
 style={input}
 >
 {providers.map((provider) => (
                  <option key={provider.provider} value={provider.provider}>
 {provider.name}
                  </option>
 ))}
              </select>
            </label>
            <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
 Account id
              <input
 required
 value={connect.external_account_id}
 onChange={(event) => setConnect({ ...connect, external_account_id: event.target.value })}
 placeholder={connect.provider === "meta" ? "act_1234567890" : connect.provider === "linkedin" ? "123456789" : "123-456-7890"}
 style={input}
              />
            </label>
            <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
 Account label
              <input
 value={connect.account_name}
 onChange={(event) => setConnect({ ...connect, account_name: event.target.value })}
 placeholder="India performance"
 style={input}
              />
            </label>
            <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
 Access token
              <input
 type="password"
 value={connect.access_token}
 onChange={(event) => setConnect({ ...connect, access_token: event.target.value })}
 placeholder="Stored encrypted"
 style={input}
              />
            </label>
 {connect.provider === "google" && (
              <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
 MCC / Manager ID (Optional)
                <input
 value={connect.login_customer_id}
 onChange={(event) => setConnect({ ...connect, login_customer_id: event.target.value })}
 placeholder="e.g. 555-123-4567"
 style={input}
                />
              </label>
 )}
            <div style={{ display: "flex", alignItems: "flex-end" }}>
              <button
 type="submit"
 disabled={busy === "connect"}
 style={{ padding: "9px 16px", borderRadius: 8, border: "none", background: "var(--ip-primary)", color: "var(--ip-on-primary)", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
 >
 Save account
              </button>
            </div>
          </form>
 )}

 {providers.length > 0 && (
          <div style={{ marginTop: 14, display: "grid", gap: 6 }}>
 {providers.map((provider) => (
              <div key={provider.provider} style={{ fontSize: 12, color: provider.app_configured ? "var(--ip-success)" : "var(--ip-warning)" }}>
 {provider.name}: {provider.app_configured ? "app credentials configured" : "app credentials not configured"} —{" "}
 {provider.requires.join("; ")}
              </div>
 ))}
          </div>
 )}
      </div>

 {/* Webhook Ingestion & Live Simulator Card */}
      <div style={panel}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 12, marginBottom: 12 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ fontSize: 18 }}><UiIcon name="bolt" size={16} /></span>
              <h2 style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", margin: 0 }}>
 Live Ad Webhook Ingestion &amp; Lead Form Simulator
              </h2>
              <span style={{ fontSize: 11, background: "var(--ip-success-soft)", color: "var(--ip-success)", fontWeight: 700, padding: "2px 8px", borderRadius: 12 }}>
 Active &amp; Multi-Tenant Ready
              </span>
            </div>
            <p style={{ ...subtle, marginTop: 4 }}>
 Zero-drop automated webhook endpoints for Google Ads Lead Form Extensions and Meta Lead Ads.
 Forms created in Ads Manager are automatically resolved and mapped to your organization.
            </p>
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <a
 href="/settings/integrations"
 style={{ padding: "6px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", background: "var(--ip-paper)", color: "var(--ip-ink)", fontSize: 12, textDecoration: "none", fontWeight: 600 }}
 >
 Configure tenant BYO keys <UiIcon name="arrowUpRight" size={12} />
            </a>
          </div>
        </div>

 {/* Webhook Endpoints Quick Reference */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 14, marginBottom: 20 }}>
          <div style={{ border: "1px solid var(--ip-line)", borderRadius: 10, padding: "14px 16px", background: "var(--ip-paper)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
              <div style={{ fontSize: 13, fontWeight: 700, color: "var(--ip-ink)" }}>Google Ads Lead Extension</div>
              <span style={{ fontSize: 11, background: "#e0f2fe", color: "#0369a1", fontWeight: 600, padding: "2px 6px", borderRadius: 4 }}>POST / JSON</span>
            </div>
            <div style={{ fontSize: 11, color: "var(--ip-muted)", marginBottom: 6 }}>
 Paste into Google Ads Lead Form webhook configuration:
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, background: "var(--ip-surface)", border: "1px solid var(--ip-line-strong)", borderRadius: 6, padding: "6px 10px", fontFamily: "monospace", fontSize: 12, color: "var(--ip-ink)", overflowX: "auto" }}>
              <span>{origin}/api/public/webhooks/google</span>
            </div>
            <div style={{ fontSize: 11, color: "var(--ip-muted)", marginTop: 6 }}>
 • Authenticated with shared Google Lead Form Key.<br/>
 • Auto-parses B2B questions (WORK_EMAIL, WORK_PHONE, COMPANY_NAME, CITY).
            </div>
          </div>

          <div style={{ border: "1px solid var(--ip-line)", borderRadius: 10, padding: "14px 16px", background: "var(--ip-paper)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
              <div style={{ fontSize: 13, fontWeight: 700, color: "var(--ip-ink)" }}>Meta Lead Ads (Facebook &amp; Instagram)</div>
              <span style={{ fontSize: 11, background: "#f3e8ff", color: "#7e22ce", fontWeight: 600, padding: "2px 6px", borderRadius: 4 }}>GET/POST Webhook</span>
            </div>
            <div style={{ fontSize: 11, color: "var(--ip-muted)", marginBottom: 6 }}>
 Subscribe page to <code>leadgen</code> in Meta App Webhooks:
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, background: "var(--ip-surface)", border: "1px solid var(--ip-line-strong)", borderRadius: 6, padding: "6px 10px", fontFamily: "monospace", fontSize: 12, color: "var(--ip-ink)", overflowX: "auto" }}>
              <span>{origin}/api/public/webhooks/meta</span>
            </div>
            <div style={{ fontSize: 11, color: "var(--ip-muted)", marginTop: 6 }}>
 • Verified with HMAC SHA-256 using tenant Meta App Secret.<br/>
 • Automatic form discovery &amp; CRM lead creation.
            </div>
          </div>
        </div>

 {providers.some(provider => provider.simulation_enabled) && canManage && (
        <div style={{ border: "1px dashed #94a3b8", borderRadius: 10, padding: "16px 18px", background: "var(--ip-surface)" }}>
          <div style={{ fontSize: 13, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>
 Sample lead capture
          </div>
          <p style={{ fontSize: 12, color: "var(--ip-muted)", marginBottom: 12 }}>
 Create a sample lead in this development workspace to check capture and routing.
          </p>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 10, marginBottom: 12 }}>
            <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
 Ad Provider
              <select
 value={simProvider}
 onChange={(e) => setSimProvider(e.target.value as "google" | "meta")}
 style={input}
 >
                <option value="google">Google Ads (Search/YouTube Extension)</option>
                <option value="meta">Meta Ads (FB/IG Lead Ads)</option>
              </select>
            </label>
            <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
 Prospect Name
              <input
 value={simLead.lead_name}
 onChange={(e) => setSimLead({ ...simLead, lead_name: e.target.value })}
 style={input}
              />
            </label>
            <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
 Work Email
              <input
 value={simLead.lead_email}
 onChange={(e) => setSimLead({ ...simLead, lead_email: e.target.value })}
 style={input}
              />
            </label>
            <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
 Work Phone
              <input
 value={simLead.lead_phone}
 onChange={(e) => setSimLead({ ...simLead, lead_phone: e.target.value })}
 style={input}
              />
            </label>
            <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
 Company Name
              <input
 value={simLead.company_name}
 onChange={(e) => setSimLead({ ...simLead, company_name: e.target.value })}
 style={input}
              />
            </label>
            <div style={{ display: "flex", alignItems: "flex-end" }}>
              <button
 type="button"
 onClick={runSimulator}
 disabled={simulating}
 style={{
 width: "100%",
 padding: "9px 16px",
 borderRadius: 8,
 border: "none",
 background: "#0284c7",
 color: "#fff",
 fontSize: 13,
 fontWeight: 600,
 cursor: simulating ? "not-allowed" : "pointer",
 }}
 >
 {simulating ? "Simulating Callback…" : `Simulate ${simProvider === "google" ? "Google" : "Meta"} Lead`}
              </button>
            </div>
          </div>

 {simResult && (
            <div style={{ background: "var(--ip-success-soft)", border: "1px solid var(--ip-success-soft)", borderRadius: 8, padding: "12px 14px", marginTop: 10 }}>
              <div style={{ fontSize: 13, fontWeight: 700, color: "var(--ip-success)" }}>
 ✓ {simResult.message}
              </div>
              <div style={{ fontSize: 12, color: "var(--ip-success)", marginTop: 4 }}>
 Lead ID: <code style={{ fontWeight: 600 }}>{simResult.lead_id}</code> | Form: {simResult.form_name || "Auto-Created"}
 {" · "}
                <a href={`/leads/${simResult.lead_id}`} style={{ color: "#0369a1", textDecoration: "underline", fontWeight: 600 }}>
 Open lead in CRM <UiIcon name="arrowUpRight" size={12} />
                </a>
              </div>
            </div>
 )}
        </div>
 )}
      </div>

      <div style={panel}>
        <h2 style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 6px 0" }}>Campaign performance</h2>
        <p style={{ ...subtle, marginBottom: 12 }}>{report?.caveat || "Attribution is shown once data is synced."}</p>
 {!report || report.campaigns.length === 0 ? (
          <p style={subtle}>{loading ? "Loading campaigns…" : "No campaign data yet. Sync a connected account."}</p>
 ) : (
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr>
                  <th style={th}>Campaign</th>
                  <th style={th}>Spend</th>
                  <th style={th}>Leads</th>
                  <th style={th}>CRM leads</th>
                  <th style={th}>Qualified</th>
                  <th style={th}>Opps</th>
                  <th style={th}>Won deal value</th>
                  <th style={th}>Recorded paid invoices</th>
                  <th style={th}>CPL</th>
                  <th style={th}>Cost / qualified</th>
                </tr>
              </thead>
              <tbody>
 {report.campaigns.map((campaign) => (
                  <tr key={campaign.id}>
                    <td style={td}>
 {campaign.name}
                      <div style={{ fontSize: 11, color: "var(--ip-faint)" }}>
 {campaign.provider} · {campaign.external_id}
                      </div>
                    </td>
                    <td style={td}>{money(campaign.spend_cents, campaign.currency)}</td>
                    <td style={td}>{campaign.provider_leads}</td>
                    <td style={td}>{campaign.crm_leads}</td>
                    <td style={td}>{campaign.qualified_leads}</td>
                    <td style={td}>{campaign.opportunities}</td>
                    <td style={td}>{Object.entries(campaign.won_values_by_currency || {}).map(([code, value]) => money(value, code)).join(" · ") || "—"}</td>
                    <td style={td}>{Object.entries(campaign.paid_values_by_currency || {}).map(([code, value]) => money(value, code)).join(" · ") || "—"}</td>
                    <td style={td}>{money(campaign.cost_per_lead_cents, campaign.currency)}</td>
                    <td style={td}>{money(campaign.cost_per_qualified_lead_cents, campaign.currency)}</td>
                  </tr>
 ))}
              </tbody>
            </table>
          </div>
 )}
      </div>

      <div id="lead-forms" style={panel}>
        <h2 style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 6px 0" }}>Capture forms</h2>
        <p style={{ ...subtle, marginBottom: 12 }}>
 Website forms post straight into the CRM with UTM, campaign and landing-page attribution.
        </p>
 {forms.length === 0 ? (
          <p style={subtle}>No forms yet.</p>
 ) : (
          <div style={{ display: "grid", gap: 10, marginBottom: 14 }}>
 {forms.map((form) => (
              <div key={form.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", border: "1px solid var(--ip-line)", borderRadius: 10, padding: "12px 14px" }}>
                <div>
                  <div style={{ fontSize: 14, fontWeight: 600, color: "var(--ip-ink)" }}>{form.name}</div>
                  <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>
 {form.provider} · /{form.slug} · {form.submission_count} submission(s)
 {form.provider_form_id ? ` · form ${form.provider_form_id}` : ""}
                  </div>
                </div>
                {form.provider === "website" && <button
 type="button"
 onClick={() => showEmbed(form)}
 disabled={busy === form.id}
 style={{ padding: "8px 14px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", background: "var(--ip-surface)", color: "var(--ip-ink)", fontSize: 13, cursor: "pointer" }}
 >
 Embed snippet
                </button>}
              </div>
 ))}
          </div>
 )}

 {snippet && (
          <div style={{ marginBottom: 14 }}>
            <textarea
 readOnly
 value={snippet}
 rows={6}
 style={{ ...input, fontFamily: "monospace", fontSize: 11 }}
            />
            <button
 type="button"
 onClick={copySnippet}
 style={{ marginTop: 8, padding: "8px 14px", borderRadius: 8, border: "none", background: "#0f172a", color: "#fff", fontSize: 13, cursor: "pointer" }}
 >
 Copy snippet
            </button>
          </div>
 )}

 {canManage && (
          <form onSubmit={createForm} style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: 12 }}>
            <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
 Form name
              <input
 required
 value={formDraft.name}
 onChange={(event) => setFormDraft({ ...formDraft, name: event.target.value })}
 placeholder="Website demo request"
 style={input}
              />
            </label>
            <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
 Slug
              <input
 required
 minLength={2}
 maxLength={120}
 pattern={"[a-z0-9][a-z0-9\\-]*"}
 value={formDraft.slug}
 onChange={(event) => setFormDraft({ ...formDraft, slug: event.target.value })}
 placeholder="demo-request"
 style={input}
              />
            </label>
            <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
 Source
              <select
 value={formDraft.provider}
 onChange={(event) => setFormDraft({ ...formDraft, provider: event.target.value })}
 style={input}
 >
                <option value="website">Website</option>
                <option value="meta">Meta lead form</option>
                <option value="google">Google lead form</option>
                <option value="linkedin">LinkedIn lead form</option>
              </select>
            </label>
            {formDraft.provider === "website" ? (
              <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
                Consent message
                <textarea
                  value={formDraft.consent_text}
                  maxLength={1000}
                  onChange={(event) => setFormDraft({ ...formDraft, consent_text: event.target.value })}
                  placeholder="I agree to be contacted about this enquiry."
                  style={input}
                />
              </label>
            ) : (
              <label style={{ fontSize: 12, color: "var(--ip-muted)", display: "grid", gap: 4 }}>
                Provider form ID
                <input
                  required
                  maxLength={120}
                  value={formDraft.provider_form_id}
                  onChange={(event) => setFormDraft({ ...formDraft, provider_form_id: event.target.value })}
                  style={input}
                />
              </label>
            )}
            <div style={{ display: "flex", alignItems: "flex-end" }}>
              <button
 type="submit"
 disabled={busy === "form" || !formDraft.name.trim() || (formDraft.provider !== "website" && !formDraft.provider_form_id.trim())}
 style={{ padding: "9px 16px", borderRadius: 8, border: "none", background: "var(--ip-primary)", color: "var(--ip-on-primary)", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
 >
 Create form
              </button>
            </div>
          </form>
 )}
      </div>

 {/* AI Ad Campaign & Lead Form Co-Builder Modal */}
      <AICoBuilderModal
 isOpen={showAiModal}
 onClose={() => setShowAiModal(false)}
 targetType="ad_campaign"
 initialPrompt="Multi-Channel Google Search & Meta Lead Ads for B2B Logistics and Commercial Fleets"
 industryDefault="Automotive & Fleet Logistics"
 onApply={handleApplyAiAdCampaign}
      />
    </div>
 );
}
