"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import DirectOutreachPanel from "../../../components/direct-outreach-panel";
import IntelligenceWorkspace from "../../../components/intelligence-workspace";
import UnifiedMeetingsView from "../../../components/unified-meetings-view";
import EmailComposerModal from "../../../components/email-composer-modal";
import UiIcon from "../../../components/ui-icon";
import { fetchOpportunities, type OpportunitySignalItem } from "../../../lib/market-intelligence";
import { getApiBase } from "../../../lib/api-config";
import { useAuth } from "../../../lib/auth-context";

const API = getApiBase();
type Contact = {
 id: string; name: string | null; title: string | null; email: string | null;
 source: string; verification_status: string; is_key_decision_maker: boolean;
};
type Email = {
 id: string; campaign_name: string | null; recipient: string; step_number: number;
 subject: string; body: string; status: string; due_at: string | null; sent_at: string | null;
 attachments?: { id: string; filename: string; size_bytes: number }[];
 events: { type: string; occurred_at: string; detail: string | null }[];
};
type Reply = {
 id: string; recipient: string | null; subject: string | null; body: string;
 classification: string | null; received_at: string;
};
type Activity = { type: string; occurred_at: string; summary: string; details: Record<string, unknown> };
type Profile = {
 lead: {
 id: string; company_name: string; domain: string | null; industry: string | null;
 location: string | null; designation: string | null; revenue: string | null;
 email: string | null; phone: string | null; remarks: string | null;
 key_person_info: string | null; extra: Record<string, string>;
 };
 overview: { contact_count: number; email_count: number; reply_count: number; meeting_count: number; lifecycle_stage: string | null; owner: string | null };
 contacts: Contact[];
 email_history: Email[];
 replies: Reply[];
 meetings: { implemented: boolean; items: unknown[] };
 company_research: { implemented: boolean; items: unknown[] };
 commercial_lifecycle: { implemented: boolean; items: unknown[] };
 timeline: Activity[];
 timeline_limit: number;
 market_suggestions?: { product_id: string; product_slug: string; product_name: string; why_relevant: string;
 buyer_roles: string[]; evidence: { url: string; title: string; quote: string }[] }[];
};

async function loadProfile(leadId: string): Promise<Profile> {
 const response = await fetch(`${API}/leads/${encodeURIComponent(leadId)}/profile?limit=200`, { cache: "no-store" });
 if (!response.ok) {
 const body = await response.json().catch(() => null);
 throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${response.status}).`);
 }
 return response.json() as Promise<Profile>;
}

function date(value: string | null) {
 return value ? new Date(value).toLocaleString() : "—";
}

export default function LeadProfilePage() {
 const params = useParams<{ id: string }>();
 const { fetchWithAuth } = useAuth();
 const [profile, setProfile] = useState<Profile | null>(null);
 const [error, setError] = useState("");
 const [contactName, setContactName] = useState("");
 const [contactTitle, setContactTitle] = useState("");
 const [contactEmail, setContactEmail] = useState("");
 const [contactError, setContactError] = useState("");
 const [savingContact, setSavingContact] = useState(false);
 const [domainInput, setDomainInput] = useState("");
 const [savingDomain, setSavingDomain] = useState(false);
 const [domainNotice, setDomainNotice] = useState("");
 const [marketSignals, setMarketSignals] = useState<OpportunitySignalItem[]>([]);
 const [composerOpen, setComposerOpen] = useState(false);
 const [comm360, setComm360] = useState<any>(null);
 const [ocrDocs, setOcrDocs] = useState<any[]>([]);
 const [ocrScanning, setOcrScanning] = useState(false);
 const [ocrResult, setOcrResult] = useState<any>(null);
 const [ocrError, setOcrError] = useState("");
 const [batchUploadCount, setBatchUploadCount] = useState<number | null>(null);
 const [docTypeToUpload, setDocTypeToUpload] = useState("invoice");
 const [financialSummary, setFinancialSummary] = useState<any>(null);
 const [resyncingFinancials, setResyncingFinancials] = useState(false);
 const [resyncNotice, setResyncNotice] = useState("");
 const [selectedDocModal, setSelectedDocModal] = useState<any>(null);
 const [reviewSaving, setReviewSaving] = useState(false);
 const [reviewError, setReviewError] = useState("");

 const approveDocument = async (event: React.FormEvent<HTMLFormElement>) => {
   event.preventDefault();
   if (!selectedDocModal || reviewSaving) return;
   const raw = new FormData(event.currentTarget);
   const values: Record<string, string | number | null> = {};
   for (const field of ["total_amount", "outstanding_amount", "tax_amount", "invoice_number", "gstin", "pan"]) {
     if (!raw.has(field)) continue;
     const value = String(raw.get(field)).trim();
     values[field] = field.endsWith("_amount") ? (value === "" ? null : Number(value)) : value;
   }
   setReviewSaving(true);
   setReviewError("");
   try {
     const response = await fetchWithAuth(`${API}/api/ocr/documents/${encodeURIComponent(selectedDocModal.id)}/approve-review`, {
       method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ extracted_data: values }),
     });
     if (!response.ok) {
       const result = await response.json().catch(() => ({}));
       setReviewError(typeof result.detail === "string" ? result.detail : "Could not approve this document.");
       return;
     }
     setSelectedDocModal(null);
     setOcrResult(null);
     setResyncNotice("Document reviewed and saved.");
     loadOcrDocs();
     loadFinancialSummary();
     reloadProfile();
   } catch {
     setReviewError("Could not approve this document.");
   } finally {
     setReviewSaving(false);
   }
 };


 const loadOcrDocs = () => {
 fetchWithAuth(`${API}/api/ocr/lead/${encodeURIComponent(params.id)}/documents`)
 .then((res) => (res.ok ? res.json() : []))
 .then((data) => setOcrDocs(data || []))
 .catch(() => {});
 };

 const loadFinancialSummary = () => {
 fetchWithAuth(`${API}/api/ocr/lead/${encodeURIComponent(params.id)}/financial-summary`)
 .then((res) => (res.ok ? res.json() : null))
 .then((data) => {
 if (data) setFinancialSummary(data);
 })
 .catch(() => {});
 };

 const handleBatchOcrUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
 const files = e.target.files;
 if (!files || files.length === 0) return;
 setOcrScanning(true);
 setOcrError("");
 setOcrResult(null);
 setBatchUploadCount(files.length);

 const formData = new FormData();
 formData.append("lead_id", params.id);
 formData.append("document_type", docTypeToUpload);
 for (let i = 0; i < files.length; i++) {
 formData.append("files", files[i]);
 }

 try {
 const res = await fetchWithAuth(`${API}/api/ocr/scan-batch`, {
 method: "POST",
 body: formData,
 });
 if (res.ok) {
 const data = await res.json();
 setOcrResult(data);
 loadOcrDocs();
 loadFinancialSummary();
 reloadProfile();
 } else {
 const err = await res.json().catch(() => ({}));
 setOcrError(err.detail || "Failed to scan documents.");
 }
 } catch (err: any) {
 setOcrError(err.message || "Failed to scan documents.");
 } finally {
 setOcrScanning(false);
 setBatchUploadCount(null);
 e.target.value = "";
 }
 };

 const handleResyncFinancials = async () => {
 setResyncingFinancials(true);
 setResyncNotice("");
 try {
 const res = await fetchWithAuth(`${API}/api/ocr/lead/${encodeURIComponent(params.id)}/resync`, {
 method: "POST",
 });
 if (res.ok) {
 const data = await res.json();
 setResyncNotice("Reviewed invoice totals refreshed.");
 loadFinancialSummary();
 loadOcrDocs();
 reloadProfile();
 setTimeout(() => setResyncNotice(""), 4000);
 } else {
 const err = await res.json().catch(() => ({}));
 alert(err.detail || "Resync failed.");
 }
 } catch (err: any) {
 alert(err.message || "Resync failed.");
 } finally {
 setResyncingFinancials(false);
 }
 };

 const reloadProfile = () => {
 loadProfile(params.id).then(setProfile).catch(() => {});
 loadOcrDocs();
 loadFinancialSummary();
 fetch(`${API}/customers/${encodeURIComponent(params.id)}/commercial-360`)
 .then(res => res.ok ? res.json() : null)
 .then(data => { if (data) setComm360(data); })
 .catch(() => {});
 };

 useEffect(() => {
 if (!params.id) return;
 fetchOpportunities("all", "all", "all", undefined, params.id)
 .then((res) => {
 if (res.length > 0) {
 setMarketSignals(res);
 } else if (profile?.lead?.company_name) {
 fetchOpportunities("all", "all", "all", profile.lead.company_name)
 .then(setMarketSignals)
 .catch(() => {});
 }
 })
 .catch(() => {});
 }, [params.id, profile?.lead?.company_name]);

 useEffect(() => {
 let mounted = true;
 loadProfile(params.id)
 .then(p => {
 if (mounted) {
 setProfile(p);
 if (p?.lead?.domain) setDomainInput(p.lead.domain);
 }
 })
 .catch(reason => {
 if (mounted) setError(reason instanceof Error ? reason.message : "Could not load lead profile.");
 });


 fetch(`${API}/customers/${encodeURIComponent(params.id)}/commercial-360`)
 .then(res => res.ok ? res.json() : null)
 .then(data => { if (mounted && data) setComm360(data); })
 .catch(() => {});
 loadOcrDocs();
 loadFinancialSummary();
 const interval = setInterval(() => {
 loadProfile(params.id).then(p => {
 if (mounted) {
 setProfile(p);
 if (!domainInput && p?.lead?.domain) setDomainInput(p.lead.domain);
 }
 }).catch(() => {});
 }, 5000);
 return () => {
 mounted = false;
 clearInterval(interval);
 };
 }, [params.id]);

 const handleSaveDomain = async () => {
 if (!domainInput.trim()) return;
 setSavingDomain(true);
 setDomainNotice("");
 try {
 const res = await fetch(`${API}/leads/${encodeURIComponent(params.id)}/domain`, {
 method: "PUT",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({ domain: domainInput.trim() }),
 });
 if (!res.ok) {
 const err = await res.json().catch(() => null);
 throw new Error(err?.detail || "Could not save domain.");
 }
 setDomainNotice("Domain saved successfully!");
 reloadProfile();
 } catch (e) {
 alert(e instanceof Error ? e.message : "Failed to save domain.");
 } finally {
 setSavingDomain(false);
 }
 };

 if (error) return <main><div role="alert" className="alert">{error}</div><a href="/">← Lead workspace</a></main>;
 if (!profile) return <main><p>Loading company profile…</p></main>;
 const { lead, overview } = profile;
 return <main className="relationship-workspace">
    <header className="relationship-heading"><div><p className="eyebrow">Lead 360</p><h1>{lead.company_name}</h1>
      <p>{lead.domain || "Domain not confirmed"} </p></div>
      <a href="/dashboard#companies">← Lead workspace</a></header>
    <nav className="record-section-nav" aria-label="Lead profile sections">
 {[["overview", "Overview"], ["research", "Intelligence"], ["signals", "Market Signals"], ["ocr", "Document OCR & Invoices"], ["contacts", "Contacts & Direct Outreach"],
 ["emails", "Email history"], ["meetings", "Meetings"], ["commercial", "Commercial"], ["timeline", "Timeline"]].map(([section, title]) =>
        <a key={section} href={`#${section}`}>{title}</a>)}
    </nav>
    <div className="actions relationship-actions">
      <button
 type="button"
 className="button-link"
 style={{
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 cursor: "pointer",
 fontWeight: "600",
 }}
 onClick={() => setComposerOpen(true)}
 >
        <UiIcon name="mail" size={16} /> Send Direct Email (Gmail / Outlook)
      </button>
      <Link
 href={`/telephony?lead=${encodeURIComponent(lead.id)}&tab=sarvam_agent`}
 className="button-link"
 style={{
 background: "var(--ip-surface)",
 borderColor: "var(--ip-line-strong)",
 color: "var(--ip-primary)",

 cursor: "pointer",
 fontWeight: "600",
 textDecoration: "none",
 display: "inline-flex",
 alignItems: "center",
 gap: 6,

 }}
 title="Launch Autonomous Indic Voice Agent calibrated with this Lead's profile"
 >
        <UiIcon name="spark" size={16} /> Launch Sarvam Voice Agent
      </Link>
      <Link
 href={`/telephony?lead=${encodeURIComponent(lead.id)}&phone=${encodeURIComponent(lead.phone || "")}`}
 className="button-link"
 style={{
 background: "var(--ip-surface)",
 color: "var(--ip-primary)",
 borderColor: "var(--ip-line-strong)",
 cursor: "pointer",
 fontWeight: "600",
 textDecoration: "none",
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 }}
 >
        <UiIcon name="bolt" size={16} /> Voice &amp; WebCall Studio
      </Link>
      <a className="button-link secondary" href="#research"><UiIcon name="spark" size={16} /> Research company</a>
      <a className="button-link secondary" href="#contacts"><UiIcon name="mail" size={16} /> Sequence templates</a>
      <a className="button-link secondary" href={`/dashboard?lead=${encodeURIComponent(lead.id)}#companies`}><UiIcon name="search" size={16} /> Find people with Apollo</a>
      <button
 type="button"
 className="button-link secondary"
 onClick={async () => {
 try {
 const res = await fetch(`${API}/zoho/sync/leads/${encodeURIComponent(lead.id)}`, { method: "POST" });
 const data = await res.json();
 if (res.ok) alert(`Synced to Zoho CRM! Account ID: ${data.zoho_account_id || "Updated"}`);
 else alert(data?.detail || "Sync to Zoho failed (check if Zoho CRM is connected).");
 } catch {
 alert("Error communicating with Zoho CRM sync endpoint.");
 }
 }}
 title="Sync this company & its contacts to Zoho CRM"
 >
        <UiIcon name="link" size={16} /> Sync to Zoho CRM
      </button>
      <a className="text-link" href="/settings/email-accounts">Email Accounts <UiIcon name="arrow" size={15} /></a>
      <a className="text-link" href="/zoho">Zoho CRM Settings <UiIcon name="arrow" size={15} /></a>
      <a className="text-link" href="/followups">Mailbox &amp; tracking <UiIcon name="arrow" size={15} /></a>
    </div>

 {/* Direct Email Composer Modal */}
    <EmailComposerModal
 isOpen={composerOpen}
 onClose={() => setComposerOpen(false)}
 onSent={() => reloadProfile()}
 leadId={lead.id}
 defaultRecipient={lead.email || profile.contacts[0]?.email || ""}
 defaultSubject={`Exploring Solutions for ${lead.company_name}`}
    />
    {profile.market_suggestions?.length ? (
      <section className="detail" aria-label="Product market suggestions">
        <h2>Product market suggestions</h2>
        {profile.market_suggestions.map(item => (
          <article key={item.product_id}>
            <h3><Link href={`/products/${encodeURIComponent(item.product_slug)}/research`}>{item.product_name}</Link></h3>
            <p>{item.why_relevant}</p>
            <p><strong>Suggested buyer roles</strong> {item.buyer_roles.join(", ")}</p>
            {item.evidence.map(source => (
              <blockquote key={`${source.url}:${source.quote}`}>
                <p>{source.quote}</p>
                <a href={source.url} rel="noreferrer" target="_blank">{source.title || source.url}</a>
              </blockquote>
            ))}
          </article>
        ))}
      </section>
    ) : null}

    <div className="stats">
      <a href="#contacts" className="stat-card" title="Click to view & select contacts">
        <strong>{overview.contact_count}</strong>
        <span>Contacts</span>
        <small>Click to view &amp; select</small>
      </a>
      <a href="#emails" className="stat-card" title="Click to view email history">
        <strong>{overview.email_count}</strong>
        <span>Email records</span>
        <small>Click to view sent emails</small>
      </a>
      <a href="#replies-section" className="stat-card" title="Click to view inbound replies">
        <strong>{overview.reply_count}</strong>
        <span>Replies</span>
        <small>Click to view replies</small>
      </a>
      <a href="#meetings" className="stat-card" title="Click to view meetings">
        <strong>{overview.meeting_count}</strong>
        <span>Confirmed meetings</span>
        <small>Click to view meetings</small>
      </a>
    </div>
    <section id="overview"><h2>Overview</h2>
      <div style={{ margin: "16px 0", padding: "16px", background: "var(--ip-paper)", borderRadius: "8px", border: "1px solid var(--ip-line)", maxWidth: "600px" }}>
        <label style={{ display: "block", fontWeight: 600, color: "var(--ip-ink)", marginBottom: "6px", fontSize: "14px" }}>
 Company Domain &amp; Official Website
        </label>
        <div style={{ display: "flex", gap: "8px" }}>
          <input
 value={domainInput}
 onChange={e => setDomainInput(e.target.value)}
 placeholder="e.g. tatamotors.com or vrlgroup.in"
 style={{ flex: 1, padding: "8px 12px" }}
          />
          <button
 type="button"
 className="secondary"
 disabled={savingDomain || !domainInput.trim()}
 onClick={handleSaveDomain}
 >
 {savingDomain ? "Saving..." : "Save domain"}
          </button>
        </div>
 {domainNotice && <small style={{ color: "var(--ip-success)", display: "block", marginTop: "6px", fontWeight: 600 }}>✓ {domainNotice}</small>}
        <small style={{ color: "var(--ip-muted)", display: "block", marginTop: "6px" }}>
 Confirming the company domain enables autonomous background multi-agent research and public source verification.
        </small>
      </div>
      <p><strong>Industry:</strong> {lead.industry || "Not recorded"} · <strong>Location:</strong> {lead.location || "Not recorded"}</p>
      <p><strong>Revenue:</strong> {lead.revenue || "Not recorded"} · <strong>Lead owner:</strong> {overview.owner || "Not implemented"}</p>
      <p><strong>Lifecycle stage:</strong> {overview.lifecycle_stage || "Not implemented"} · <strong>Domain:</strong> {lead.domain || "Not confirmed"}</p>
      <p>
        <strong>Contact number:</strong> {lead.phone || "Not recorded"}{" "}
 {lead.phone && (
          <Link
 href={`/telephony?lead=${encodeURIComponent(lead.id)}&tab=sarvam_agent`}
 style={{
 marginLeft: 8,
 fontSize: 12,
 color: "var(--ip-primary)",
 fontWeight: 700,
 textDecoration: "underline",
 }}
 >
 [ Launch Sarvam Voice Agent]
          </Link>
 )}{" "}
 · <strong>Remarks:</strong> {lead.remarks || "—"}
      </p>
      <p><strong>Key person information:</strong> {lead.key_person_info || "—"} · <strong>Designation:</strong> {lead.designation || "—"} director</p>
 {Object.keys(lead.extra || {}).length > 0 &&
        <details><summary>Additional imported data</summary><pre>{JSON.stringify(lead.extra, null, 2)}</pre></details>}
 {(lead.extra?.outstanding_amount || financialSummary?.outstanding_amount) && (
        <div style={{
 margin: "16px 0",
 padding: "16px 20px",
 background: (financialSummary?.financial_health || lead.extra?.sme_financial_health) === "critical_overdue" ? "var(--ip-error-soft)" : (financialSummary?.financial_health || lead.extra?.sme_financial_health) === "overdue_risk" ? "var(--ip-warning-soft)" : "var(--ip-success-soft)",
 borderRadius: "10px",
 border: `1px solid ${(financialSummary?.financial_health || lead.extra?.sme_financial_health) === "critical_overdue" ? "var(--ip-error-soft)" : (financialSummary?.financial_health || lead.extra?.sme_financial_health) === "overdue_risk" ? "var(--ip-warning-soft)" : "var(--ip-success-soft)"}`,
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 12
 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
              <span style={{ fontSize: 18 }}><UiIcon name="chart" size={16} /></span>
              <strong style={{ fontSize: 14, color: "var(--ip-ink)" }}>SME Financial Ledger &amp; OCR Telemetry</strong>
              <span style={{
 fontSize: 11,
 fontWeight: 700,
 padding: "2px 8px",
 borderRadius: 999,
 background: (financialSummary?.financial_health || lead.extra?.sme_financial_health) === "critical_overdue" ? "var(--ip-error)" : (financialSummary?.financial_health || lead.extra?.sme_financial_health) === "overdue_risk" ? "var(--ip-warning)" : "var(--ip-success)",
 color: "var(--ip-surface)"
 }}>
 {((financialSummary?.financial_health || lead.extra?.sme_financial_health) || "awaiting_review").replace(/_/g, " ").toUpperCase()}
              </span>
            </div>
            <div style={{ fontSize: 13, color: "var(--ip-ink)", display: "flex", gap: 16, flexWrap: "wrap", marginTop: 4 }}>
              <span><strong>Outstanding Dues:</strong> <span style={{ fontWeight: 800, color: (financialSummary?.financial_health || lead.extra?.sme_financial_health) === "healthy_settled" ? "var(--ip-success)" : "var(--ip-error)" }}>{financialSummary?.outstanding_amount || lead.extra?.outstanding_amount || "₹ 0.00"}</span></span>
              <span><strong>Total Invoiced:</strong> <strong style={{ color: "var(--ip-ink)" }}>{financialSummary?.total_invoiced || lead.revenue || lead.extra?.total_invoiced || "₹ 0.00"}</strong></span>
 {(financialSummary?.gstin || lead.extra?.gstin) && <span><strong>Verified GSTIN:</strong> <code style={{ color: "var(--ip-success)", fontWeight: 700 }}>{financialSummary?.gstin || lead.extra?.gstin}</code></span>}
 {(financialSummary?.pan || lead.extra?.pan) && <span><strong>PAN:</strong> <code style={{ color: "var(--ip-primary)", fontWeight: 700 }}>{financialSummary?.pan || lead.extra?.pan}</code></span>}
            </div>
          </div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
            <a
 href={`${API}/api/ocr/lead/${encodeURIComponent(params.id)}/export-pdf`}
 target="_blank"
 rel="noopener noreferrer"
 style={{
 padding: "8px 14px",
 background: "var(--ip-ink)",
 color: "var(--ip-on-ink)",
 borderRadius: "6px",
 fontSize: "12.5px",
 fontWeight: 600,
 textDecoration: "none",
 whiteSpace: "nowrap",
 }}
 >
 Export Ledger PDF
            </a>
            <a
 href="#ocr"
 style={{
 padding: "8px 16px",
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 borderRadius: "6px",
 fontSize: "13px",
 fontWeight: 600,
 textDecoration: "none",
 whiteSpace: "nowrap",
 }}
 >
 Manage Invoices &amp; Run OCR Agent →
            </a>
          </div>
        </div>
 )}
 {overview.meeting_count > 0 && (
        <div style={{ margin: "16px 0", padding: "16px 20px", background: "var(--ip-success-soft)", borderRadius: "10px", border: "1px solid var(--ip-success-soft)", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
              <span style={{ fontSize: 16 }}><UiIcon name="clipboard" size={16} /></span>
              <strong style={{ fontSize: 14, color: "var(--ip-success)" }}>Meeting Minutes (MoM) &amp; Intelligence Ready</strong>
              <span style={{ fontSize: 11, background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "2px 8px", borderRadius: 10, fontWeight: 700 }}>
 {overview.meeting_count} {overview.meeting_count === 1 ? "Meeting" : "Meetings"}
              </span>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: "#14532d" }}>
 AI MoM, executive summary, customer requirements, pain points, and action items are automatically generated for {lead.company_name}.
            </p>
          </div>
          <a
 href="#meetings"
 style={{
 padding: "8px 16px",
 background: "var(--ip-success)",
 color: "var(--ip-on-success)",
 borderRadius: "6px",
 fontSize: "13px",
 fontWeight: 600,
 textDecoration: "none",
 whiteSpace: "nowrap",
 }}
 >
 View Meeting MoM ↓
          </a>
        </div>
 )}
      <p>Created date and next activity are not currently tracked as lifecycle fields.</p>
    </section>
    <section id="research" className="lead-intelligence-section">
      <IntelligenceWorkspace lead={{ id: lead.id, company_name: lead.company_name, domain: lead.domain }} />
    </section>
    <section id="contacts">
      <div id="outreach" />
      <h2>Contacts &amp; Direct Outreach</h2>
      <p style={{ color: "var(--ip-muted)", marginTop: "-4px", marginBottom: "16px" }}>
 Select decision-makers below to send personalized 1-on-1 emails. Attach collaterals, review drafts, and send directly from your connected mailbox.
      </p>
      <DirectOutreachPanel
 leadId={lead.id}
 companyName={lead.company_name}
 contactVersion={profile.contacts.map(c => c.id).join(",")}
 onActivity={reloadProfile}
      />
    </section>
    <section id="emails"><h2>Email and follow-up history</h2>
 {profile.email_history.length ? profile.email_history.map(email => <details className="detail" key={email.id}>
        <summary style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
          <div>
            <strong>{email.subject || "Untitled email"}</strong> · To <span style={{ color: "var(--ip-info)" }}>{email.recipient}</span>
          </div>
          <span className={`status-pill ${email.status === "sent" ? "positive" : "neutral"}`}>
 {email.status.toUpperCase()}
          </span>
        </summary>
        <p><strong>Recipient:</strong> {email.recipient} · <strong>Status:</strong> {email.status}</p>
        <p><strong>SMTP accepted:</strong> {date(email.sent_at)} {email.due_at ? `· Next scheduled: ${date(email.due_at)}` : ""}</p>
 {email.attachments && email.attachments.length > 0 && (
          <div style={{ margin: "10px 0", padding: "10px 14px", background: "var(--ip-paper)", borderRadius: "6px", border: "1px solid var(--ip-line)" }}>
            <span style={{ fontSize: "12px", fontWeight: 600, color: "var(--ip-muted)" }}> Collateral attached ({email.attachments.length}):</span>
            <div style={{ display: "flex", gap: "8px", marginTop: "6px", flexWrap: "wrap" }}>
 {email.attachments.map(att => (
                <span key={att.id} style={{ display: "inline-flex", alignItems: "center", gap: "6px", background: "var(--ip-surface)", border: "1px solid var(--ip-line-strong)", borderRadius: "4px", padding: "4px 8px", fontSize: "12px", color: "var(--ip-ink)" }}>
 {att.filename} ({Math.round(att.size_bytes / 1024)} KB)
                </span>
 ))}
            </div>
          </div>
 )}
        <pre>{email.body}</pre>
 {email.events.map((event, index) => <p key={`${event.type}:${index}`}>{event.type} · {date(event.occurred_at)}
 {event.type === "open" || event.type === "click" ? " · approximate tracking signal" : ""}</p>)}
      </details>) : <p>No email history is recorded for this company.</p>}
      <h3 id="replies-section">Inbound Replies</h3>
 {profile.replies.length ? profile.replies.map(reply => <details className="detail" key={reply.id}>
        <summary>{reply.subject || "Customer reply"} · {reply.classification || "Unclassified"} · {date(reply.received_at)}</summary>
        <p>From: {reply.recipient || "Unknown"}</p><pre>{reply.body}</pre>
      </details>) : <p>No matched replies are recorded.</p>}
    </section>
    <section id="signals" style={{ padding: "16px 0" }}>
      <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: "10px", padding: "20px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "12px", flexWrap: "wrap", gap: 12 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
              
              <h2 style={{ margin: 0, fontSize: 18, fontWeight: 700, color: "var(--ip-ink)" }}>Autonomous Market Intelligence &amp; Opportunity Signals</h2>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: "var(--muted)" }}>
 Continuous Playwright web monitoring detects plant expansions, fleet acquisitions, tenders, and business developments for {profile.lead.company_name}.
            </p>
          </div>
          <a
 href={`/market-intelligence`}
 style={{
 padding: "8px 16px",
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 borderRadius: "6px",
 fontSize: 13,
 fontWeight: 600,
 textDecoration: "none",
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 }}
 >
 Open Market Intelligence Radar <UiIcon name="arrow" size={14} />
          </a>
        </div>

 {marketSignals.length > 0 ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 12, marginTop: 14 }}>
 {marketSignals.map((sig) => (
              <div
 key={sig.id}
 style={{
 background: sig.priority_level === "high" ? "#fffbfb" : "var(--ip-paper)",
 border: sig.priority_level === "high" ? "1.5px solid #fca5a5" : "1px solid var(--ip-line)",
 borderRadius: 8,
 padding: "14px 16px",
 }}
 >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 8, marginBottom: 6 }}>
                  <div>
                    <span style={{ fontSize: 11, fontWeight: 700, color: "var(--red)", textTransform: "uppercase" }}>
 Matched solution:
                    </span>
                    <strong style={{ fontSize: 15, color: "var(--ip-ink)", marginLeft: 6 }}>{sig.product_name}</strong>
                  </div>
                  <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                    <span style={{ fontSize: 11, fontWeight: 700, background: sig.priority_level === "high" ? "var(--ip-error-soft)" : "var(--ip-warning-soft)", color: sig.priority_level === "high" ? "var(--red)" : "var(--ip-warning)", padding: "2px 8px", borderRadius: 6 }}>
 {sig.priority_level.toUpperCase()}
                    </span>
                    <span style={{ fontSize: 12, fontWeight: 800, background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "2px 8px", borderRadius: 6 }}>
 Readiness: {sig.sales_readiness_score}/100
                    </span>
                  </div>
                </div>

                <div style={{ fontSize: 13, color: "var(--ip-ink)", fontWeight: 600, marginBottom: 4 }}>
 {sig.article_headline || sig.event_title}
                </div>

                <div style={{ background: "var(--ip-success-soft)", border: "1px solid var(--ip-success-soft)", borderRadius: 6, padding: "8px 12px", marginTop: 6 }}>
                  <div style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-success)", textTransform: "uppercase" }}>
 Where this helps:
                  </div>
                  <div style={{ fontSize: 12, color: "#1e3a8a", marginTop: 2, fontWeight: 500 }}>
 &quot;{sig.suggested_next_action}&quot;
                  </div>
                </div>
              </div>
 ))}
          </div>
 ) : (
          <div style={{ padding: "14px 16px", background: "var(--ip-paper)", borderRadius: 8, border: "1px solid var(--ip-line)", marginTop: 12, fontSize: 13, color: "var(--ip-muted)" }}>
 No active market signals recorded yet for {profile.lead.company_name}. Crawlers monitor 62 Indian websites to automatically detect upcoming announcements, tenders, and expansions.
          </div>
 )}
      </div>
    </section>
    <section id="ocr" style={{ padding: "16px 0" }}>
      <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: "12px", padding: "24px" }}>
 {/* Header & Badges */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "20px", flexWrap: "wrap", gap: 12 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
              <span style={{ fontSize: 22 }}><UiIcon name="file" size={16} /></span>
              <h2 style={{ margin: 0, fontSize: 18, fontWeight: 800, color: "var(--ip-ink)" }}>
 Smart Document OCR &amp; SME Financial Intelligence
              </h2>
              <span style={{ fontSize: 11, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", padding: "2px 8px", borderRadius: 10, fontWeight: 700 }}>
 Tesseract OCR v5.5 (Eng+Hin)
              </span>
              <span style={{ fontSize: 11, background: "var(--ip-surface-2)", color: "var(--ip-info)", padding: "2px 8px", borderRadius: 10, fontWeight: 700 }}>
 Autonomous Financial Agent
              </span>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: "var(--ip-muted)", maxWidth: 840 }}>
 Ingest multiple invoices, tax bills, and account ledgers for this SME lead. The open-source Tesseract OCR engine extracts Indian GSTIN, PAN, line-item totals, and payment due dates, while the autonomous agent aggregates cumulative outstanding balances and updates the Lead record.
            </p>
          </div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
            <a
 href={`${API}/api/ocr/lead/${encodeURIComponent(params.id)}/export-pdf`}
 target="_blank"
 rel="noopener noreferrer"
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 padding: "8px 14px",
 background: "var(--ip-ink)",
 color: "var(--ip-on-ink)",
 border: "none",
 borderRadius: 6,
 fontSize: 12.5,
 fontWeight: 700,
 textDecoration: "none",
 cursor: "pointer",
 boxShadow: "0 1px 3px rgba(0,0,0,0.1)",
 }}
 >
 Export Ledger PDF
            </a>
            <button
 type="button"
 disabled={resyncingFinancials}
 onClick={handleResyncFinancials}
 style={{
 display: "flex",
 alignItems: "center",
 gap: 6,
 padding: "8px 14px",
 background: resyncingFinancials ? "var(--ip-muted)" : "linear-gradient(135deg, var(--ip-primary) 0%, var(--ip-primary) 100%)",
 color: "var(--ip-on-primary)",
 border: "none",
 borderRadius: 6,
 fontSize: 12.5,
 fontWeight: 700,
 cursor: resyncingFinancials ? "not-allowed" : "pointer",
 }}
 >
 {resyncingFinancials ? " Auditing & Resyncing..." : " Run Financial Agent Resync"}
            </button>
          </div>
        </div>

 {resyncNotice && (
          <div style={{ marginBottom: 16, padding: "8px 14px", background: "var(--ip-success-soft)", border: "1px solid #86efac", borderRadius: 8, fontSize: 12.5, color: "var(--ip-success)", fontWeight: 600 }}>
 ✓ {resyncNotice}
          </div>
 )}

 {/* Financial Telemetry Ribbon (4 Cards) */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 14, marginBottom: 20 }}>
 {/* Card 1: Outstanding Exposure */}
          <div style={{
 padding: "14px 16px",
 background: (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "critical_overdue" ? "var(--ip-error-soft)" : (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "overdue_risk" ? "var(--ip-warning-soft)" : "var(--ip-paper)",
 border: `1px solid ${(financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "critical_overdue" ? "var(--ip-error-soft)" : (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "overdue_risk" ? "var(--ip-warning-soft)" : "var(--ip-line)"}`,
 borderRadius: 10,
 }}>
            <small style={{ color: "var(--ip-muted)", fontWeight: 600, fontSize: 11, display: "block" }}>TOTAL OUTSTANDING EXPOSURE</small>
            <div style={{ fontSize: 20, fontWeight: 800, color: (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "healthy_settled" ? "var(--ip-success)" : "var(--ip-error)", marginTop: 4 }}>
 {financialSummary?.outstanding_amount || profile.lead.extra?.outstanding_amount || "₹ 0.00"}
            </div>
            <div style={{ fontSize: 11.5, color: "var(--ip-muted)", marginTop: 3 }}>
 {financialSummary?.overdue_amount && financialSummary.overdue_amount !== "₹ 0.00" ? (
                <span style={{ color: "var(--ip-error)", fontWeight: 700 }}> {financialSummary.overdue_amount} overdue ({financialSummary.overdue_count || 1} inv)</span>
 ) : (
                <span style={{ color: "var(--ip-success)", fontWeight: 600 }}>✓ All receivables current</span>
 )}
            </div>
          </div>

 {/* Card 2: Cumulative Invoiced */}
          <div style={{ padding: "14px 16px", background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 10 }}>
            <small style={{ color: "var(--ip-muted)", fontWeight: 600, fontSize: 11, display: "block" }}>CUMULATIVE INVOICED REVENUE</small>
            <div style={{ fontSize: 20, fontWeight: 800, color: "var(--ip-ink)", marginTop: 4 }}>
 {financialSummary?.total_invoiced || profile.lead.revenue || profile.lead.extra?.total_invoiced || "₹ 0.00"}
            </div>
            <small style={{ color: "var(--ip-primary)", fontWeight: 600, fontSize: 11.5, display: "block", marginTop: 3 }}>
 From reviewed invoice records
            </small>
          </div>

 {/* Card 3: Tax & Identifiers */}
          <div style={{ padding: "14px 16px", background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 10 }}>
            <small style={{ color: "var(--ip-muted)", fontWeight: 600, fontSize: 11, display: "block" }}>TAX IDENTIFIERS</small>
            <div style={{ fontSize: 13, fontWeight: 700, color: "var(--ip-ink)", marginTop: 4 }}>
 GSTIN: <code style={{ color: "var(--ip-success)", fontWeight: 800 }}>{financialSummary?.gstin || profile.lead.extra?.gstin || "Pending Scan"}</code>
            </div>
            <div style={{ fontSize: 12, color: "var(--ip-muted)", marginTop: 3 }}>
 PAN: <code style={{ color: "var(--ip-primary)", fontWeight: 700 }}>{financialSummary?.pan || profile.lead.extra?.pan || "Pending Scan"}</code>
            </div>
          </div>

 {/* Card 4: SME Financial Health */}
          <div style={{ padding: "14px 16px", background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 10 }}>
            <small style={{ color: "var(--ip-muted)", fontWeight: 600, fontSize: 11, display: "block" }}>SME FINANCIAL HEALTH</small>
            <div style={{ marginTop: 6 }}>
              <span style={{
 fontSize: 11,
 fontWeight: 800,
 padding: "3px 10px",
 borderRadius: 999,
 background: (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "critical_overdue" ? "var(--ip-error-soft)" : (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "overdue_risk" ? "var(--ip-warning-soft)" : (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "active_exposure" ? "var(--ip-line-strong)" : "var(--ip-success-soft)",
 color: (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "critical_overdue" ? "var(--ip-error)" : (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "overdue_risk" ? "var(--ip-warning)" : (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "active_exposure" ? "var(--ip-info)" : "var(--ip-success)",
 }}>
 {((financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) || "awaiting_review").replace(/_/g, " ").toUpperCase()}
              </span>
            </div>
            <div style={{ fontSize: 11, color: "var(--ip-muted)", marginTop: 6 }}>
 {ocrDocs.length} attachment{ocrDocs.length === 1 ? "" : "s"}
            </div>
          </div>
        </div>

 {/* Multi-Attachment Upload Zone */}
        <div style={{
 border: "2px dashed var(--ip-line-strong)",
 borderRadius: 10,
 padding: "20px 24px",
 background: "var(--ip-paper)",
 marginBottom: 24,
 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 14 }}>
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
                <span style={{ fontSize: 20 }}><UiIcon name="send" size={16} /></span>
                <strong style={{ fontSize: 14, color: "var(--ip-ink)" }}>Upload financial documents</strong>
              </div>
              <p style={{ margin: 0, fontSize: 12.5, color: "var(--ip-muted)" }}>
 Select single or multiple files (.pdf, .png, .jpg, .jpeg, .tiff, .bmp, .webp). Review extracted values before using invoices in the customer ledger.
              </p>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
              <select
 aria-label="Financial document type"
 value={docTypeToUpload}
 onChange={(e) => setDocTypeToUpload(e.target.value)}
 disabled={ocrScanning}
 style={{
 padding: "8px 12px",
 fontSize: 12.5,
 borderRadius: 6,
 border: "1px solid var(--ip-line-strong)",
 background: "var(--ip-surface)",
 color: "var(--ip-ink)",
 }}
 >
                <option value="invoice">Tax Invoice / Bill</option>
                <option value="ledger">Account Ledger / Statement</option>
                <option value="gst_certificate">GST Registration Certificate</option>
                <option value="purchase_order">Purchase Order / Quotation</option>
              </select>

              <label style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 padding: "8px 18px",
 background: ocrScanning ? "var(--ip-muted)" : "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 borderRadius: 6,
 fontSize: 13,
 fontWeight: 700,
 cursor: ocrScanning ? "not-allowed" : "pointer",
 boxShadow: "0 1px 3px rgba(0,0,0,0.1)",
 }}>
 {ocrScanning ? `Processing ${batchUploadCount || 1} Document(s) via Tesseract OCR...` : "+ Upload & Scan Documents (Batch)"}
                <input
 type="file"
 multiple
 accept=".pdf,.png,.jpg,.jpeg,.tiff,.bmp,.webp"
 disabled={ocrScanning}
 onChange={handleBatchOcrUpload}
 style={{ display: "none" }}
                />
              </label>
            </div>
          </div>

 {ocrError && (
            <div style={{ marginTop: 12, padding: "8px 12px", background: "var(--ip-error-soft)", border: "1px solid var(--ip-error-soft)", borderRadius: 6, fontSize: 12.5, color: "var(--ip-error)", fontWeight: 600 }}>
 {ocrError}
            </div>
 )}

 {ocrResult && (
            <div style={{ marginTop: 14, padding: "12px 16px", background: "var(--ip-success-soft)", border: "1px solid #86efac", borderRadius: 8, fontSize: 12.5, color: "var(--ip-success)" }}>
              <div style={{ fontWeight: 800, marginBottom: 4 }}>
 {ocrResult.processed_count ?? 0} document(s) saved for review
              </div>
              <div style={{ fontSize: 12, color: "var(--ip-success)" }}>
 Review invoice amounts before they are included in financial totals.
              </div>
            </div>
 )}
        </div>

 {/* Extracted Documents Table */}
        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
            <h4 style={{ margin: 0, fontSize: 14, fontWeight: 700, color: "var(--ip-ink)" }}>
 Attached SME Documents &amp; Invoices Ledger ({ocrDocs.length})
            </h4>
            <span style={{ fontSize: 11.5, color: "var(--ip-muted)" }}>
 Review extracted document details
            </span>
          </div>

 {ocrDocs.length === 0 ? (
            <div style={{ padding: 28, textAlign: "center", color: "var(--ip-muted)", fontSize: 13, background: "var(--ip-paper)", borderRadius: 8, border: "1px solid var(--ip-line)" }}>
 No invoices or financial attachments scanned yet for this company. Upload a document to start a review.
            </div>
 ) : (
            <div style={{ overflowX: "auto", border: "1px solid var(--ip-line)", borderRadius: 8 }}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5, textAlign: "left" }}>
                <thead>
                  <tr style={{ background: "var(--ip-paper)", borderBottom: "1px solid var(--ip-line)", color: "var(--ip-muted)" }}>
                    <th style={{ padding: "10px 14px", fontWeight: 700 }}>Document</th>
                    <th style={{ padding: "10px 14px", fontWeight: 700 }}>Type</th>
                    <th style={{ padding: "10px 14px", fontWeight: 700 }}>Invoice #</th>
                    <th style={{ padding: "10px 14px", fontWeight: 700 }}>Invoice / Due Date</th>
                    <th style={{ padding: "10px 14px", fontWeight: 700 }}>Total Invoiced</th>
                    <th style={{ padding: "10px 14px", fontWeight: 700 }}>Outstanding</th>
                    <th style={{ padding: "10px 14px", fontWeight: 700 }}>Status</th>
                    <th style={{ padding: "10px 14px", fontWeight: 700 }}>Review</th>
                    <th style={{ padding: "10px 14px", fontWeight: 700, textAlign: "right" }}>Action</th>
                  </tr>
                </thead>
                <tbody>
 {ocrDocs.map((doc: any) => {
 const data = doc.extracted_data || {};
 const isOverdue = data.is_overdue || false;
 const paymentStatus = doc.status === "needs_review" ? "Needs review" : (data.payment_status || "reviewed");
 return (
                      <tr key={doc.id} style={{ borderBottom: "1px solid var(--ip-surface-2)" }}>
                        <td style={{ padding: "10px 14px" }}>
                          <div style={{ fontWeight: 700, color: "var(--ip-ink)" }}> {doc.filename}</div>
                          <div style={{ fontSize: 11, color: "var(--ip-muted)" }}>{new Date(doc.created_at).toLocaleDateString()}</div>
                        </td>
                        <td style={{ padding: "10px 14px" }}>
                          <span style={{ fontSize: 11, fontWeight: 700, background: "var(--ip-surface-2)", color: "var(--ip-muted)", padding: "2px 6px", borderRadius: 4, textTransform: "capitalize" }}>
 {doc.document_type || "invoice"}
                          </span>
                        </td>
                        <td style={{ padding: "10px 14px" }}>
                          <code style={{ fontSize: 12, color: "var(--ip-ink)", fontWeight: 600 }}>{data.invoice_number || "—"}</code>
                        </td>
                        <td style={{ padding: "10px 14px" }}>
                          <div>{data.invoice_date || "—"}</div>
 {data.due_date && (
                            <div style={{ fontSize: 11, color: isOverdue ? "var(--ip-error)" : "var(--ip-muted)", fontWeight: isOverdue ? 700 : 400 }}>
 Due: {data.due_date} {isOverdue && "(Overdue)"}
                            </div>
 )}
                        </td>
                        <td style={{ padding: "10px 14px", fontWeight: 700, color: "var(--ip-ink)" }}>
 {data.total_amount ? `₹ ${Number(data.total_amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : "—"}
                        </td>
                        <td style={{ padding: "10px 14px", fontWeight: 700, color: (data.outstanding_amount && Number(data.outstanding_amount) > 0) ? "var(--ip-error)" : "var(--ip-success)" }}>
 {data.outstanding_amount ? `₹ ${Number(data.outstanding_amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : (data.total_amount ? `₹ ${Number(data.total_amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : "₹ 0.00")}
                        </td>
                        <td style={{ padding: "10px 14px" }}>
                          <span style={{
 fontSize: 10.5,
 fontWeight: 800,
 padding: "2px 6px",
 borderRadius: 4,
 background: paymentStatus === "paid" ? "var(--ip-success-soft)" : paymentStatus === "partially_paid" ? "var(--ip-warning-soft)" : paymentStatus === "overdue" ? "var(--ip-error-soft)" : "var(--ip-surface-2)",
 color: paymentStatus === "paid" ? "var(--ip-success)" : paymentStatus === "partially_paid" ? "var(--ip-warning)" : paymentStatus === "overdue" ? "var(--ip-error)" : "var(--ip-muted)",
 }}>
 {paymentStatus.replace("_", " ").toUpperCase()}
                          </span>
                        </td>
                        <td style={{ padding: "10px 14px", color: "var(--ip-success)", fontWeight: 600 }}>
 ✓ {doc.status === "needs_review" ? "Pending" : "Reviewed"}
                        </td>
                        <td style={{ padding: "10px 14px", textAlign: "right" }}>
                          <button
 type="button"
 onClick={() => { setReviewError(""); setSelectedDocModal(doc); }}
 style={{
 padding: "4px 8px",
 fontSize: 11.5,
 fontWeight: 600,
 background: "var(--ip-primary-soft)",
 color: "var(--ip-primary)",
 border: "none",
 borderRadius: 4,
 cursor: "pointer",
 }}
 >
 Inspect OCR &amp; Data
                          </button>
                        </td>
                      </tr>
 );
 })}
                </tbody>
              </table>
            </div>
 )}
        </div>
      </div>
    </section>
    <section id="meetings" style={{ padding: "16px 0" }}>
      <UnifiedMeetingsView
 leadId={profile.lead.id}
 title={`${profile.lead.company_name} — Meetings & Intelligence`}
 description={`Scheduled discussions, instant video meetings, recordings, transcripts, and AI analysis for ${profile.lead.company_name}.`}
      />
    </section>
    <section id="commercial">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <div>
          <h2 style={{ margin: "0 0 4px 0", fontSize: 20, fontWeight: 700, color: "var(--ip-ink)" }}>Commercial 360 &amp; Revenue Operations</h2>
          <p style={{ margin: 0, fontSize: 13, color: "var(--ip-muted)" }}>Unified record connecting Deals, CPQ Quotes, GST Invoices, Support SLAs &amp; Customer Health</p>
        </div>
 {comm360 && (
          <div style={{ display: "flex", gap: 10 }}>
            <span style={{ fontSize: 13, fontWeight: 700, background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "4px 12px", borderRadius: 8, border: "1px solid var(--ip-success-soft)" }}>
 Closed Won: {new Intl.NumberFormat("en-IN", { style: "currency", currency: comm360.financial_summary?.currency || "INR", maximumFractionDigits: 0 }).format(comm360.financial_summary?.closed_won_revenue || 0)}
            </span>
            <span style={{ fontSize: 13, fontWeight: 700, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", padding: "4px 12px", borderRadius: 8, border: "1px solid #ddd6fe" }}>
 Open Pipeline: {new Intl.NumberFormat("en-IN", { style: "currency", currency: comm360.financial_summary?.currency || "INR", maximumFractionDigits: 0 }).format(comm360.financial_summary?.open_pipeline_revenue || 0)}
            </span>
          </div>
 )}
      </div>

 {comm360 ? (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 16 }}>
 {/* Opportunities / Deals */}
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 10, padding: 16 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
              <strong style={{ fontSize: 14, color: "var(--ip-ink)" }}>CRM Opportunities ({comm360.opportunities.length})</strong>
              <a href="/crm" style={{ fontSize: 12, color: "var(--ip-primary)", textDecoration: "none", fontWeight: 600 }}>Open CRM →</a>
            </div>
 {comm360.opportunities.length > 0 ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
 {comm360.opportunities.map((o: any) => (
                  <div key={o.id} style={{ padding: "8px 12px", background: "var(--ip-paper)", borderRadius: 6, border: "1px solid var(--ip-line)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div>
                      <div style={{ fontSize: 13, fontWeight: 600, color: "var(--ip-ink)" }}>{o.name}</div>
                      <small style={{ color: "var(--ip-muted)" }}>Status: {o.status.toUpperCase()} · Win Prob: {o.probability}%</small>
                    </div>
                    <strong style={{ fontSize: 13, color: "var(--ip-ink)" }}>
 {new Intl.NumberFormat("en-IN", { style: "currency", currency: o.currency || "INR", maximumFractionDigits: 0 }).format(o.amount || 0)}
                    </strong>
                  </div>
 ))}
              </div>
 ) : <small style={{ color: "var(--ip-muted)" }}>No opportunities created yet for this account.</small>}
          </div>

 {/* Quotes & Invoices */}
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 10, padding: 16 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
              <strong style={{ fontSize: 14, color: "var(--ip-ink)" }}>CPQ Quotes &amp; Invoices</strong>
              <a href="/commerce" style={{ fontSize: 12, color: "var(--ip-primary)", textDecoration: "none", fontWeight: 600 }}>Open Commerce →</a>
            </div>
 {comm360.quotes.length > 0 || comm360.invoices.length > 0 ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
 {comm360.quotes.map((q: any) => (
                  <div key={q.id} style={{ padding: "8px 12px", background: "var(--ip-paper)", borderRadius: 6, border: "1px solid var(--ip-line)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div>
                      <div style={{ fontSize: 13, fontWeight: 600, color: "var(--ip-ink)" }}> {q.quote_number}: {q.title}</div>
                      <small style={{ color: "var(--ip-muted)" }}>Quote status: {q.status.toUpperCase()}</small>
                    </div>
                    <strong style={{ fontSize: 13, color: "var(--ip-ink)" }}>{q.currency} {q.total_amount?.toLocaleString()}</strong>
                  </div>
 ))}
 {comm360.invoices.map((inv: any) => (
                  <div key={inv.id} style={{ padding: "8px 12px", background: "var(--ip-paper)", borderRadius: 6, border: "1px solid var(--ip-line)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div>
                      <div style={{ fontSize: 13, fontWeight: 600, color: "var(--ip-ink)" }}> {inv.invoice_number}</div>
                      <small style={{ color: "var(--ip-muted)" }}>Invoice status: {inv.status.toUpperCase()}</small>
                    </div>
                    <strong style={{ fontSize: 13, color: inv.status === "paid" ? "var(--ip-success)" : "var(--ip-ink)" }}>{inv.currency} {inv.total_amount?.toLocaleString()}</strong>
                  </div>
 ))}
              </div>
 ) : <small style={{ color: "var(--ip-muted)" }}>No active quotes or invoices issued yet.</small>}
          </div>

 {/* Support Tickets & Health Radar */}
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 10, padding: 16 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
              <strong style={{ fontSize: 14, color: "var(--ip-ink)" }}>Support Tickets &amp; Health Radar</strong>
              <a href="/customers" style={{ fontSize: 12, color: "var(--ip-primary)", textDecoration: "none", fontWeight: 600 }}>Open Support →</a>
            </div>
            <div style={{ display: "flex", gap: 12, marginBottom: 10, background: "var(--ip-paper)", padding: "8px 12px", borderRadius: 8 }}>
              <div>
                <small style={{ color: "var(--ip-muted)", display: "block" }}>Health Score</small>
                <strong style={{ fontSize: 16, color: comm360.health.health_score >= 80 ? "var(--ip-success)" : "var(--ip-warning)" }}>
 {comm360.health.health_score}/100
                </strong>
              </div>
              <div>
                <small style={{ color: "var(--ip-muted)", display: "block" }}>Onboarding</small>
                <strong style={{ fontSize: 16, color: "var(--ip-ink)" }}>{comm360.health.onboarding_pct}%</strong>
              </div>
              <div>
                <small style={{ color: "var(--ip-muted)", display: "block" }}>Status</small>
                <strong style={{ fontSize: 14, color: "var(--ip-ink)", textTransform: "capitalize" }}>{comm360.health.health_status}</strong>
              </div>
            </div>
 {comm360.support_tickets.length > 0 ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
 {comm360.support_tickets.map((t: any) => (
                  <div key={t.id} style={{ padding: "6px 10px", background: "var(--ip-paper)", borderRadius: 6, border: "1px solid var(--ip-line)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div>
                      <span style={{ fontSize: 12, fontWeight: 600, color: "var(--ip-ink)" }}> {t.ticket_number}: {t.subject}</span>
                    </div>
                    <span style={{ fontSize: 11, fontWeight: 700, padding: "2px 6px", borderRadius: 4, background: t.priority === "urgent" ? "var(--ip-error-soft)" : "var(--ip-surface-2)", color: t.priority === "urgent" ? "var(--ip-error)" : "var(--ip-muted)" }}>
 {t.priority.toUpperCase()}
                    </span>
                  </div>
 ))}
              </div>
 ) : <small style={{ color: "var(--ip-success)" }}>✓ Zero open support issues.</small>}
          </div>
        </div>
 ) : (
        <p>Loading Commercial 360 data...</p>
 )}
    </section>
    <section id="timeline"><h2>Activity timeline</h2>
 {profile.timeline.length ? profile.timeline.map((activity, index) => <div className="detail" key={`${activity.type}:${index}`}>
        <strong>{activity.summary}</strong><p>{activity.type} · {date(activity.occurred_at)}</p>
 {Object.keys(activity.details).length > 0 && <small>{JSON.stringify(activity.details)}</small>}
      </div>) : <p>No activity history is recorded.</p>}
 {profile.timeline.length >= profile.timeline_limit && <p>Showing the most recent {profile.timeline_limit} events.</p>}
    </section>

 {/* Document OCR & Financial Telemetry Modal */}
 {selectedDocModal && (
      <div style={{
 position: "fixed",
 inset: 0,
 background: "rgba(15, 23, 42, 0.6)",
 backdropFilter: "blur(4px)",
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 zIndex: 9999,
 padding: 20,
 }}>
        <div style={{
 background: "var(--ip-surface)",
 borderRadius: 14,
 maxWidth: 780,
 width: "100%",
 maxHeight: "90vh",
 overflowY: "auto",
 boxShadow: "0 20px 25px -5px rgba(0, 0, 0, 0.2)",
 padding: 24,
 border: "1px solid var(--ip-line)",
 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 16 }}>
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ fontSize: 20 }}><UiIcon name="file" size={16} /></span>
                <h3 style={{ margin: 0, fontSize: 17, fontWeight: 800, color: "var(--ip-ink)" }}>
 {selectedDocModal.filename}
                </h3>
                <span style={{ fontSize: 11, fontWeight: 700, padding: "2px 8px", borderRadius: 4, background: "var(--ip-surface-2)", color: "var(--ip-muted)", textTransform: "capitalize" }}>
 {selectedDocModal.document_type || "invoice"}
                </span>
              </div>
              <small style={{ color: "var(--ip-muted)", display: "block", marginTop: 4 }}>
 Scanned &amp; Extracted on {new Date(selectedDocModal.created_at).toLocaleString()} · {selectedDocModal.status === "needs_review" ? "Needs review" : "Reviewed"}
              </small>
            </div>
            <button
 type="button"
 onClick={() => setSelectedDocModal(null)}
 style={{
 border: "none",
 background: "var(--ip-surface-2)",
 color: "var(--ip-muted)",
 borderRadius: "50%",
 width: 32,
 height: 32,
 cursor: "pointer",
 fontWeight: 700,
 fontSize: 16,
 }}
 >
 ✕
            </button>
          </div>

          {selectedDocModal.status === "needs_review" && (
            <form key={selectedDocModal.id} onSubmit={approveDocument} style={{ marginBottom: 20, padding: 16, border: "1px solid #dbe5f5", borderRadius: 10, background: "#f5f9ff" }}>
              <h3 style={{ margin: "0 0 8px", fontSize: 15 }}>Review extracted values</h3>
              <p style={{ color: "var(--ip-muted)", fontSize: 13 }}>Compare these fields with the original document. Approved invoices contribute to the customer ledger.</p>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 155px), 1fr))", gap: 10 }}>
                {([["invoice_number", "Invoice number"], ["total_amount", "Invoice total"], ["outstanding_amount", "Outstanding"], ["tax_amount", "Tax"], ["gstin", "GSTIN"], ["pan", "PAN"]] as const).map(([name, label]) => (
                  <label key={name}>{label}
                    <input name={name} type={name.endsWith("_amount") ? "number" : "text"}
                      min={name.endsWith("_amount") ? "0" : undefined} step={name.endsWith("_amount") ? "0.01" : undefined}
                      required={name === "total_amount" && selectedDocModal.document_type === "invoice"}
                      defaultValue={selectedDocModal.extracted_data?.[name] ?? ""}
                    />
                  </label>
                ))}
              </div>
              <button disabled={reviewSaving} type="submit" style={{ marginTop: 12 }}>{reviewSaving ? "Saving…" : "Approve document"}</button>
              {reviewError && <p role="alert" style={{ color: "var(--ip-error)" }}>{reviewError}</p>}
            </form>
          )}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 16, marginBottom: 20 }}>
 {/* Extracted Structured Data */}
            <div style={{ background: "var(--ip-paper)", padding: 16, borderRadius: 8, border: "1px solid var(--ip-line)" }}>
              <strong style={{ fontSize: 13, color: "var(--ip-ink)", display: "block", marginBottom: 10 }}>Structured Financial Fields</strong>
              <div style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12.5, color: "var(--ip-ink)" }}>
                <div><strong>Invoice Number:</strong> <code>{selectedDocModal.extracted_data?.invoice_number || "N/A"}</code></div>
                <div><strong>Invoice Date:</strong> {selectedDocModal.extracted_data?.invoice_date || "N/A"}</div>
                <div><strong>Due Date:</strong> {selectedDocModal.extracted_data?.due_date || "N/A"}</div>
                <div><strong>Total Invoiced:</strong> <strong style={{ color: "var(--ip-ink)" }}>₹ {Number(selectedDocModal.extracted_data?.total_amount || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</strong></div>
                <div><strong>Outstanding Dues:</strong> <strong style={{ color: "var(--ip-error)" }}>₹ {Number(selectedDocModal.extracted_data?.outstanding_amount || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</strong></div>
                <div><strong>Payment Status:</strong> <span style={{ textTransform: "uppercase", fontWeight: 700, color: selectedDocModal.extracted_data?.payment_status === "paid" ? "var(--ip-success)" : "var(--ip-error)" }}>{selectedDocModal.extracted_data?.payment_status || "unpaid"}</span></div>
                <div><strong>GSTIN:</strong> <code>{selectedDocModal.extracted_data?.gstin || "Not detected"}</code></div>
                <div><strong>PAN:</strong> <code>{selectedDocModal.extracted_data?.pan || "Not detected"}</code></div>
 {selectedDocModal.extracted_data?.taxes && (
                  <div style={{ marginTop: 6, paddingTop: 6, borderTop: "1px dashed var(--ip-line-strong)" }}>
                    <small style={{ color: "var(--ip-muted)", display: "block", marginBottom: 2 }}>Tax Breakdown:</small>
                    <div>CGST: ₹{selectedDocModal.extracted_data.taxes.cgst || 0} · SGST: ₹{selectedDocModal.extracted_data.taxes.sgst || 0} · IGST: ₹{selectedDocModal.extracted_data.taxes.igst || 0}</div>
                  </div>
 )}
              </div>
            </div>

 {/* Raw OCR Text */}
            <div style={{ background: "var(--ip-paper)", padding: 16, borderRadius: 8, border: "1px solid var(--ip-line)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                <strong style={{ fontSize: 13, color: "var(--ip-ink)" }}>Raw OCR Extracted Text</strong>
                <span style={{ fontSize: 11, color: "var(--ip-muted)" }}>Tesseract / PyPDF</span>
              </div>
              <pre style={{
 maxHeight: 220,
 overflowY: "auto",
 background: "var(--ip-paper)",
 color: "var(--ip-ink)",
 padding: 12,
 borderRadius: 6,
 fontSize: 11,
 fontFamily: "monospace",
 whiteSpace: "pre-wrap",
 wordBreak: "break-all",
 margin: 0,
 }}>
 {selectedDocModal.raw_text || selectedDocModal.extracted_data?.raw_text_snippet || "No raw text available."}
              </pre>
            </div>
          </div>

          <div style={{ display: "flex", justifyContent: "flex-end" }}>
            <button
 type="button"
 onClick={() => setSelectedDocModal(null)}
 style={{
 padding: "8px 18px",
 background: "var(--ip-ink)",
 color: "var(--ip-on-ink)",
 border: "none",
 borderRadius: 6,
 fontSize: 13,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 Close
            </button>
          </div>
        </div>
      </div>
 )}
  </main>;
}
