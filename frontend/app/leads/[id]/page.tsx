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
 return <main>
    <header><div><p className="eyebrow">InsightPilots / Lead 360</p><h1>{lead.company_name}</h1>
      <p>{lead.domain || "Domain not confirmed"} · Multi-Tenant Workspace</p></div>
      <a href="/dashboard#companies">← Lead workspace</a></header>
    <div className="actions">
      <button
 type="button"
 className="button-link"
 style={{
 background: "linear-gradient(135deg, #4f46e5 0%, #6366f1 100%)",
 color: "#ffffff",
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
 background: "linear-gradient(135deg, #4f46e5 0%, #3730a3 100%)",
 color: "#ffffff",
 border: "none",
 cursor: "pointer",
 fontWeight: "600",
 textDecoration: "none",
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 boxShadow: "0 2px 8px rgba(79, 70, 229, 0.25)",
 }}
 title="Launch Autonomous Indic Voice Agent calibrated with this Lead's profile"
 >
        <UiIcon name="spark" size={16} /> Launch Sarvam Voice Agent
      </Link>
      <Link
 href={`/telephony?lead=${encodeURIComponent(lead.id)}&phone=${encodeURIComponent(lead.phone || "")}`}
 className="button-link"
 style={{
 background: "linear-gradient(135deg, #0284c7 0%, #0369a1 100%)",
 color: "#ffffff",
 border: "none",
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
    <nav className="actions" aria-label="Lead profile sections">
 {[["overview", "Overview"], ["research", "Intelligence"], ["signals", "Market Signals"], ["ocr", "Document OCR & Invoices"], ["contacts", "Contacts & Direct Outreach"],
 ["emails", "Email history"], ["meetings", "Meetings"], ["commercial", "Commercial"], ["timeline", "Timeline"]].map(([section, title]) =>
        <a key={section} href={`#${section}`}>{title}</a>)}
    </nav>
    <section id="overview"><h2>Overview</h2>
      <div style={{ margin: "16px 0", padding: "16px", background: "#f8fafc", borderRadius: "8px", border: "1px solid #e2e8f0", maxWidth: "600px" }}>
        <label style={{ display: "block", fontWeight: 600, color: "#0f172a", marginBottom: "6px", fontSize: "14px" }}>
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
 {domainNotice && <small style={{ color: "#059669", display: "block", marginTop: "6px", fontWeight: 600 }}>✓ {domainNotice}</small>}
        <small style={{ color: "#64748b", display: "block", marginTop: "6px" }}>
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
 color: "#4f46e5",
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
 background: (financialSummary?.financial_health || lead.extra?.sme_financial_health) === "critical_overdue" ? "#fef2f2" : (financialSummary?.financial_health || lead.extra?.sme_financial_health) === "overdue_risk" ? "#fffbeb" : "#f0fdf4",
 borderRadius: "10px",
 border: `1px solid ${(financialSummary?.financial_health || lead.extra?.sme_financial_health) === "critical_overdue" ? "#fecaca" : (financialSummary?.financial_health || lead.extra?.sme_financial_health) === "overdue_risk" ? "#fde68a" : "#bbf7d0"}`,
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 12
 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
              <span style={{ fontSize: 18 }}><UiIcon name="chart" size={16} /></span>
              <strong style={{ fontSize: 14, color: "#0f172a" }}>SME Financial Ledger &amp; OCR Telemetry</strong>
              <span style={{
 fontSize: 11,
 fontWeight: 700,
 padding: "2px 8px",
 borderRadius: 999,
 background: (financialSummary?.financial_health || lead.extra?.sme_financial_health) === "critical_overdue" ? "#dc2626" : (financialSummary?.financial_health || lead.extra?.sme_financial_health) === "overdue_risk" ? "#d97706" : "#16a34a",
 color: "#ffffff"
 }}>
 {((financialSummary?.financial_health || lead.extra?.sme_financial_health) || "awaiting_review").replace(/_/g, " ").toUpperCase()}
              </span>
            </div>
            <div style={{ fontSize: 13, color: "#334155", display: "flex", gap: 16, flexWrap: "wrap", marginTop: 4 }}>
              <span><strong>Outstanding Dues:</strong> <span style={{ fontWeight: 800, color: (financialSummary?.financial_health || lead.extra?.sme_financial_health) === "healthy_settled" ? "#16a34a" : "#dc2626" }}>{financialSummary?.outstanding_amount || lead.extra?.outstanding_amount || "₹ 0.00"}</span></span>
              <span><strong>Total Invoiced:</strong> <strong style={{ color: "#0f172a" }}>{financialSummary?.total_invoiced || lead.revenue || lead.extra?.total_invoiced || "₹ 0.00"}</strong></span>
 {(financialSummary?.gstin || lead.extra?.gstin) && <span><strong>Verified GSTIN:</strong> <code style={{ color: "#15803d", fontWeight: 700 }}>{financialSummary?.gstin || lead.extra?.gstin}</code></span>}
 {(financialSummary?.pan || lead.extra?.pan) && <span><strong>PAN:</strong> <code style={{ color: "#4338ca", fontWeight: 700 }}>{financialSummary?.pan || lead.extra?.pan}</code></span>}
            </div>
          </div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
            <a
 href={`${API}/api/ocr/lead/${encodeURIComponent(params.id)}/export-pdf`}
 target="_blank"
 rel="noopener noreferrer"
 style={{
 padding: "8px 14px",
 background: "#0f172a",
 color: "#ffffff",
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
 background: "#4f46e5",
 color: "#ffffff",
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
        <div style={{ margin: "16px 0", padding: "16px 20px", background: "#f0fdf4", borderRadius: "10px", border: "1px solid #bbf7d0", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
              <span style={{ fontSize: 16 }}><UiIcon name="clipboard" size={16} /></span>
              <strong style={{ fontSize: 14, color: "#166534" }}>Meeting Minutes (MoM) &amp; Intelligence Ready</strong>
              <span style={{ fontSize: 11, background: "#dcfce7", color: "#15803d", padding: "2px 8px", borderRadius: 10, fontWeight: 700 }}>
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
 background: "#16a34a",
 color: "#ffffff",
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
      <p style={{ color: "#64748b", marginTop: "-4px", marginBottom: "16px" }}>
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
            <strong>{email.subject || "Untitled email"}</strong> · To <span style={{ color: "#0284c7" }}>{email.recipient}</span>
          </div>
          <span className={`status-pill ${email.status === "sent" ? "positive" : "neutral"}`}>
 {email.status.toUpperCase()}
          </span>
        </summary>
        <p><strong>Recipient:</strong> {email.recipient} · <strong>Status:</strong> {email.status}</p>
        <p><strong>SMTP accepted:</strong> {date(email.sent_at)} {email.due_at ? `· Next scheduled: ${date(email.due_at)}` : ""}</p>
 {email.attachments && email.attachments.length > 0 && (
          <div style={{ margin: "10px 0", padding: "10px 14px", background: "#f8fafc", borderRadius: "6px", border: "1px solid #e2e8f0" }}>
            <span style={{ fontSize: "12px", fontWeight: 600, color: "#475569" }}> Collateral attached ({email.attachments.length}):</span>
            <div style={{ display: "flex", gap: "8px", marginTop: "6px", flexWrap: "wrap" }}>
 {email.attachments.map(att => (
                <span key={att.id} style={{ display: "inline-flex", alignItems: "center", gap: "6px", background: "#ffffff", border: "1px solid #cbd5e1", borderRadius: "4px", padding: "4px 8px", fontSize: "12px", color: "#0f172a" }}>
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
      <div style={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: "10px", padding: "20px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "12px", flexWrap: "wrap", gap: 12 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
              
              <h2 style={{ margin: 0, fontSize: 18, fontWeight: 700, color: "#0f172a" }}>Autonomous Market Intelligence &amp; Opportunity Signals</h2>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: "var(--muted)" }}>
 Continuous Playwright web monitoring detects plant expansions, fleet acquisitions, tenders, and business developments for {profile.lead.company_name}.
            </p>
          </div>
          <a
 href={`/market-intelligence`}
 style={{
 padding: "8px 16px",
 background: "var(--red)",
 color: "#ffffff",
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
 background: sig.priority_level === "high" ? "#fffbfb" : "#f8fafc",
 border: sig.priority_level === "high" ? "1.5px solid #fca5a5" : "1px solid #e2e8f0",
 borderRadius: 8,
 padding: "14px 16px",
 }}
 >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 8, marginBottom: 6 }}>
                  <div>
                    <span style={{ fontSize: 11, fontWeight: 700, color: "var(--red)", textTransform: "uppercase" }}>
 Matched solution:
                    </span>
                    <strong style={{ fontSize: 15, color: "#0f172a", marginLeft: 6 }}>{sig.product_name}</strong>
                  </div>
                  <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                    <span style={{ fontSize: 11, fontWeight: 700, background: sig.priority_level === "high" ? "#fee2e2" : "#fef3c7", color: sig.priority_level === "high" ? "var(--red)" : "#d97706", padding: "2px 8px", borderRadius: 6 }}>
 {sig.priority_level.toUpperCase()}
                    </span>
                    <span style={{ fontSize: 12, fontWeight: 800, background: "#f0fdf4", color: "#166534", padding: "2px 8px", borderRadius: 6 }}>
 Readiness: {sig.sales_readiness_score}/100
                    </span>
                  </div>
                </div>

                <div style={{ fontSize: 13, color: "#0f172a", fontWeight: 600, marginBottom: 4 }}>
 {sig.article_headline || sig.event_title}
                </div>

                <div style={{ background: "#f0fdf4", border: "1px solid #bbf7d0", borderRadius: 6, padding: "8px 12px", marginTop: 6 }}>
                  <div style={{ fontSize: 11, fontWeight: 700, color: "#166534", textTransform: "uppercase" }}>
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
          <div style={{ padding: "14px 16px", background: "#f8fafc", borderRadius: 8, border: "1px solid #e2e8f0", marginTop: 12, fontSize: 13, color: "#64748b" }}>
 No active market signals recorded yet for {profile.lead.company_name}. Crawlers monitor 62 Indian websites to automatically detect upcoming announcements, tenders, and expansions.
          </div>
 )}
      </div>
    </section>
    <section id="ocr" style={{ padding: "16px 0" }}>
      <div style={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: "12px", padding: "24px" }}>
 {/* Header & Badges */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "20px", flexWrap: "wrap", gap: 12 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
              <span style={{ fontSize: 22 }}><UiIcon name="file" size={16} /></span>
              <h2 style={{ margin: 0, fontSize: 18, fontWeight: 800, color: "#0f172a" }}>
 Smart Document OCR &amp; SME Financial Intelligence
              </h2>
              <span style={{ fontSize: 11, background: "#ede9fe", color: "#6d28d9", padding: "2px 8px", borderRadius: 10, fontWeight: 700 }}>
 Tesseract OCR v5.5 (Eng+Hin)
              </span>
              <span style={{ fontSize: 11, background: "#dbeafe", color: "#1e40af", padding: "2px 8px", borderRadius: 10, fontWeight: 700 }}>
 Autonomous Financial Agent
              </span>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: "#64748b", maxWidth: 840 }}>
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
 background: "#0f172a",
 color: "#ffffff",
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
 background: resyncingFinancials ? "#94a3b8" : "linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%)",
 color: "#ffffff",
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
          <div style={{ marginBottom: 16, padding: "8px 14px", background: "#f0fdf4", border: "1px solid #86efac", borderRadius: 8, fontSize: 12.5, color: "#166534", fontWeight: 600 }}>
 ✓ {resyncNotice}
          </div>
 )}

 {/* Financial Telemetry Ribbon (4 Cards) */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 14, marginBottom: 20 }}>
 {/* Card 1: Outstanding Exposure */}
          <div style={{
 padding: "14px 16px",
 background: (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "critical_overdue" ? "#fef2f2" : (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "overdue_risk" ? "#fffbeb" : "#f8fafc",
 border: `1px solid ${(financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "critical_overdue" ? "#fecaca" : (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "overdue_risk" ? "#fde68a" : "#e2e8f0"}`,
 borderRadius: 10,
 }}>
            <small style={{ color: "#64748b", fontWeight: 600, fontSize: 11, display: "block" }}>TOTAL OUTSTANDING EXPOSURE</small>
            <div style={{ fontSize: 20, fontWeight: 800, color: (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "healthy_settled" ? "#16a34a" : "#dc2626", marginTop: 4 }}>
 {financialSummary?.outstanding_amount || profile.lead.extra?.outstanding_amount || "₹ 0.00"}
            </div>
            <div style={{ fontSize: 11.5, color: "#64748b", marginTop: 3 }}>
 {financialSummary?.overdue_amount && financialSummary.overdue_amount !== "₹ 0.00" ? (
                <span style={{ color: "#b91c1c", fontWeight: 700 }}> {financialSummary.overdue_amount} overdue ({financialSummary.overdue_count || 1} inv)</span>
 ) : (
                <span style={{ color: "#15803d", fontWeight: 600 }}>✓ All receivables current</span>
 )}
            </div>
          </div>

 {/* Card 2: Cumulative Invoiced */}
          <div style={{ padding: "14px 16px", background: "#f8fafc", border: "1px solid #e2e8f0", borderRadius: 10 }}>
            <small style={{ color: "#64748b", fontWeight: 600, fontSize: 11, display: "block" }}>CUMULATIVE INVOICED REVENUE</small>
            <div style={{ fontSize: 20, fontWeight: 800, color: "#0f172a", marginTop: 4 }}>
 {financialSummary?.total_invoiced || profile.lead.revenue || profile.lead.extra?.total_invoiced || "₹ 0.00"}
            </div>
            <small style={{ color: "#4f46e5", fontWeight: 600, fontSize: 11.5, display: "block", marginTop: 3 }}>
 From reviewed invoice records
            </small>
          </div>

 {/* Card 3: Tax & Identifiers */}
          <div style={{ padding: "14px 16px", background: "#f8fafc", border: "1px solid #e2e8f0", borderRadius: 10 }}>
            <small style={{ color: "#64748b", fontWeight: 600, fontSize: 11, display: "block" }}>TAX IDENTIFIERS</small>
            <div style={{ fontSize: 13, fontWeight: 700, color: "#0f172a", marginTop: 4 }}>
 GSTIN: <code style={{ color: "#166534", fontWeight: 800 }}>{financialSummary?.gstin || profile.lead.extra?.gstin || "Pending Scan"}</code>
            </div>
            <div style={{ fontSize: 12, color: "#475569", marginTop: 3 }}>
 PAN: <code style={{ color: "#4338ca", fontWeight: 700 }}>{financialSummary?.pan || profile.lead.extra?.pan || "Pending Scan"}</code>
            </div>
          </div>

 {/* Card 4: SME Financial Health */}
          <div style={{ padding: "14px 16px", background: "#f8fafc", border: "1px solid #e2e8f0", borderRadius: 10 }}>
            <small style={{ color: "#64748b", fontWeight: 600, fontSize: 11, display: "block" }}>SME FINANCIAL HEALTH</small>
            <div style={{ marginTop: 6 }}>
              <span style={{
 fontSize: 11,
 fontWeight: 800,
 padding: "3px 10px",
 borderRadius: 999,
 background: (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "critical_overdue" ? "#fee2e2" : (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "overdue_risk" ? "#fef3c7" : (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "active_exposure" ? "#dbeafe" : "#dcfce7",
 color: (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "critical_overdue" ? "#991b1b" : (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "overdue_risk" ? "#92400e" : (financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) === "active_exposure" ? "#1e40af" : "#166534",
 }}>
 {((financialSummary?.financial_health || profile.lead.extra?.sme_financial_health) || "awaiting_review").replace(/_/g, " ").toUpperCase()}
              </span>
            </div>
            <div style={{ fontSize: 11, color: "#94a3b8", marginTop: 6 }}>
 {ocrDocs.length} attachment{ocrDocs.length === 1 ? "" : "s"}
            </div>
          </div>
        </div>

 {/* Multi-Attachment Upload Zone */}
        <div style={{
 border: "2px dashed #cbd5e1",
 borderRadius: 10,
 padding: "20px 24px",
 background: "#fafaf9",
 marginBottom: 24,
 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 14 }}>
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
                <span style={{ fontSize: 20 }}><UiIcon name="send" size={16} /></span>
                <strong style={{ fontSize: 14, color: "#0f172a" }}>Upload financial documents</strong>
              </div>
              <p style={{ margin: 0, fontSize: 12.5, color: "#64748b" }}>
 Select single or multiple files (.pdf, .png, .jpg, .jpeg, .tiff, .bmp, .webp). Review extracted values before using invoices in the customer ledger.
              </p>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
              <select
 value={docTypeToUpload}
 onChange={(e) => setDocTypeToUpload(e.target.value)}
 disabled={ocrScanning}
 style={{
 padding: "8px 12px",
 fontSize: 12.5,
 borderRadius: 6,
 border: "1px solid #cbd5e1",
 background: "#ffffff",
 color: "#0f172a",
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
 background: ocrScanning ? "#94a3b8" : "#4f46e5",
 color: "#ffffff",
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
            <div style={{ marginTop: 12, padding: "8px 12px", background: "#fef2f2", border: "1px solid #fecaca", borderRadius: 6, fontSize: 12.5, color: "#dc2626", fontWeight: 600 }}>
 {ocrError}
            </div>
 )}

 {ocrResult && (
            <div style={{ marginTop: 14, padding: "12px 16px", background: "#f0fdf4", border: "1px solid #86efac", borderRadius: 8, fontSize: 12.5, color: "#166534" }}>
              <div style={{ fontWeight: 800, marginBottom: 4 }}>
 {ocrResult.processed_count ?? 0} document(s) saved for review
              </div>
              <div style={{ fontSize: 12, color: "#15803d" }}>
 Review invoice amounts before they are included in financial totals.
              </div>
            </div>
 )}
        </div>

 {/* Extracted Documents Table */}
        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
            <h4 style={{ margin: 0, fontSize: 14, fontWeight: 700, color: "#0f172a" }}>
 Attached SME Documents &amp; Invoices Ledger ({ocrDocs.length})
            </h4>
            <span style={{ fontSize: 11.5, color: "#64748b" }}>
 Review extracted document details
            </span>
          </div>

 {ocrDocs.length === 0 ? (
            <div style={{ padding: 28, textAlign: "center", color: "#94a3b8", fontSize: 13, background: "#f8fafc", borderRadius: 8, border: "1px solid #e2e8f0" }}>
 No invoices or financial attachments scanned yet for this company. Upload a document to start a review.
            </div>
 ) : (
            <div style={{ overflowX: "auto", border: "1px solid #e2e8f0", borderRadius: 8 }}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5, textAlign: "left" }}>
                <thead>
                  <tr style={{ background: "#f8fafc", borderBottom: "1px solid #e2e8f0", color: "#475569" }}>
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
                      <tr key={doc.id} style={{ borderBottom: "1px solid #f1f5f9" }}>
                        <td style={{ padding: "10px 14px" }}>
                          <div style={{ fontWeight: 700, color: "#0f172a" }}> {doc.filename}</div>
                          <div style={{ fontSize: 11, color: "#94a3b8" }}>{new Date(doc.created_at).toLocaleDateString()}</div>
                        </td>
                        <td style={{ padding: "10px 14px" }}>
                          <span style={{ fontSize: 11, fontWeight: 700, background: "#f1f5f9", color: "#475569", padding: "2px 6px", borderRadius: 4, textTransform: "capitalize" }}>
 {doc.document_type || "invoice"}
                          </span>
                        </td>
                        <td style={{ padding: "10px 14px" }}>
                          <code style={{ fontSize: 12, color: "#0f172a", fontWeight: 600 }}>{data.invoice_number || "—"}</code>
                        </td>
                        <td style={{ padding: "10px 14px" }}>
                          <div>{data.invoice_date || "—"}</div>
 {data.due_date && (
                            <div style={{ fontSize: 11, color: isOverdue ? "#dc2626" : "#64748b", fontWeight: isOverdue ? 700 : 400 }}>
 Due: {data.due_date} {isOverdue && "(Overdue)"}
                            </div>
 )}
                        </td>
                        <td style={{ padding: "10px 14px", fontWeight: 700, color: "#0f172a" }}>
 {data.total_amount ? `₹ ${Number(data.total_amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : "—"}
                        </td>
                        <td style={{ padding: "10px 14px", fontWeight: 700, color: (data.outstanding_amount && Number(data.outstanding_amount) > 0) ? "#dc2626" : "#16a34a" }}>
 {data.outstanding_amount ? `₹ ${Number(data.outstanding_amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : (data.total_amount ? `₹ ${Number(data.total_amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : "₹ 0.00")}
                        </td>
                        <td style={{ padding: "10px 14px" }}>
                          <span style={{
 fontSize: 10.5,
 fontWeight: 800,
 padding: "2px 6px",
 borderRadius: 4,
 background: paymentStatus === "paid" ? "#dcfce7" : paymentStatus === "partially_paid" ? "#fef3c7" : paymentStatus === "overdue" ? "#fee2e2" : "#f1f5f9",
 color: paymentStatus === "paid" ? "#166534" : paymentStatus === "partially_paid" ? "#92400e" : paymentStatus === "overdue" ? "#991b1b" : "#475569",
 }}>
 {paymentStatus.replace("_", " ").toUpperCase()}
                          </span>
                        </td>
                        <td style={{ padding: "10px 14px", color: "#166534", fontWeight: 600 }}>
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
 background: "#e0e7ff",
 color: "#4338ca",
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
          <h2 style={{ margin: "0 0 4px 0", fontSize: 20, fontWeight: 700, color: "#0f172a" }}>Commercial 360 &amp; Revenue Operations</h2>
          <p style={{ margin: 0, fontSize: 13, color: "#64748b" }}>Unified record connecting Deals, CPQ Quotes, GST Invoices, Support SLAs &amp; Customer Health</p>
        </div>
 {comm360 && (
          <div style={{ display: "flex", gap: 10 }}>
            <span style={{ fontSize: 13, fontWeight: 700, background: "#f0fdf4", color: "#166534", padding: "4px 12px", borderRadius: 8, border: "1px solid #bbf7d0" }}>
 Closed Won: {new Intl.NumberFormat("en-IN", { style: "currency", currency: comm360.financial_summary?.currency || "INR", maximumFractionDigits: 0 }).format(comm360.financial_summary?.closed_won_revenue || 0)}
            </span>
            <span style={{ fontSize: 13, fontWeight: 700, background: "#f5f3ff", color: "#4f46e5", padding: "4px 12px", borderRadius: 8, border: "1px solid #ddd6fe" }}>
 Open Pipeline: {new Intl.NumberFormat("en-IN", { style: "currency", currency: comm360.financial_summary?.currency || "INR", maximumFractionDigits: 0 }).format(comm360.financial_summary?.open_pipeline_revenue || 0)}
            </span>
          </div>
 )}
      </div>

 {comm360 ? (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 16 }}>
 {/* Opportunities / Deals */}
          <div style={{ background: "#ffffff", border: "1px solid #eae6df", borderRadius: 10, padding: 16 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
              <strong style={{ fontSize: 14, color: "#0f172a" }}>CRM Opportunities ({comm360.opportunities.length})</strong>
              <a href="/crm" style={{ fontSize: 12, color: "#4f46e5", textDecoration: "none", fontWeight: 600 }}>Open CRM →</a>
            </div>
 {comm360.opportunities.length > 0 ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
 {comm360.opportunities.map((o: any) => (
                  <div key={o.id} style={{ padding: "8px 12px", background: "#faf8f5", borderRadius: 6, border: "1px solid #eae6df", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div>
                      <div style={{ fontSize: 13, fontWeight: 600, color: "#0f172a" }}>{o.name}</div>
                      <small style={{ color: "#64748b" }}>Status: {o.status.toUpperCase()} · Win Prob: {o.probability}%</small>
                    </div>
                    <strong style={{ fontSize: 13, color: "#0f172a" }}>
 {new Intl.NumberFormat("en-IN", { style: "currency", currency: o.currency || "INR", maximumFractionDigits: 0 }).format(o.amount || 0)}
                    </strong>
                  </div>
 ))}
              </div>
 ) : <small style={{ color: "#94a3b8" }}>No opportunities created yet for this account.</small>}
          </div>

 {/* Quotes & Invoices */}
          <div style={{ background: "#ffffff", border: "1px solid #eae6df", borderRadius: 10, padding: 16 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
              <strong style={{ fontSize: 14, color: "#0f172a" }}>CPQ Quotes &amp; Invoices</strong>
              <a href="/commerce" style={{ fontSize: 12, color: "#4f46e5", textDecoration: "none", fontWeight: 600 }}>Open Commerce →</a>
            </div>
 {comm360.quotes.length > 0 || comm360.invoices.length > 0 ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
 {comm360.quotes.map((q: any) => (
                  <div key={q.id} style={{ padding: "8px 12px", background: "#faf8f5", borderRadius: 6, border: "1px solid #eae6df", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div>
                      <div style={{ fontSize: 13, fontWeight: 600, color: "#0f172a" }}> {q.quote_number}: {q.title}</div>
                      <small style={{ color: "#64748b" }}>Quote status: {q.status.toUpperCase()}</small>
                    </div>
                    <strong style={{ fontSize: 13, color: "#0f172a" }}>{q.currency} {q.total_amount?.toLocaleString()}</strong>
                  </div>
 ))}
 {comm360.invoices.map((inv: any) => (
                  <div key={inv.id} style={{ padding: "8px 12px", background: "#faf8f5", borderRadius: 6, border: "1px solid #eae6df", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div>
                      <div style={{ fontSize: 13, fontWeight: 600, color: "#0f172a" }}> {inv.invoice_number}</div>
                      <small style={{ color: "#64748b" }}>Invoice status: {inv.status.toUpperCase()}</small>
                    </div>
                    <strong style={{ fontSize: 13, color: inv.status === "paid" ? "#166534" : "#0f172a" }}>{inv.currency} {inv.total_amount?.toLocaleString()}</strong>
                  </div>
 ))}
              </div>
 ) : <small style={{ color: "#94a3b8" }}>No active quotes or invoices issued yet.</small>}
          </div>

 {/* Support Tickets & Health Radar */}
          <div style={{ background: "#ffffff", border: "1px solid #eae6df", borderRadius: 10, padding: 16 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
              <strong style={{ fontSize: 14, color: "#0f172a" }}>Support Tickets &amp; Health Radar</strong>
              <a href="/customers" style={{ fontSize: 12, color: "#4f46e5", textDecoration: "none", fontWeight: 600 }}>Open Support →</a>
            </div>
            <div style={{ display: "flex", gap: 12, marginBottom: 10, background: "#faf8f5", padding: "8px 12px", borderRadius: 8 }}>
              <div>
                <small style={{ color: "#64748b", display: "block" }}>Health Score</small>
                <strong style={{ fontSize: 16, color: comm360.health.health_score >= 80 ? "#166534" : "#d97706" }}>
 {comm360.health.health_score}/100
                </strong>
              </div>
              <div>
                <small style={{ color: "#64748b", display: "block" }}>Onboarding</small>
                <strong style={{ fontSize: 16, color: "#0f172a" }}>{comm360.health.onboarding_pct}%</strong>
              </div>
              <div>
                <small style={{ color: "#64748b", display: "block" }}>Status</small>
                <strong style={{ fontSize: 14, color: "#0f172a", textTransform: "capitalize" }}>{comm360.health.health_status}</strong>
              </div>
            </div>
 {comm360.support_tickets.length > 0 ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
 {comm360.support_tickets.map((t: any) => (
                  <div key={t.id} style={{ padding: "6px 10px", background: "#f8fafc", borderRadius: 6, border: "1px solid #e2e8f0", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div>
                      <span style={{ fontSize: 12, fontWeight: 600, color: "#0f172a" }}> {t.ticket_number}: {t.subject}</span>
                    </div>
                    <span style={{ fontSize: 11, fontWeight: 700, padding: "2px 6px", borderRadius: 4, background: t.priority === "urgent" ? "#fee2e2" : "#f1f5f9", color: t.priority === "urgent" ? "#991b1b" : "#475569" }}>
 {t.priority.toUpperCase()}
                    </span>
                  </div>
 ))}
              </div>
 ) : <small style={{ color: "#166534" }}>✓ Zero open support issues.</small>}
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
 background: "#ffffff",
 borderRadius: 14,
 maxWidth: 780,
 width: "100%",
 maxHeight: "90vh",
 overflowY: "auto",
 boxShadow: "0 20px 25px -5px rgba(0, 0, 0, 0.2)",
 padding: 24,
 border: "1px solid #e2e8f0",
 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 16 }}>
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ fontSize: 20 }}><UiIcon name="file" size={16} /></span>
                <h3 style={{ margin: 0, fontSize: 17, fontWeight: 800, color: "#0f172a" }}>
 {selectedDocModal.filename}
                </h3>
                <span style={{ fontSize: 11, fontWeight: 700, padding: "2px 8px", borderRadius: 4, background: "#f1f5f9", color: "#475569", textTransform: "capitalize" }}>
 {selectedDocModal.document_type || "invoice"}
                </span>
              </div>
              <small style={{ color: "#64748b", display: "block", marginTop: 4 }}>
 Scanned &amp; Extracted on {new Date(selectedDocModal.created_at).toLocaleString()} · {selectedDocModal.status === "needs_review" ? "Needs review" : "Reviewed"}
              </small>
            </div>
            <button
 type="button"
 onClick={() => setSelectedDocModal(null)}
 style={{
 border: "none",
 background: "#f1f5f9",
 color: "#64748b",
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
              <p style={{ color: "#475569", fontSize: 13 }}>Compare these fields with the original document. Approved invoices contribute to the customer ledger.</p>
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
              {reviewError && <p role="alert" style={{ color: "#b91c1c" }}>{reviewError}</p>}
            </form>
          )}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 16, marginBottom: 20 }}>
 {/* Extracted Structured Data */}
            <div style={{ background: "#f8fafc", padding: 16, borderRadius: 8, border: "1px solid #e2e8f0" }}>
              <strong style={{ fontSize: 13, color: "#0f172a", display: "block", marginBottom: 10 }}>Structured Financial Fields</strong>
              <div style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12.5, color: "#334155" }}>
                <div><strong>Invoice Number:</strong> <code>{selectedDocModal.extracted_data?.invoice_number || "N/A"}</code></div>
                <div><strong>Invoice Date:</strong> {selectedDocModal.extracted_data?.invoice_date || "N/A"}</div>
                <div><strong>Due Date:</strong> {selectedDocModal.extracted_data?.due_date || "N/A"}</div>
                <div><strong>Total Invoiced:</strong> <strong style={{ color: "#0f172a" }}>₹ {Number(selectedDocModal.extracted_data?.total_amount || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</strong></div>
                <div><strong>Outstanding Dues:</strong> <strong style={{ color: "#dc2626" }}>₹ {Number(selectedDocModal.extracted_data?.outstanding_amount || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</strong></div>
                <div><strong>Payment Status:</strong> <span style={{ textTransform: "uppercase", fontWeight: 700, color: selectedDocModal.extracted_data?.payment_status === "paid" ? "#16a34a" : "#dc2626" }}>{selectedDocModal.extracted_data?.payment_status || "unpaid"}</span></div>
                <div><strong>GSTIN:</strong> <code>{selectedDocModal.extracted_data?.gstin || "Not detected"}</code></div>
                <div><strong>PAN:</strong> <code>{selectedDocModal.extracted_data?.pan || "Not detected"}</code></div>
 {selectedDocModal.extracted_data?.taxes && (
                  <div style={{ marginTop: 6, paddingTop: 6, borderTop: "1px dashed #cbd5e1" }}>
                    <small style={{ color: "#64748b", display: "block", marginBottom: 2 }}>Tax Breakdown:</small>
                    <div>CGST: ₹{selectedDocModal.extracted_data.taxes.cgst || 0} · SGST: ₹{selectedDocModal.extracted_data.taxes.sgst || 0} · IGST: ₹{selectedDocModal.extracted_data.taxes.igst || 0}</div>
                  </div>
 )}
              </div>
            </div>

 {/* Raw OCR Text */}
            <div style={{ background: "#f8fafc", padding: 16, borderRadius: 8, border: "1px solid #e2e8f0" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                <strong style={{ fontSize: 13, color: "#0f172a" }}>Raw OCR Extracted Text</strong>
                <span style={{ fontSize: 11, color: "#64748b" }}>Tesseract / PyPDF</span>
              </div>
              <pre style={{
 maxHeight: 220,
 overflowY: "auto",
 background: "#0f172a",
 color: "#e2e8f0",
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
 background: "#0f172a",
 color: "#ffffff",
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
