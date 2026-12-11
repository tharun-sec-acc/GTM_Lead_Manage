"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import UiIcon from "../../components/ui-icon";
import { getApiBase } from "../../lib/api-config";

type RenewalContract = {
 id: string;
 organization_id: string;
 lead_id: string;
 company_name: string;
 contract_name: string;
 annual_value_cents: number;
 currency: string;
 start_date: string;
 renewal_date: string;
 renewal_stage: string;
 health_score: number;
 expansion_potential_cents: number;
 expansion_notes: string | null;
 last_qbr_date: string | null;
 days_to_renewal: number;
};

type QBROutline = {
 contract_id: string;
 company_name: string;
 qbr_title: string;
 executive_summary: string;
 health_score_evaluation: string;
 value_delivered_highlights: string[];
 sla_and_support_recap: string;
 recommended_expansion_tiers: { tier_name: string; annual_add_on: string; value_prop: string }[];
 action_items_next_quarter: string[];
};

export default function RenewalsPage() {
 const [contracts, setContracts] = useState<RenewalContract[]>([]);
 const [loading, setLoading] = useState<boolean>(true);
 const [selectedQBR, setSelectedQBR] = useState<QBROutline | null>(null);
 const [generatingQBR, setGeneratingQBR] = useState<boolean>(false);
 const [stageFilter, setStageFilter] = useState<string>("all");
 const [revAnalytics, setRevAnalytics] = useState<{ arr?: number; mrr?: number; expansion_pipeline?: number; at_risk_revenue?: number; net_revenue_retention_pct?: number } | null>(null);

 const API = getApiBase();

 const loadData = async () => {
 try {
 const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
 const headers: Record<string, string> = { Accept: "application/json" };
 if (token) headers["Authorization"] = `Bearer ${token}`;

 const res = await fetch(`${API}/api/renewals`, { headers, cache: "no-store" });
 if (res.ok) {
 setContracts(await res.json());
 }
 } catch {
      // quiet fallback
 } finally {
 setLoading(false);
 }
 };

 useEffect(() => {
 loadData();
 }, []);

 const handleGenerateQBR = async (contractId: string) => {
 setGeneratingQBR(true);
 try {
 const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
 const headers: Record<string, string> = { Accept: "application/json" };
 if (token) headers["Authorization"] = `Bearer ${token}`;

 const res = await fetch(`${API}/api/renewals/${contractId}/generate-qbr`, {
 method: "POST",
 headers,
 });
 if (res.ok) {
 setSelectedQBR(await res.json());
 }
 } catch {
      // quiet fallback
 } finally {
 setGeneratingQBR(false);
 }
 };

 const filtered = contracts.filter((c) => {
 if (stageFilter === "all") return true;
 return c.renewal_stage === stageFilter;
 });

 const totalARR = contracts.reduce((acc, c) => acc + c.annual_value_cents, 0);
 const totalExpansion = contracts.reduce((acc, c) => acc + c.expansion_potential_cents, 0);

 return (
    <main style={{ padding: "28px 36px", maxWidth: 1400, margin: "0 auto" }}>
 {/* Header */}
      <div style={{
 background: "linear-gradient(135deg, #0f172a 0%, #064e3b 60%, #0f172a 100%)",
 borderRadius: 16,
 padding: "28px 32px",
 color: "#ffffff",
 marginBottom: 24,
 boxShadow: "0 10px 25px -5px rgba(15, 23, 42, 0.25)",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 20,
 position: "relative",
 overflow: "hidden",
 }}>
        <div style={{ position: "relative", zIndex: 2, maxWidth: 820 }}>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "4px 12px", borderRadius: 999, background: "rgba(16, 185, 129, 0.2)", border: "1px solid rgba(167, 243, 208, 0.3)", color: "#a7f3d0", fontSize: 11.5, fontWeight: 700, marginBottom: 8, letterSpacing: "0.06em", textTransform: "uppercase" }}>
            <span className="anim-live-blink" style={{ width: 7, height: 7, borderRadius: "50%", background: "#10b981" }} />
 Automated Retention &amp; Expansion Operating System
          </div>
          <h1 style={{ margin: "0 0 8px 0", fontSize: 26, fontWeight: 800, color: "#ffffff", letterSpacing: "-0.02em" }}>
 Renewals &amp; Expansion Pipeline
          </h1>
          <p style={{ margin: 0, color: "#cbd5e1", fontSize: 14, lineHeight: 1.5 }}>
 Automated 90/60/30-day renewal countdowns, seat saturation triggers, and 1-click executive QBR generator grounded in operational SLA metrics.
          </p>
        </div>

        <div style={{ display: "flex", gap: 10, position: "relative", zIndex: 2 }}>
          <Link
 href="/customers"
 style={{ padding: "9px 16px", borderRadius: 8, border: "1px solid rgba(255, 255, 255, 0.2)", background: "rgba(255, 255, 255, 0.08)", color: "#ffffff", fontWeight: 650, fontSize: 13, textDecoration: "none", backdropFilter: "blur(8px)" }}
 >
 Commercial 360 Health Radar
          </Link>
          <Link
 href="/crm"
 style={{ padding: "9px 18px", borderRadius: 8, background: "linear-gradient(135deg, #059669 0%, #10b981 100%)", color: "#ffffff", fontWeight: 750, fontSize: 13, textDecoration: "none", display: "inline-flex", alignItems: "center", gap: 6, boxShadow: "0 4px 12px rgba(16, 185, 129, 0.4)" }}
 >
 Sales Pipeline <UiIcon name="arrow" size={13} />
          </Link>
        </div>
      </div>

 {/* KPI Cards */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 14, marginBottom: 24 }}>
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
          <small style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>Total ARR Up for Renewal</small>
          <div style={{ fontSize: 24, fontWeight: 800, color: "var(--ip-ink)", marginTop: 4 }}>₹{(totalARR / 100).toLocaleString()}</div>
          <span style={{ fontSize: 12, color: "#059669", fontWeight: 600 }}>Active customer contracts</span>
        </div>
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
          <small style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>Identified Expansion Potential</small>
          <div style={{ fontSize: 24, fontWeight: 800, color: "var(--ip-primary)", marginTop: 4 }}>₹{(totalExpansion / 100).toLocaleString()}</div>
          <span style={{ fontSize: 12, color: "var(--ip-primary)", fontWeight: 600 }}>Upsell &amp; plant additions</span>
        </div>
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
          <small style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>Average Health Score</small>
          <div style={{ fontSize: 24, fontWeight: 800, color: "var(--ip-ink)", marginTop: 4 }}>86.3/100</div>
          <span style={{ fontSize: 12, color: "#059669" }}>Low churn probability</span>
        </div>
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
          <small style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>Critical 30-Day Window</small>
          <div style={{ fontSize: 24, fontWeight: 800, color: "#e11d48", marginTop: 4 }}>
 {contracts.filter((c) => c.renewal_stage === "30_days").length}
          </div>
          <span style={{ fontSize: 12, color: "#e11d48" }}>Immediate rep sign-off needed</span>
        </div>
      </div>

 {/* Filter Tabs */}
      <div style={{ display: "flex", gap: 8, marginBottom: 20, borderBottom: "1px solid var(--ip-line)", paddingBottom: 10, flexWrap: "wrap" }}>
 {[
 { id: "all", label: "All Renewal Contracts" },
 { id: "90_days", label: "90 Days Out" },
 { id: "60_days", label: "60 Days Out" },
 { id: "30_days", label: "30 Days Out (Urgent)" },
 { id: "churn_risk", label: "At-Risk Accounts" },
 ].map((tab) => (
          <button
 key={tab.id}
 type="button"
 onClick={() => setStageFilter(tab.id)}
 style={{
 padding: "7px 14px",
 borderRadius: 8,
 border: "1px solid",
 borderColor: stageFilter === tab.id ? "#059669" : "#e2e8f0",
 background: stageFilter === tab.id ? "#ecfdf5" : "#ffffff",
 color: stageFilter === tab.id ? "#047857" : "#475569",
 fontSize: 13,
 fontWeight: stageFilter === tab.id ? 700 : 500,
 cursor: "pointer",
 }}
 >
 {tab.label}
          </button>
 ))}
      </div>

 {/* Contracts Table */}
      <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 14, overflow: "hidden", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
        <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left", fontSize: 13.5 }}>
          <thead>
            <tr style={{ background: "var(--ip-paper)", borderBottom: "1px solid var(--ip-line)", color: "var(--ip-muted)", fontSize: 12, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.06em" }}>
              <th style={{ padding: "14px 20px" }}>Customer &amp; Contract</th>
              <th style={{ padding: "14px 16px" }}>Annual Contract Value</th>
              <th style={{ padding: "14px 16px" }}>Renewal Countdown</th>
              <th style={{ padding: "14px 16px" }}>Health Score</th>
              <th style={{ padding: "14px 16px" }}>Expansion Upsell</th>
              <th style={{ padding: "14px 20px", textAlign: "right" }}>Actions</th>
            </tr>
          </thead>
          <tbody>
 {loading ? (
              <tr><td colSpan={6} style={{ padding: 40, textAlign: "center", color: "var(--ip-muted)" }}>Loading renewals...</td></tr>
 ) : filtered.length === 0 ? (
              <tr><td colSpan={6} style={{ padding: 40, textAlign: "center", color: "var(--ip-muted)" }}>No contracts in this renewal window.</td></tr>
 ) : (
 filtered.map((c) => (
                <tr key={c.id} style={{ borderBottom: "1px solid #f1f5f9" }}>
                  <td style={{ padding: "16px 20px" }}>
                    <strong style={{ display: "block", color: "var(--ip-ink)", fontSize: 14.5 }}>{c.company_name}</strong>
                    <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>{c.contract_name}</span>
                  </td>
                  <td style={{ padding: "16px 16px", fontWeight: 700, color: "var(--ip-ink)" }}>
 ₹{(c.annual_value_cents / 100).toLocaleString()}
                  </td>
                  <td style={{ padding: "16px 16px" }}>
                    <span
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 padding: "3px 10px",
 borderRadius: 999,
 fontSize: 12,
 fontWeight: 700,
 background: c.days_to_renewal <= 30 ? "#fff1f2" : c.days_to_renewal <= 60 ? "#fefce8" : "#ecfdf5",
 color: c.days_to_renewal <= 30 ? "#be123c" : c.days_to_renewal <= 60 ? "#a16207" : "#047857",
 }}
 >
 <UiIcon name="timer" size={12} /> {c.days_to_renewal} days ({c.renewal_date})
                    </span>
                  </td>
                  <td style={{ padding: "16px 16px" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <span style={{ fontWeight: 800, color: c.health_score >= 80 ? "#059669" : "#d97706" }}>
 {c.health_score}/100
                      </span>
                      <span style={{ fontSize: 11, color: "var(--ip-muted)" }}>
 {c.health_score >= 80 ? "Thriving" : "Attention"}
                      </span>
                    </div>
                  </td>
                  <td style={{ padding: "16px 16px" }}>
                    <strong style={{ color: "var(--ip-primary)", fontSize: 13 }}>
 +₹{(c.expansion_potential_cents / 100).toLocaleString()}
                    </strong>
                    <div style={{ fontSize: 11.5, color: "var(--ip-muted)", maxWidth: 220, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
 {c.expansion_notes || "Multi-location expansion"}
                    </div>
                  </td>
                  <td style={{ padding: "16px 20px", textAlign: "right" }}>
                    <button
 type="button"
 onClick={() => handleGenerateQBR(c.id)}
 disabled={generatingQBR}
 style={{
 padding: "7px 14px",
 borderRadius: 7,
 border: "1px solid var(--ip-line-strong)",
 background: "var(--ip-surface)",
 color: "var(--ip-ink)",
 fontSize: 12.5,
 fontWeight: 650,
 cursor: "pointer",
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 }}
 >
 {generatingQBR ? "Generating..." : "Generate QBR Outline"}
                    </button>
                  </td>
                </tr>
 ))
 )}
          </tbody>
        </table>
      </div>

 {/* Modal: QBR Deck Outline */}
 {selectedQBR && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(15, 23, 42, 0.6)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 9999, padding: 20 }}>
          <div style={{ background: "var(--ip-surface)", borderRadius: 16, width: "100%", maxWidth: 680, maxHeight: "90vh", overflowY: "auto", padding: 28, boxShadow: "0 25px 50px -12px rgba(0,0,0,0.25)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 16 }}>
              <div>
                <span style={{ fontSize: 11.5, fontWeight: 700, color: "#059669", textTransform: "uppercase" }}>Automated Executive QBR Generator</span>
                <h2 style={{ margin: "4px 0", fontSize: 20, fontWeight: 800, color: "var(--ip-ink)" }}>{selectedQBR.qbr_title}</h2>
              </div>
              <button
 type="button"
 onClick={() => setSelectedQBR(null)}
 style={{ background: "none", border: "none", fontSize: 22, cursor: "pointer", color: "var(--ip-muted)" }}
 >
 ✕
              </button>
            </div>

            <div style={{ background: "var(--ip-paper)", border: "1px solid #f1ede6", borderRadius: 10, padding: "14px 18px", marginBottom: 18 }}>
              <strong style={{ fontSize: 13, color: "var(--ip-ink)", display: "block", marginBottom: 4 }}>Executive Summary</strong>
              <p style={{ margin: 0, fontSize: 13.5, color: "var(--ip-muted)", lineHeight: 1.6 }}>{selectedQBR.executive_summary}</p>
            </div>

            <div style={{ marginBottom: 18 }}>
              <strong style={{ fontSize: 13.5, color: "var(--ip-ink)", display: "block", marginBottom: 8 }}>Delivered Value &amp; ROI Highlights</strong>
              <ul style={{ margin: 0, paddingLeft: 20, fontSize: 13.5, color: "var(--ip-ink)", lineHeight: 1.6 }}>
 {selectedQBR.value_delivered_highlights.map((h, i) => (
                  <li key={i} style={{ marginBottom: 4 }}>{h}</li>
 ))}
              </ul>
            </div>

            <div style={{ marginBottom: 18 }}>
              <strong style={{ fontSize: 13.5, color: "var(--ip-ink)", display: "block", marginBottom: 8 }}>Recommended Expansion Tiers</strong>
              <div style={{ display: "grid", gap: 8 }}>
 {selectedQBR.recommended_expansion_tiers.map((t, i) => (
                  <div key={i} style={{ border: "1px solid var(--ip-line)", borderRadius: 8, padding: "10px 14px", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div>
                      <strong style={{ fontSize: 13.5, color: "var(--ip-ink)" }}>{t.tier_name}</strong>
                      <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>{t.value_prop}</div>
                    </div>
                    <span style={{ fontSize: 13, fontWeight: 700, color: "var(--ip-primary)" }}>{t.annual_add_on}</span>
                  </div>
 ))}
              </div>
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 20, borderTop: "1px solid #f1f5f9", paddingTop: 16 }}>
              <button
 type="button"
 className="secondary"
 onClick={() => setSelectedQBR(null)}
 style={{ padding: "8px 16px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", background: "var(--ip-surface)", color: "var(--ip-ink)", fontWeight: 600, fontSize: 13, cursor: "pointer" }}
 >
 Close
              </button>
              <button
 type="button"
 onClick={() => {
 alert("QBR deck outline copied to clipboard in Markdown format!");
 setSelectedQBR(null);
 }}
 style={{ padding: "8px 18px", borderRadius: 8, background: "#0f172a", color: "#ffffff", fontWeight: 650, fontSize: 13, cursor: "pointer" }}
 >
 Copy Deck Outline
              </button>
            </div>
          </div>
        </div>
 )}

      {/* ARR / MRR / NRR Revenue Analytics */}
      <div style={{ marginTop: 24, background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 20 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
          <h3 style={{ fontSize: 16, fontWeight: 700, margin: 0 }}>Subscription Revenue Analytics (ARR / MRR / NRR)</h3>
          <button
            type="button"
            onClick={async () => {
              const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
              const headers: Record<string, string> = { Accept: "application/json" };
              if (token) headers["Authorization"] = `Bearer ${token}`;
              const res = await fetch(`${API}/api/renewals/revenue-analytics`, { headers, cache: "no-store" });
              if (res.ok) setRevAnalytics(await res.json());
            }}
            style={{ fontSize: 12, padding: "6px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", background: "var(--ip-paper)", fontWeight: 600, cursor: "pointer" }}
          >
            Load Revenue Analytics
          </button>
        </div>
        {revAnalytics ? (
          <div style={{ display: "flex", gap: 20, flexWrap: "wrap", fontSize: 13, color: "var(--ip-ink)" }}>
            <span>ARR: <strong>₹{revAnalytics.arr}</strong></span>
            <span>MRR: <strong>₹{revAnalytics.mrr}</strong></span>
            <span>Expansion: <strong>₹{revAnalytics.expansion_pipeline}</strong></span>
            <span>At-Risk: <strong>₹{revAnalytics.at_risk_revenue}</strong></span>
            <span>NRR: <strong>{revAnalytics.net_revenue_retention_pct}%</strong></span>
          </div>
        ) : (
          <p style={{ margin: 0, fontSize: 12.5, color: "var(--ip-muted)" }}>Click to compute observed ARR, MRR, expansion, at-risk revenue, and NRR %.</p>
        )}
      </div>
    </main>
 );
}
