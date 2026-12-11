"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import UiIcon from "../../components/ui-icon";
import WorkspaceOverview from "../../components/workspace-overview";
import IntelligenceWorkspace from "../../components/intelligence-workspace";
import BulkOutreachModal from "../../components/bulk-outreach-modal";
import { getApiBase } from "../../lib/api-config";
import { useAuth } from "../../lib/auth-context";
import { type Product } from "../../lib/products";

const API = getApiBase();
const LEADS_PER_PAGE = 50;
const fields = [
 ["company_name", "Company name"],
 ["domain", "Company domain"],
 ["email", "Email ID"],
 ["revenue", "Revenue"],
 ["phone", "Contact number"],
 ["remarks", "Remarks"],
 ["key_person_info", "Key person contact info"],
 ["designation", "Designation"],
 ["industry", "Industry"],
 ["location", "Location"],
] as const;
type Field = typeof fields[number][0];
type Sheet = {
 name: string; headers: string[]; row_count: number; column_count: number;
 preview: Record<string, string>[];
};
type Preview = { id: string; headers: string[]; sheets: Sheet[]; row_count: number };
type Batch = {
 id: string; filename: string; status: string; error: string | null;
 counts?: Record<string, number>;
 rows?: { sheet_name: string; row_number: number; status: string; message: string | null; original: Record<string, string> }[];
};
type Lead = {
 id: string; company_name: string; domain: string | null; email: string | null;
 industry: string | null; designation: string | null; location: string | null;
 revenue: string | null; phone: string | null; remarks: string | null;
 key_person_info: string | null; extra: Record<string, string>;
 lifecycle_stage?: string | null; score?: number | null;
};
type Candidate = {
 id: string; name: string | null; title: string | null;
 department: string | null; seniority: string | null; organization: string | null;
 organization_domain: string | null; organization_matches: boolean;
 linkedin_url: string | null; has_email: boolean | null; retrieved_at: string;
};
type Contact = {
 id: string; name: string | null; title: string | null; email: string | null;
 department: string | null; seniority: string | null; linkedin_url: string | null;
 location: string | null; is_key_decision_maker: boolean; verification_status: string;
 source: string; retrieved_at: string;
};

async function request<T>(path: string, options?: RequestInit): Promise<T> {
 const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
 const headers = new Headers(options?.headers || {});
 headers.set("Accept", "application/json");
 if (token && !headers.has("Authorization")) {
 headers.set("Authorization", `Bearer ${token}`);
 }

 const response = await fetch(API + path, { ...options, headers });
 if (!response.ok) {
 let detail = `Request failed (${response.status})`;
 try {
 const text = await response.text();
 if (text) {
 try {
 const body = JSON.parse(text);
 if (body?.detail) {
 detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
 }
 } catch {
          // not json
 }
 }
 } catch {
      // response body was not readable
 }
 throw new Error(detail);
 }

 const text = await response.text();
 if (!text || !text.trim()) {
 return {} as T;
 }
 try {
 return JSON.parse(text) as T;
 } catch {
 return {} as T;
 }
}

function jsonOptions(method: string, body: unknown): RequestInit {
 return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

function guessMapping(headers: string[]): Record<string, string> {
 const aliases: Record<Field, string[]> = {
 company_name: ["company name", "company"],
 domain: ["company domain", "domain"],
 email: ["email id", "email", "email address"],
 revenue: ["revenue"],
 phone: ["contact number", "phone", "phone number"],
 remarks: ["remarks", "notes"],
 key_person_info: ["key person contact info", "key person"],
 designation: ["designation", "job title", "title"],
 industry: ["industry"],
 location: ["location", "company location"],
 };
 return Object.fromEntries(fields.map(([field]) => [
 field, headers.find(header => aliases[field].includes(header.trim().toLowerCase())) ?? "",
 ]));
}

export default function Home() {
 return (
   <Suspense fallback={<main><p>Loading your workspace…</p></main>}><CompanyWorkspace /></Suspense>
 );
}

function CompanyWorkspace() {
 const { fetchWithAuth, organization, token } = useAuth();
 const requestedLeadId = useSearchParams().get("lead");
 const openedLeadId = useRef("");
 const leadSelection = useRef(0);
 const [preview, setPreview] = useState<Preview | null>(null);
 const [mapping, setMapping] = useState<Record<string, Record<string, string>>>({});
 const [selectedSheets, setSelectedSheets] = useState<string[]>([]);
 const [batches, setBatches] = useState<Batch[]>([]);
 const [showBulkModal, setShowBulkModal] = useState(false);
 const [batch, setBatch] = useState<Batch | null>(null);
 const [leads, setLeads] = useState<Lead[]>([]);
 const [lead, setLead] = useState<Lead | null>(null);
 const [domain, setDomain] = useState("");
 const [candidates, setCandidates] = useState<Candidate[]>([]);
 const [confirmedCandidates, setConfirmedCandidates] = useState<string[]>([]);
 const [searched, setSearched] = useState(false);
 const [contacts, setContacts] = useState<Contact[]>([]);
 const [manualName, setManualName] = useState("");
 const [manualTitle, setManualTitle] = useState("");
 const [manualEmail, setManualEmail] = useState("");
 const [message, setMessage] = useState("");
 const [busy, setBusy] = useState(false);
 const [leadQuery, setLeadQuery] = useState("");
 const [leadPage, setLeadPage] = useState(0);
 const [hasMoreLeads, setHasMoreLeads] = useState(false);
 const [workspaceCounts, setWorkspaceCounts] = useState({ companies: 0, domains: 0 });
 const [leadFilter, setLeadFilter] = useState("all");
 const [loaded, setLoaded] = useState(false);
 const [products, setProducts] = useState<Product[]>([]);
 const [workbench, setWorkbench] = useState<"contacts" | "research">("contacts");
 const fileInput = useRef<HTMLInputElement>(null);
 const workbenchElement = useRef<HTMLDivElement>(null);

 useEffect(() => {
   let active = true;
   fetchWithAuth("/api/products?status=active").then(async response => {
     if (!response.ok) throw new Error("Products unavailable");
     return response.json() as Promise<Product[]>;
   }).then(items => { if (active) setProducts(items); }).catch(() => { if (active) setProducts([]); });
   return () => { active = false; };
 }, [fetchWithAuth, organization?.id, token]);

 const refresh = useCallback(async (signal?: AbortSignal) => {
 try {
 const params = new URLSearchParams({
 search: leadQuery.trim(), domain_status: leadFilter,
 limit: String(LEADS_PER_PAGE), offset: String(leadPage * LEADS_PER_PAGE), include_totals: "true",
 });
 const [batchesRes, leadsRes] = await Promise.all([
 fetchWithAuth("/batches", { signal }).catch(() => null),
 fetchWithAuth(`/leads?${params}`, { signal }).catch(() => null),
 ]);
 if (signal?.aborted) return;
 if (batchesRes && batchesRes.ok) {
 const bData = await batchesRes.json();
 setBatches(Array.isArray(bData) ? bData : []);
 }
 if (leadsRes && leadsRes.ok) {
 const lData: Lead[] = await leadsRes.json();
 if (signal?.aborted) return;
 const rows = Array.isArray(lData) ? lData : [];
 setLeads(rows);
 setHasMoreLeads(leadsRes.headers.get("X-Has-More") === "true");
 setWorkspaceCounts({
 companies: Number(leadsRes.headers.get("X-Workspace-Companies") ?? rows.length),
 domains: Number(leadsRes.headers.get("X-Workspace-Domains") ?? rows.filter(item => item.domain).length),
 });
 }
 } catch {
      // quiet fallback
 } finally {
 if (!signal?.aborted) setLoaded(true);
 }
 }, [fetchWithAuth, leadQuery, leadFilter, leadPage]);

 useEffect(() => {
 const controller = new AbortController();
 const timer = window.setTimeout(() => void refresh(controller.signal), leadQuery ? 250 : 0);
 return () => {
 window.clearTimeout(timer);
 controller.abort();
 };
 }, [refresh, token, organization?.id, leadQuery]);

 const downloadProductTemplate = (product: Product) => {
   const productName = product.name.replace(/[^a-z0-9]+/gi, "_").replace(/^_|_$/g, "").toLowerCase() || "product";
   const headers = "Company name,Company domain,Email ID,Contact number,Revenue,Designation,Industry,Location,Key person contact info,Remarks\n";
   const blob = new Blob([headers], { type: "text/csv;charset=utf-8;" });
   const url = URL.createObjectURL(blob);
   const link = document.createElement("a");
   link.href = url;
   link.download = `${productName}_lead_import_template.csv`;
   document.body.appendChild(link);
   link.click();
   link.remove();
   URL.revokeObjectURL(url);
 };

 useEffect(() => {
 if (!batch?.id || batch.status !== "pending") return;
 const timer = setInterval(async () => {
 try {
 const updated = await request<Batch>(`/batches/${batch.id}`);
 setBatch(updated);
 if (updated.status !== "pending") await refresh();
 } catch (error) {
 setMessage(error instanceof Error ? error.message : "Could not check the import status.");
 }
 }, 3000);
 return () => clearInterval(timer);
 }, [batch?.id, batch?.status, refresh]);

 async function run(action: () => Promise<void>) {
 setBusy(true);
 setMessage("");
 try { await action(); }
 catch (error) { setMessage(error instanceof Error ? error.message : "Unexpected error."); }
 finally { setBusy(false); }
 }

 function upload(file?: File) {
 if (!file) return;
 void run(async () => {
 const data = new FormData();
 data.append("file", file);
 const result = await request<Preview>("/batches", { method: "POST", body: data });
 setPreview(result);
 setMapping(Object.fromEntries(result.sheets.map(sheet => [sheet.name, guessMapping(sheet.headers)])));
 setSelectedSheets(result.sheets.filter(sheet => sheet.headers.length > 0).map(sheet => sheet.name));
 setBatch(null);
 await refresh();
 });
 }

 function selectLead(value: Lead, view: "contacts" | "research" = "contacts") {
 const selection = ++leadSelection.current;
 setLead(value);
 setWorkbench(view);
 setDomain(value.domain ?? "");
 setCandidates([]);
 setContacts([]);
 setConfirmedCandidates([]);
 setSearched(true);
 void run(async () => {
 const [savedContacts, savedCandidates] = await Promise.all([
 request<Contact[]>(`/leads/${value.id}/contacts`),
 request<Candidate[]>(`/leads/${value.id}/apollo/search-results`),
 ]);
 if (selection === leadSelection.current) {
 setContacts(savedContacts);
 setCandidates(savedCandidates);
 }
 });
 }

 useEffect(() => {
 if (!requestedLeadId || requestedLeadId === openedLeadId.current) return;
 const requestedLead = leads.find(item => item.id === requestedLeadId);
 if (requestedLead) { openedLeadId.current = requestedLeadId; selectLead(requestedLead); }
 }, [requestedLeadId, leads]);

 const visibleLeads = leads.filter(item => leadQuery.toLowerCase().trim().split(/\s+/).every(term =>
 `${item.company_name} ${item.domain || ""} ${item.industry || ""} ${item.location || ""}`.toLowerCase().includes(term)))
 .filter(item => leadFilter === "all" || (leadFilter === "missing-domain" ? !item.domain : leadFilter === "missing-email" ? !item.email : !!item.domain));
 const isFreshWorkspace = products.length === 0 && workspaceCounts.companies === 0 && batches.length === 0;
 return (
    <main className="dashboard-page">
 <WorkspaceOverview
 key={organization?.id}
 companies={workspaceCounts.companies}
 domains={workspaceCounts.domains}
 imports={batches.length}
 loaded={loaded}
 showActivity={!isFreshWorkspace}
 productName={products[0]?.name}
 productIndustries={products[0]?.target_industries}
      />
 {message && <div role="alert" className="alert">{message}</div>}

 {/* 01 / INGESTION & SPREADSHEET IMPORT SECTION */}
      <section
 id="import"
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 14,
 padding: "26px 28px",
 marginBottom: 32,
 boxShadow: "0 2px 6px rgba(15, 23, 42, 0.04)",
 }}
 >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 16, marginBottom: 20 }}>
          <div>
            <h2 style={{ fontSize: 22, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 6px 0" }}>
 {products[0] ? `Import accounts for ${products[0].name}` : "Import your accounts"}
            </h2>
            <p style={{ fontSize: 13.5, color: "var(--ip-muted)", margin: 0, maxWidth: 680, lineHeight: 1.5 }}>
 Upload a spreadsheet of companies and review the details before you import them.
            </p>
          </div>

 {products[0] && <div style={{ display: "flex", flexDirection: "column", gap: 6, alignItems: "flex-end" }}>
            <span style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ip-muted)" }}>Product template</span>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", justifyContent: "flex-end" }}>
              <button
 type="button"
 onClick={() => downloadProductTemplate(products[0])}
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 padding: "6px 12px",
 background: "var(--ip-paper)",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 6,
 fontSize: 12,
 fontWeight: 650,
 color: "var(--ip-ink)",
 cursor: "pointer",
 }}
 >
                <span><UiIcon name="upload" size={16} /></span>
                <span>{products[0].name} (.csv)</span>
              </button>
            </div>
          </div>}
        </div>

 {/* MODERN DROPZONE */}
        <div
 className="dropzone hover-elevate"
 onDragOver={event => event.preventDefault()}
 onDrop={event => {
 event.preventDefault();
 upload(event.dataTransfer.files[0]);
 }}
 style={{
 border: "2px dashed var(--ip-muted)",
 borderRadius: 12,
 padding: "36px 20px",
 background: "linear-gradient(180deg, var(--ip-paper) 0%, var(--ip-paper) 100%)",
 textAlign: "center",
 cursor: "pointer",
 marginBottom: 20,
 }}
 onClick={() => fileInput.current?.click()}
 >
          <div style={{ width: 48, height: 48, borderRadius: 12, background: "var(--ip-primary-soft)", display: "inline-flex", alignItems: "center", justifyContent: "center", fontSize: 24, marginBottom: 12 }}><UiIcon name="folder" size={16} /></div>
          <strong style={{ display: "block", fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>
 Drop your spreadsheet here or choose a file
          </strong>
          <p style={{ fontSize: 13, color: "var(--ip-muted)", margin: "0 0 16px 0" }}>
 Excel or CSV files up to 10 MB and 5,000 rows per sheet
          </p>
          <div style={{ display: "inline-flex", gap: 12, alignItems: "center" }}>
            <button
 type="button"
 disabled={busy}
 onClick={(e) => {
 e.stopPropagation();
 fileInput.current?.click();
 }}
 style={{
 padding: "8px 18px",
 background: "var(--ip-ink)",
 color: "var(--ip-on-primary)",
 border: "none",
 borderRadius: 7,
 fontSize: 13,
 fontWeight: 650,
 cursor: "pointer",
 }}
 >
 Choose spreadsheet
            </button>
          </div>
          <input
 ref={fileInput}
 type="file"
 accept=".xlsx,.csv"
 hidden
 onChange={event => {
 upload(event.target.files?.[0]);
 event.target.value = "";
 }}
          />
        </div>

 {preview && <div className="mapping" style={{ marginTop: 24, padding: "20px 22px", background: "var(--ip-paper)", borderRadius: 10, border: "1px solid var(--ip-line)" }}>
          <h3 style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", marginTop: 0 }}>
 Review spreadsheet columns · {preview.sheets.length} sheets · {preview.row_count} rows
          </h3>
          <p style={{ fontSize: 13, color: "var(--ip-muted)" }}>
 Choose the sheets to import and identify the company name column on each one. We’ll keep extra columns with your company details.
          </p>
          <div className="actions" style={{ marginBottom: 16 }}>
            <button disabled={busy} onClick={() => setSelectedSheets(preview.sheets.filter(sheet => sheet.headers.length > 0).map(sheet => sheet.name))}>Select all non-empty sheets</button>
            <button disabled={busy} onClick={() => setSelectedSheets([])}>Clear selection</button>
          </div>
 {preview.sheets.map(sheet => {
 const selected = selectedSheets.includes(sheet.name);
 return <div className="detail" key={sheet.name} style={{ marginBottom: 14 }}>
              <label style={{ fontWeight: 650, color: "var(--ip-ink)" }}>
                <input type="checkbox" disabled={!sheet.headers.length}
 checked={selected} onChange={event => setSelectedSheets(event.target.checked ?
 [...selectedSheets, sheet.name] : selectedSheets.filter(name => name !== sheet.name))} />
 {" "}{sheet.name} · {sheet.row_count} non-empty rows · {sheet.column_count} columns
              </label>
 {sheet.headers.length === 0 ? <p style={{ fontSize: 12.5, color: "var(--ip-muted)" }}>This sheet is empty.</p> : <>
 {selected && <div className="grid" style={{ marginTop: 10 }}>
 {fields.map(([key, label]) => <label key={key} style={{ fontSize: 12.5, color: "var(--ip-muted)" }}>{label}{key === "company_name" && " *"}:
                    <select value={mapping[sheet.name]?.[key] ?? ""} onChange={event => setMapping({
 ...mapping, [sheet.name]: { ...mapping[sheet.name], [key]: event.target.value },
 })} style={{ marginTop: 4 }}>
                      <option value="">No column selected</option>
 {sheet.headers.map(header => <option key={header} value={header}>{header}</option>)}
                    </select>
                  </label>)}
                </div>}
                <details style={{ marginTop: 10 }}><summary style={{ fontSize: 12.5, color: "var(--ip-primary)", cursor: "pointer" }}>Preview first {sheet.preview.length} rows</summary>
                  <div className="table-wrap" style={{ marginTop: 8 }}><table><thead><tr>{sheet.headers.map(h => <th key={h}>{h}</th>)}</tr></thead>
                    <tbody>{sheet.preview.map((row, i) => <tr key={i}>{sheet.headers.map(h => <td key={h}>{row[h]}</td>)}</tr>)}</tbody>
                  </table></div>
                </details>
              </>}
            </div>;
 })}
          <button
 disabled={busy || selectedSheets.length === 0 || selectedSheets.some(name => !mapping[name]?.company_name)}
 onClick={() => void run(async () => {
 const selectedMappings = Object.fromEntries(selectedSheets.map(name => [name, mapping[name]]));
 const result = await request<Batch>(`/batches/${preview.id}/start`, jsonOptions("POST", { mapping: selectedMappings }));
 setBatch(result);
 setPreview(null);
 await refresh();
 })}
 style={{
 padding: "10px 20px",
 background: "var(--ip-success)",
 color: "var(--ip-on-success)",
 border: "none",
 borderRadius: 8,
 fontSize: 13.5,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 Import companies
          </button>
        </div>}

 {/* RECENT IMPORTS ACCORDION / LIST */}
        <div style={{ marginTop: 20 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
            <h3 style={{ fontSize: 14.5, fontWeight: 700, color: "var(--ip-ink)", margin: 0 }}>Recent Imports ({batches.length})</h3>
          </div>
 {batches.length === 0 ? (
            <p style={{ color: "var(--ip-muted)", fontSize: 13, margin: 0 }}>No spreadsheets imported yet.</p>
 ) : (
            <div className="list" style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
 {batches.map(item => (
                <button
 className="list-item"
 key={item.id}
 onClick={() => void run(async () => {
 if (item.status === "draft") {
 const result = await request<Preview>(`/batches/${item.id}/preview`);
 setPreview(result);
 setMapping(Object.fromEntries(result.sheets.map(sheet => [sheet.name, guessMapping(sheet.headers)])));
 setSelectedSheets(result.sheets.filter(sheet => sheet.headers.length > 0).map(sheet => sheet.name));
 setBatch(null);
 } else {
 setPreview(null);
 setBatch(await request<Batch>(`/batches/${item.id}`));
 }
 })}
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 8,
 padding: "7px 14px",
 background: "var(--ip-paper)",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 7,
 fontSize: 12.5,
 cursor: "pointer",
 }}
 >
                  <span style={{ fontWeight: 600, color: "var(--ip-ink)" }}>{item.filename}</span>
                  <span style={{ fontSize: 11, padding: "2px 6px", borderRadius: 4, background: item.status === "completed" ? "var(--ip-success-soft)" : "var(--ip-surface-2)", color: item.status === "completed" ? "var(--ip-success)" : "var(--ip-muted)" }}>
 {item.status}
                  </span>
                </button>
 ))}
            </div>
 )}
        </div>

 {batch && <div className="detail" style={{ marginTop: 16 }}>
          <h3 style={{ fontSize: 15, fontWeight: 700, color: "var(--ip-ink)" }}>Import: {batch.filename}</h3>
          <p style={{ fontSize: 13, color: "var(--ip-muted)" }}>Status: <strong style={{ color: "var(--ip-ink)" }}>{batch.status}</strong> {batch.status === "pending" && "(queued or processing)"}</p>
 {batch.error && <p className="error">{batch.error}</p>}
 {batch.status === "failed" && <button disabled={busy} onClick={() => void run(async () => {
 setBatch(await request<Batch>(`/batches/${batch.id}/retry`, { method: "POST" })); await refresh();
 })}>Retry import</button>}
 {batch.counts && <p style={{ fontSize: 13, color: "var(--ip-muted)" }}>{Object.entries(batch.counts).map(([key, value]) => `${key}: ${value}`).join(" · ")}</p>}
 {batch.status === "completed" && <a className="button-link" href="#companies" style={{ marginTop: 8 }}><UiIcon name="search" size={16} /> View imported companies</a>}
 {batch.rows?.filter(row => row.status !== "imported").map(row =>
            <details key={`${row.sheet_name}:${row.row_number}`} style={{ marginTop: 6 }}><summary style={{ fontSize: 12.5, color: "var(--ip-error)", cursor: "pointer" }}>{row.sheet_name} · Row {row.row_number}: {row.status} — {row.message}</summary>
              <pre style={{ fontSize: 11, background: "var(--ip-surface-2)", padding: 10, borderRadius: 6 }}>{JSON.stringify(row.original, null, 2)}</pre></details>)}
        </div>}
      </section>

      <section
 id="companies"
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 14,
 padding: "26px 28px",
 marginBottom: 32,
 boxShadow: "0 2px 6px rgba(15, 23, 42, 0.04)",
 }}
 >
        <div className="section-title" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 16, marginBottom: 20 }}>
          <div>
            <h2 style={{ fontSize: 22, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 6px 0" }}>
 Companies &amp; contacts
            </h2>
            <p style={{ fontSize: 13.5, color: "var(--ip-muted)", margin: 0, maxWidth: 680, lineHeight: 1.5 }}>
 Find a company, review its contacts or research, and reach out from your shared inbox.
            </p>
          </div>

          <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
            <Link
 href="/omnichannel"
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 padding: "8px 14px",
 background: "var(--ip-success-soft)",
 border: "1px solid var(--ip-success-soft)",
 color: "var(--ip-success)",
 borderRadius: 7,
 fontSize: 13,
 fontWeight: 650,
 textDecoration: "none",
 }}
 >
              <span><UiIcon name="chat" size={16} /></span>
              <span>Shared inbox</span>
            </Link>

            <button
 type="button"
 className="button-link"
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 8,
 fontSize: 13,
 padding: "8px 16px",
 cursor: "pointer",
 boxShadow: "0 2px 6px rgba(15, 23, 42, 0.08)",
 }}
 onClick={() => setShowBulkModal(true)}
 >
              <UiIcon name="mail" size={15} /> Start a bulk email
            </button>
          </div>
        </div>

        <BulkOutreachModal
 isOpen={showBulkModal}
 onClose={() => setShowBulkModal(false)}
 onSuccess={() => refresh()}
        />

 {/* Toolbar & Filter Bar */}
        <div className="company-toolbar" style={{ display: "flex", gap: 14, flexWrap: "wrap", alignItems: "center", marginBottom: 18 }}>
          <div className="report-search" style={{ flex: 1, minWidth: 260 }}>
            <UiIcon name="search" size={18} />
            <input
 type="search"
 aria-label="Search companies"
 value={leadQuery}
 onChange={event => { setLeadQuery(event.target.value); setLeadPage(0); }}
 placeholder="Search by company, website, industry or location…"
            />
          </div>

          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: "var(--ip-muted)", fontWeight: 600 }}>
 Filter:
            <select
 value={leadFilter}
 onChange={event => { setLeadFilter(event.target.value); setLeadPage(0); }}
 style={{ padding: "7px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13, color: "var(--ip-ink)" }}
 >
              <option value="all">All Accounts ({workspaceCounts.companies})</option>
              <option value="with-domain">With confirmed website</option>
              <option value="missing-domain">Missing website</option>
              <option value="missing-email">Missing Email</option>
            </select>
          </label>
        </div>

 {leads.length > 0 && (
          <p style={{ fontSize: 12.5, color: "var(--ip-muted)", margin: "0 0 14px 0", fontWeight: 600 }}>
 {visibleLeads.length} accounts on page {leadPage + 1}
          </p>
 )}

 {(leadPage > 0 || hasMoreLeads) && (
          <nav aria-label="Company pages" className="actions">
            <button type="button" disabled={leadPage === 0} onClick={() => setLeadPage(page => page - 1)}>Previous</button>
            <button type="button" disabled={!hasMoreLeads} onClick={() => setLeadPage(page => page + 1)}>Next</button>
          </nav>
 )}
 {/* HIGH-CONTRAST ACCOUNTS TABLE */}
 {leads.length === 0 ? (
          <div style={{ textAlign: "center", padding: "40px 20px", color: "var(--ip-muted)" }}>
            <div style={{ fontSize: 36, marginBottom: 10 }}><UiIcon name="companies" size={16} /></div>
            <strong style={{ fontSize: 16, color: "var(--ip-ink)", display: "block", marginBottom: 6 }}>
 {loaded ? "No companies yet." : "Loading companies…"}
            </strong>
            <p style={{ fontSize: 13.5, maxWidth: 480, margin: "0 auto 16px auto" }}>
 Upload a spreadsheet above to add companies.
            </p>
          </div>
 ) : (
          <div className="table-wrap" style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr style={{ borderBottom: "2px solid var(--ip-line)", textAlign: "left" }}>
                  <th style={{ padding: "10px 14px", fontSize: 12.5, fontWeight: 700, color: "var(--ip-ink)" }}>Company / Account</th>
                  <th style={{ padding: "10px 14px", fontSize: 12.5, fontWeight: 700, color: "var(--ip-ink)" }}>Industry &amp; Location</th>
                  <th style={{ padding: "10px 14px", fontSize: 12.5, fontWeight: 700, color: "var(--ip-ink)" }}>Annual Revenue</th>
                  <th style={{ padding: "10px 14px", fontSize: 12.5, fontWeight: 700, color: "var(--ip-ink)" }}>Status</th>
                  <th style={{ padding: "10px 14px", fontSize: 12.5, fontWeight: 700, color: "var(--ip-ink)", textAlign: "right" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
 {visibleLeads.map(item => {
 const extra = (item.extra || {}) as Record<string, any>;
 const isCustomer = item.lifecycle_stage === "customer" || extra.is_customer;
 return (
                    <tr
 key={item.id}
 style={{
 borderBottom: "1px solid var(--ip-surface-2)",
 transition: "background 0.15s ease",
 }}
 onMouseEnter={e => (e.currentTarget.style.backgroundColor = "var(--ip-paper)")}
 onMouseLeave={e => (e.currentTarget.style.backgroundColor = "transparent")}
 >
 {/* Company Name & Domain */}
                      <td style={{ padding: "12px 14px" }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                          <span
 className="company-avatar small"
 style={{
 width: 32,
 height: 32,
 borderRadius: 8,
 background: isCustomer ? "linear-gradient(135deg, var(--ip-success) 0%, var(--ip-success) 100%)" : "linear-gradient(135deg, var(--ip-primary) 0%, var(--ip-primary) 100%)",
 color: "var(--ip-on-primary)",
 display: "inline-flex",
 alignItems: "center",
 justifyContent: "center",
 fontSize: 12,
 fontWeight: 700,
 flexShrink: 0,
 }}
 >
 {item.company_name.slice(0, 2).toUpperCase()}
                          </span>
                          <div>
                            <Link
 href={`/leads/${encodeURIComponent(item.id)}`}
 style={{ fontWeight: 700, fontSize: 14, color: "var(--ip-ink)", textDecoration: "none" }}
 >
 {item.company_name}
                            </Link>
                            <div style={{ fontSize: 12, color: "var(--ip-muted)", marginTop: 2 }}>
 {item.domain ? (
                                <a
 href={`https://${item.domain}`}
 target="_blank"
 rel="noreferrer"
 style={{ color: "var(--ip-primary)", textDecoration: "none" }}
 >
 {item.domain}
                                </a>
 ) : (
                                <span style={{ color: "var(--ip-warning)" }}>Website needs confirmation</span>
 )}
                            </div>
                          </div>
                        </div>
                      </td>

 {/* Industry & Location */}
                      <td style={{ padding: "12px 14px" }}>
                        <div style={{ fontSize: 13, fontWeight: 600, color: "var(--ip-ink)" }}>
 {item.industry || "Enterprise"}
                        </div>
                        <div style={{ fontSize: 12, color: "var(--ip-muted)", marginTop: 2 }}>
 {item.location || "India"}
                        </div>
                      </td>

 {/* Revenue */}
                      <td style={{ padding: "12px 14px" }}>
                        <span style={{ fontSize: 13, fontWeight: 700, color: "var(--ip-ink)" }}>
 {item.revenue || "—"}
                        </span>
                      </td>

 {/* Verification Badges */}
                      <td style={{ padding: "12px 14px" }}>
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
 {isCustomer ? (
                            <span style={{ fontSize: 11, fontWeight: 700, padding: "2px 7px", borderRadius: 4, background: "var(--ip-success-soft)", color: "var(--ip-success)" }}>
 Customer
                            </span>
 ) : (
                            <span style={{ fontSize: 11, fontWeight: 700, padding: "2px 7px", borderRadius: 4, background: "var(--ip-primary-soft)", color: "var(--ip-primary)" }}>
 Prospect
                            </span>
 )}
 {item.domain && (
                            <span style={{ fontSize: 10.5, fontWeight: 700, padding: "2px 6px", borderRadius: 4, background: "var(--ip-success-soft)", color: "var(--ip-success)", border: "1px solid var(--ip-success-soft)" }}>
 ✓ Website
                            </span>
 )}
 {extra.verified_mca && (
                            <span style={{ fontSize: 10.5, fontWeight: 700, padding: "2px 6px", borderRadius: 4, background: "var(--ip-secondary-soft)", color: "var(--ip-info)", border: "1px solid var(--ip-line-strong)" }}>
 ✓ Registration checked
                            </span>
 )}
                        </div>
                      </td>

 {/* Quick Action Launchpad */}
                      <td style={{ padding: "12px 14px", textAlign: "right" }}>
                        <div style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                          <Link
 href={`/leads/${encodeURIComponent(item.id)}`}
 style={{
 fontSize: 12,
 fontWeight: 700,
 padding: "4px 10px",
 borderRadius: 6,
 background: "var(--ip-ink)",
 color: "var(--ip-on-primary)",
 textDecoration: "none",
 }}
 >
 Open profile →
                          </Link>

                          <Link
 href="/omnichannel"
 style={{
 fontSize: 12,
 fontWeight: 650,
 padding: "4px 8px",
 borderRadius: 6,
 background: "var(--ip-surface-2)",
 color: "var(--ip-ink)",
 border: "1px solid var(--ip-line-strong)",
 textDecoration: "none",
 }}
 aria-label="Open shared inbox"
 title="Open shared inbox"
 ><UiIcon name="chat" size={16} /></Link>

                          <a
 className="button-link secondary"
 href="#company-workbench"
 onClick={() => selectLead(item, "research")}
 style={{ fontSize: 12, padding: "4px 8px" }}
 title="Research company"
 aria-label={`Research ${item.company_name}`}
 >
                            <UiIcon name="spark" size={13} />
                          </a>

                          <button
 className="secondary"
 disabled={busy}
 onClick={() => {
 selectLead(item);
 workbenchElement.current?.scrollIntoView({ block: "start" });
 }}
 style={{ fontSize: 12, padding: "4px 8px" }}
 >
 Review
                          </button>
                        </div>
                      </td>
                    </tr>
 );
 })}
              </tbody>
            </table>
          </div>
 )}

 {leads.length > 0 && visibleLeads.length === 0 && (
          <div className="empty-state" style={{ textAlign: "center", padding: "30px 20px" }}>
            <UiIcon name="search" size={28} />
            <h3 style={{ fontSize: 16, color: "var(--ip-ink)", margin: "8px 0" }}>No matching companies found</h3>
            <p style={{ fontSize: 13, color: "var(--ip-muted)" }}>Try a different keyword or reset the filter.</p>
          </div>
 )}

        <div id="company-workbench" ref={workbenchElement}>
 {!lead && <div className="workbench-placeholder"><UiIcon name="companies" size={24} /><div><h3>Select a company to continue</h3><p>Choose Research or Review from the table. See the company’s website and contacts together.</p></div></div>}
 {lead && <div className="detail company-workbench">
          <h3>{lead.company_name}</h3>
          <a href={`/leads/${encodeURIComponent(lead.id)}`}>Open customer profile</a>
          <div className="actions"><button className={workbench === "research" ? "" : "secondary"} aria-pressed={workbench === "research"} onClick={() => setWorkbench("research")}><UiIcon name="spark" size={16} /> Company research</button>
            <button className={workbench === "contacts" ? "" : "secondary"} aria-pressed={workbench === "contacts"} onClick={() => setWorkbench("contacts")}><UiIcon name="companies" size={16} /> Website & contacts</button>
            <a className="button-link secondary" href={`/leads/${encodeURIComponent(lead.id)}#outreach`}><UiIcon name="mail" size={16} /> Write an email</a></div>
 {workbench === "research" ? <IntelligenceWorkspace key={lead.id} lead={{ id: lead.id, company_name: lead.company_name, domain: lead.domain }} /> : <>
          <p><strong>Remarks:</strong> {lead.remarks || "—"}<br /><strong>Key person:</strong> {lead.key_person_info || "—"}</p>
          <p><strong>Industry:</strong> {lead.industry || "—"} · <strong>Designation:</strong> {lead.designation || "—"} · <strong>Location:</strong> {lead.location || "—"}</p>
 {Object.keys(lead.extra).length > 0 && <details><summary>Additional imported fields</summary>
            <pre>{JSON.stringify(lead.extra, null, 2)}</pre></details>}
          <label>Company website <input value={domain} placeholder="example.com" onChange={event => setDomain(event.target.value)} /></label>
          <p>Confirm the company website before looking for contacts. Check that each person still works there.</p>
          <div className="actions"><button className="secondary" disabled={busy || !domain.trim()} onClick={() => void run(async () => {
 const updated = await request<Lead>(`/leads/${lead.id}/domain`, jsonOptions("PUT", { domain }));
 setLead(updated); setDomain(updated.domain || ""); setCandidates([]); setConfirmedCandidates([]); setSearched(false);
 await refresh();
 setMessage("Company website saved. You can now research the company or look for contacts.");
 })}>Save website</button><button disabled={busy || !domain} onClick={() => void run(async () => {
 const updated = await request<Lead>(`/leads/${lead.id}/domain`, jsonOptions("PUT", { domain }));
 setLead(updated); setCandidates([]); setConfirmedCandidates([]); setSearched(false);
 setCandidates(await request<Candidate[]>(`/leads/${lead.id}/apollo/search`, { method: "POST" }));
 setSearched(true);
 await refresh();
 })}>Search Apollo</button></div>
          <p className="field-help">Search results may show a partial name. Check where the person works before saving them. Looking up an email address may use an Apollo credit.</p>
 {searched && candidates.length === 0 && <p>No matching contacts found.</p>}
          <div className="list">{candidates.map(person => <div className="candidate" key={person.id}>
            <span><strong>{person.name || "Name unavailable"}</strong><br />{person.title || "Title unavailable"} · {person.organization || "Company unavailable"}
              <br /><small>Company website: {person.organization_domain || "not provided"} · {person.organization_matches ? "website matches" : "check where this person works"}</small>
 {person.seniority && <><br /><small>{person.seniority}{person.department ? ` · ${person.department}` : ""}</small></>}
 {person.linkedin_url && <><br /><a href={person.linkedin_url} target="_blank" rel="noreferrer">LinkedIn profile</a></>}
 {person.has_email === true && <><br /><small>Apollo indicates a business email may be available</small></>}
 {!person.organization_matches && <label className="candidate-confirmation"><input type="checkbox"
 checked={confirmedCandidates.includes(person.id)} onChange={event => setConfirmedCandidates(current =>
 event.target.checked ? [...current, person.id] : current.filter(id => id !== person.id))} />
                <span>I checked that this person currently works at {lead.company_name}.</span></label>}</span>
            <button disabled={busy || (!person.organization_matches && !confirmedCandidates.includes(person.id))} onClick={() => {
 void run(async () => {
 await request(`/leads/${lead.id}/apollo/enrich`, jsonOptions("POST", {
 apollo_id: person.id, organization_confirmed: !person.organization_matches,
 }));
 setContacts(await request<Contact[]>(`/leads/${lead.id}/contacts`));
 setMessage("Contact saved. You can now view and edit contacts below.");
 });
 }}>Save contact & look up email</button>
          </div>)}</div>
          <h3>Selected contacts</h3>
          <div className="detail"><h4>Add a contact manually</h4>
            <div className="grid">
              <label>Name<input value={manualName} onChange={event => setManualName(event.target.value)} /></label>
              <label>Designation<input value={manualTitle} onChange={event => setManualTitle(event.target.value)} /></label>
              <label>Business email<input type="email" value={manualEmail} onChange={event => setManualEmail(event.target.value)} /></label>
            </div>
            <button disabled={busy || !manualName.trim()} onClick={() => void run(async () => {
 await request(`/leads/${lead.id}/contacts`, jsonOptions("POST", {
 name: manualName, title: manualTitle || null, email: manualEmail || null,
 }));
 setContacts(await request<Contact[]>(`/leads/${lead.id}/contacts`));
 setManualName(""); setManualTitle(""); setManualEmail("");
 })}>Add contact</button>
          </div>
 {contacts.length === 0 ? <p>No contacts yet. Search Apollo or add a contact manually.</p> :
 contacts.map(contact => <div className="detail" key={contact.id}>
              <strong>{contact.name || "Name unavailable"}</strong>{contact.is_key_decision_maker && " · Decision maker"}
              <p>{contact.title || "—"} · {contact.email || "Business email unavailable"}</p>
              <small>{contact.source} · {contact.verification_status} · {new Date(contact.retrieved_at).toLocaleString()}</small>
              <div className="actions">
                <button disabled={busy} onClick={() => void run(async () => {
 const updatedEmail = window.prompt("Update business email", contact.email || "");
 if (updatedEmail === null) return;
 await request(`/leads/${lead.id}/contacts/${contact.id}`, jsonOptions("PUT", { email: updatedEmail.trim() || null }));
 setContacts(await request<Contact[]>(`/leads/${lead.id}/contacts`));
 })}>Edit email</button>
                <button disabled={busy} onClick={() => void run(async () => {
 const title = window.prompt("Update designation", contact.title || "");
 if (title === null) return;
 await request(`/leads/${lead.id}/contacts/${contact.id}`, jsonOptions("PUT", { title: title || null }));
 setContacts(await request<Contact[]>(`/leads/${lead.id}/contacts`));
 })}>Edit designation</button>
                <button disabled={busy} onClick={() => void run(async () => {
 await request(`/leads/${lead.id}/contacts/${contact.id}`, {
 method: "DELETE",
 });
 setContacts(await request<Contact[]>(`/leads/${lead.id}/contacts`));
 })}>Remove contact</button>
              </div>
            </div>)}
        </>}
        </div>}
        </div>
      </section>
    </main>
 );
}
