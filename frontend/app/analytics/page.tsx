"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";
import UiIcon from "../../components/ui-icon";

const API_BASE = getApiBase();

interface AnalyticsData {
 kpis: {
 mrr: number;
 arr: number;
 pipeline_value: number;
 weighted_pipeline: number;
 won_revenue: number;
 open_deals_count: number;
 active_customers_count: number;
 open_tickets_count: number;
 total_calls_count: number;
 average_health_score: number;
 };
 sales_funnel: {
 stage_name: string;
 deal_count: number;
 total_value: number;
 }[];
 lead_sources: {
 source: string;
 lead_count: number;
 won_value: number;
 }[];
 health_distribution: Record<string, number>;
}

export default function AnalyticsPage() {
  const { token, organization } = useAuth();
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [decisionIntel, setDecisionIntel] = useState<any | null>(null);
  const [executingId, setExecutingId] = useState<string | null>(null);
  const [executedIds, setExecutedIds] = useState<Record<string, boolean>>({});
  const [loading, setLoading] = useState<boolean>(true);

  const headers = {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };

  useEffect(() => {
    const load = async () => {
      try {
        const [res, resIntel] = await Promise.all([
          fetch(`${API_BASE}/analytics/overview`, { headers, credentials: "include" }),
          fetch(`${API_BASE}/analytics/decision-intelligence`, { headers, credentials: "include" }),
        ]);
        if (res.ok) {
          setData(await res.json());
        }
        if (resIntel.ok) {
          setDecisionIntel(await resIntel.json());
        }
      } catch {
        // quiet fail
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const handleApproveAndExecute = async (rec: any) => {
    setExecutingId(rec.id);
    try {
      const res = await fetch(`${API_BASE}/analytics/decision-intelligence/execute`, {
        method: "POST",
        headers,
        credentials: "include",
        body: JSON.stringify(rec.action_payload),
      });
      if (res.ok) {
        setExecutedIds((prev) => ({ ...prev, [rec.id]: true }));
      }
    } catch {
      // quiet fail
    } finally {
      setExecutingId(null);
    }
  };

 if (loading) {
 return (
      <div style={{ padding: "80px 32px", textAlign: "center", color: "var(--ip-muted)" }}>
        <div className="loading-ring" style={{ width: 36, height: 36, marginBottom: 16 }} />
        <div style={{ fontSize: 15, fontWeight: 600, color: "var(--ip-ink)" }}>Loading Executive Revenue Intelligence...</div>
        <p style={{ fontSize: 13, color: "var(--ip-muted)", marginTop: 4 }}>Aggregating CRM deals, attribution channels and SLA metrics</p>
      </div>
 );
 }

 if (!data) {
   return (
     <section className="ip-recovery" role="alert">
       <h1 className="workspace-title">Analytics unavailable</h1>
       <p>Revenue analytics couldn?t be loaded. Refresh the page to try again.</p>
     </section>
   );
 }

 const k = data.kpis;
 const displaySources = data.lead_sources;
 const totalAttributed = displaySources.reduce((total, source) => total + source.won_value, 0);
 const funnelValue = data.sales_funnel.reduce((total, stage) => total + stage.total_value, 0);
 const health = [
   { label: "Healthy", count: data.health_distribution.healthy ?? 0, tone: "success" },
   { label: "At risk", count: data.health_distribution.at_risk ?? 0, tone: "warning" },
   { label: "Critical", count: data.health_distribution.critical ?? 0, tone: "error" },
 ];
 const ratedAccounts = health.reduce((total, item) => total + item.count, 0);
 const chartColors = ["var(--ip-chart-1)", "var(--ip-chart-2)", "var(--ip-chart-3)", "var(--ip-chart-4)"];

 return (
    <div style={{ maxWidth: 1280, margin: "0 auto", padding: "28px 24px 64px" }}>
 {/* Top Eyebrow & Page Header */}
      <div
 style={{
 display: "flex",
 justifyContent: "space-between",
 alignItems: "flex-start",
 flexWrap: "wrap",
 gap: 16,
 marginBottom: 28,
 }}
 >
        <div>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 6, marginBottom: 6 }}>
            <span
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 padding: "3px 10px",
 borderRadius: 999,
 background: "var(--ip-primary-soft)",
 border: "1px solid var(--ip-line-strong)",
 color: "var(--ip-primary)",
 fontSize: 11,
 fontWeight: 700,
 letterSpacing: "0.06em",
 textTransform: "uppercase",
 }}
 >
              The Observatory
            </span>
          </div>
          <h1 className="workspace-title" style={{ fontSize: 30, margin: "4px 0 6px 0", color: "var(--ip-ink)", letterSpacing: "-0.025em" }}>
 Revenue Operations &amp; Attribution
          </h1>
          <p style={{ margin: 0, fontSize: 14, color: "var(--ip-muted)", maxWidth: 640, lineHeight: 1.5 }}>
 Consolidated revenue analytics across Sales CRM, Bedrock Outreach attribution, support tickets, and recurring subscriptions for{" "}
            <strong style={{ color: "var(--ip-ink)" }}>{organization?.name || "Default Organization"}</strong>.
          </p>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <Link
 href="/analytics/communications"
 className="secondary"
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 padding: "8px 14px",
 fontSize: 13,
 fontWeight: 600,
 textDecoration: "none",
 }}
 >
            <UiIcon name="chart" size={15} /> Communications
          </Link>
          <Link
 href="/crm"
 className="secondary"
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 padding: "8px 14px",
 fontSize: 13,
 fontWeight: 600,
 textDecoration: "none",
 }}
 >
            <UiIcon name="target" size={15} /> CRM Pipeline
          </Link>
        </div>
      </div>

      <div className="observatory-metrics">
 {/* Card 1: MRR */}
        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 12 }}>
            <span style={{ fontSize: 11.5, fontWeight: 700, letterSpacing: "0.06em", color: "var(--ip-muted)", textTransform: "uppercase" }}>
 Monthly Recurring (MRR)
            </span>
            <span
 style={{
 width: 34,
 height: 34,
 borderRadius: 10,
 background: "var(--ip-success-soft)",
 color: "var(--ip-success)",
 display: "grid",
 placeItems: "center",
 }}
 >
              <UiIcon name="bolt" size={17} />
            </span>
          </div>
          <div style={{ fontSize: 30, fontWeight: 800, color: "var(--ip-ink)", letterSpacing: "-0.03em", lineHeight: 1.1 }}>
 ${k.mrr.toLocaleString()}
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 10 }}>
            <span
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 4,
 fontSize: 11.5,
 fontWeight: 700,
 color: "var(--ip-success)",
 background: "var(--ip-success-soft)",
 padding: "2px 8px",
 borderRadius: 999,
 }}
 >
 ↑ ARR: ${k.arr.toLocaleString()}
            </span>
            <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>annualized run-rate</span>
          </div>
        </div>

 {/* Card 2: Weighted Pipeline */}
        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 12 }}>
            <span style={{ fontSize: 11.5, fontWeight: 700, letterSpacing: "0.06em", color: "var(--ip-muted)", textTransform: "uppercase" }}>
 Weighted Forecast
            </span>
            <span
 style={{
 width: 34,
 height: 34,
 borderRadius: 10,
 background: "var(--ip-primary-soft)",
 color: "var(--ip-primary)",
 display: "grid",
 placeItems: "center",
 }}
 >
              <UiIcon name="target" size={17} />
            </span>
          </div>
          <div style={{ fontSize: 30, fontWeight: 800, color: "var(--ip-primary)", letterSpacing: "-0.03em", lineHeight: 1.1 }}>
 ${k.weighted_pipeline.toLocaleString()}
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 10 }}>
            <span
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 4,
 fontSize: 11.5,
 fontWeight: 700,
 color: "var(--ip-primary)",
 background: "var(--ip-primary-soft)",
 padding: "2px 8px",
 borderRadius: 999,
 }}
 >
 ${k.pipeline_value.toLocaleString()} unweighted
            </span>
            <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>({k.open_deals_count} open deals)</span>
          </div>
        </div>

 {/* Card 3: Won Revenue */}
        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 12 }}>
            <span style={{ fontSize: 11.5, fontWeight: 700, letterSpacing: "0.06em", color: "var(--ip-muted)", textTransform: "uppercase" }}>
 Won Revenue
            </span>
            <span
 style={{
 width: 34,
 height: 34,
 borderRadius: 10,
 background: "var(--ip-success-soft)",
 color: "var(--ip-success)",
 display: "grid",
 placeItems: "center",
 }}
 >
              <UiIcon name="checkCircle" size={17} />
            </span>
          </div>
          <div style={{ fontSize: 30, fontWeight: 800, color: "var(--ip-success)", letterSpacing: "-0.03em", lineHeight: 1.1 }}>
 ${k.won_revenue.toLocaleString()}
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 10 }}>
            <span
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 4,
 fontSize: 11.5,
 fontWeight: 700,
 color: "var(--ip-success)",
 background: "var(--ip-success-soft)",
 padding: "2px 8px",
 borderRadius: 999,
 }}
 >
 {k.active_customers_count} Active Accounts
            </span>
            <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>signed contracts</span>
          </div>
        </div>

 {/* Card 4: Health & Support */}
        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 12 }}>
            <span style={{ fontSize: 11.5, fontWeight: 700, letterSpacing: "0.06em", color: "var(--ip-muted)", textTransform: "uppercase" }}>
 Customer Health Radar
            </span>
            <span
 style={{
 width: 34,
 height: 34,
 borderRadius: 10,
 background: "var(--ip-success-soft)",
 color: "var(--ip-success)",
 display: "grid",
 placeItems: "center",
 }}
 >
              <UiIcon name="shield" size={17} />
            </span>
          </div>
          <div style={{ fontSize: 30, fontWeight: 800, color: "var(--ip-ink)", letterSpacing: "-0.03em", lineHeight: 1.1 }}>
            {ratedAccounts > 0 ? (
              <>
                {k.average_health_score}
                <span style={{ fontSize: 16, fontWeight: 500, color: "var(--ip-muted)" }}> / 100</span>
              </>
            ) : <span style={{ fontSize: 15, color: "var(--ip-muted)" }}>No scores recorded</span>}
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 10 }}>
            <span
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 4,
 fontSize: 11.5,
 fontWeight: 700,
 color: k.open_tickets_count > 0 ? "var(--ip-warning)" : "var(--ip-success)",
 background: k.open_tickets_count > 0 ? "var(--ip-warning-soft)" : "var(--ip-success-soft)",
 padding: "2px 8px",
 borderRadius: 999,
 }}
 >
 {k.open_tickets_count} Support Tickets Open
            </span>
          </div>
        </div>
      </div>

 {/* Two-Column Analytics Layout: Pipeline Funnel + Channel Attribution */}
      <div
 style={{
 display: "grid",
 gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 410px), 1fr))",
 gap: 20,
 marginBottom: 28,
 }}
 >
 {/* Left Card: Sales Pipeline Funnel */}
        <div
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 14,
 padding: "24px 26px",
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.03)",
 }}
 >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
            <div>
              <h2 style={{ fontSize: 16, fontWeight: 700, margin: 0, color: "var(--ip-ink)" }}>Sales Pipeline Funnel</h2>
              <p style={{ margin: "2px 0 0", fontSize: 13, color: "var(--ip-muted)" }}>Deal progression across qualification stages</p>
            </div>
            <span
 style={{
 fontSize: 12,
 fontWeight: 700,
 color: "var(--ip-primary)",
 background: "var(--ip-primary-soft)",
 padding: "4px 10px",
 borderRadius: 8,
 }}
 >
 {data.sales_funnel.reduce((acc, curr) => acc + curr.deal_count, 0)} Total Deals
            </span>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
 {data.sales_funnel.length === 0 && <p>No pipeline stages to report.</p>}
 {data.sales_funnel.map((f, idx) => {
 const pct = funnelValue > 0 ? (f.total_value / funnelValue) * 100 : 0;
 return (
                <div key={idx} style={{ padding: "10px 14px", background: "var(--ip-paper)", borderRadius: 10, border: "1px solid var(--ip-line)" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 13, marginBottom: 6 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <span
 style={{
 width: 20,
 height: 20,
 borderRadius: "50%",
 background: "var(--ip-primary-soft)",
 color: "var(--ip-primary)",
 fontSize: 10.5,
 fontWeight: 700,
 display: "grid",
 placeItems: "center",
 }}
 >
 {idx + 1}
                      </span>
                      <strong style={{ color: "var(--ip-ink)", fontWeight: 650 }}>{f.stage_name}</strong>
                      <span style={{ fontSize: 11, color: "var(--ip-muted)", background: "var(--ip-surface)", padding: "1px 6px", borderRadius: 4, border: "1px solid var(--ip-line)" }}>
 {f.deal_count} {f.deal_count === 1 ? "deal" : "deals"}
                      </span>
                    </div>
                    <span style={{ fontWeight: 700, color: "var(--ip-ink)", fontSize: 13.5 }}>${f.total_value.toLocaleString()}</span>
                  </div>
                  <div className="observatory-plot" role="img" aria-label={`${f.stage_name}: ${Math.round(pct)}% of pipeline value`}>
                    <div
                      style={{
                        width: `${pct}%`,
                        height: "100%",
                        background: chartColors[idx % chartColors.length],
                      }}
                    />
                  </div>
                </div>
 );
 })}
          </div>
        </div>

 {/* Right Card: Lead Sources */}
        <div
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 14,
 padding: "24px 26px",
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.03)",
 display: "flex",
 flexDirection: "column",
 }}
 >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
            <div>
              <h2 style={{ fontSize: 16, fontWeight: 700, margin: 0, color: "var(--ip-ink)" }}>Lead Sources</h2>
              <p style={{ margin: "2px 0 0", fontSize: 13, color: "var(--ip-muted)" }}>Recent leads by acquisition source</p>
            </div>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 12, flex: 1 }}>
 {displaySources.length === 0 && <p>No lead sources to report.</p>}
 {displaySources.map((s, idx) => {
 const share = totalAttributed > 0 ? Math.round((s.won_value / totalAttributed) * 100) : 0;
 return (
                <div
 key={idx}
 style={{
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 padding: "12px 14px",
 background: "var(--ip-paper)",
 borderRadius: 10,
 border: "1px solid var(--ip-line)",
 transition: "border-color 0.15s ease",
 }}
 >
                  <div style={{ minWidth: 0, flex: 1, marginRight: 16 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
                      <span
 style={{
 width: 8,
 height: 8,
 borderRadius: "50%",
 background: chartColors[idx % chartColors.length],
 }}
                      />
                      <strong style={{ color: "var(--ip-ink)", fontSize: 13, fontWeight: 650, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
 {s.source}
                      </strong>
                    </div>
                    <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>{s.lead_count} {s.lead_count === 1 ? "lead" : "leads"}</div>
                  </div>
                  {totalAttributed > 0 && (
                    <div style={{ textAlign: "right", flexShrink: 0 }}>
                      <strong>${s.won_value.toLocaleString()}</strong>
                      <div style={{ fontSize: 11, color: "var(--ip-muted)" }}>{share}% of attributed revenue</div>
                    </div>
                  )}
                </div>
 );
 })}
          </div>
        </div>
      </div>

 {/* Customer Health Distribution */}
      <div
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 14,
 padding: "24px 26px",
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.03)",
 }}
 >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 18 }}>
          <div>
            <h2 style={{ fontSize: 16, fontWeight: 700, margin: 0, color: "var(--ip-ink)" }}>Customer Health &amp; Retention Guard</h2>
            <p style={{ margin: "2px 0 0", fontSize: 13, color: "var(--ip-muted)" }}>
 Accounts with a recorded health status
            </p>
          </div>
          <div style={{ display: "flex", gap: 12 }}>
            {health.map(({ label, count, tone }) => (
              <span key={tone} style={{ color: `var(--ip-${tone})`, fontSize: 12, fontWeight: 600 }}>
                {label} ({count})
              </span>
            ))}
          </div>
        </div>

        {ratedAccounts > 0 ? (
          <div aria-hidden="true" style={{ height: 10, borderRadius: 8, overflow: "hidden", display: "flex" }}>
            {health.map(({ count, tone }) => (
              <div key={tone} style={{ width: `${count / ratedAccounts * 100}%`, background: `var(--ip-${tone}-mark)` }} />
            ))}
          </div>
        ) : <p style={{ color: "var(--ip-muted)" }}>No customer health scores have been recorded.</p>}
        <p style={{ color: "var(--ip-muted)" }}>{k.total_calls_count} logged calls</p>
      </div>

      {/* Central Decision Intelligence Engine: Observed Facts vs Human-Approved Next Best Actions */}
      {decisionIntel && (
        <div
          style={{
            marginTop: 24,
            background: "var(--ip-surface)",
            border: "1px solid var(--ip-line-strong)",
            borderRadius: 16,
            padding: 24,
            boxShadow: "0 4px 14px rgba(79, 70, 229, 0.06)",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 16 }}>
            <div>
              <span style={{ fontSize: 11, fontWeight: 800, color: "var(--ip-primary)", textTransform: "uppercase", letterSpacing: "0.06em" }}>
                Central Business Intelligence Engine
              </span>
              <h2 style={{ fontSize: 18, fontWeight: 800, margin: "4px 0 0", color: "var(--ip-ink)" }}>
                Observed Facts &amp; Human-Approved Next Best Actions
              </h2>
            </div>
            <span style={{ fontSize: 12, color: "var(--ip-primary)", background: "var(--ip-primary-soft)", padding: "5px 12px", borderRadius: 999, fontWeight: 700 }}>
              {decisionIntel.predictions_and_recommendations?.length || 0} Prioritized Actions
            </span>
          </div>

          {decisionIntel.observed_facts && (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 10, marginBottom: 18 }}>
              <div style={{ padding: "10px 12px", background: "var(--ip-paper)", borderRadius: 10, border: "1px solid var(--ip-line)" }}>
                <div style={{ fontSize: 11, color: "var(--ip-muted)", fontWeight: 600 }}>Observed Leads</div>
                <div style={{ fontSize: 18, fontWeight: 800, color: "var(--ip-ink)" }}>{decisionIntel.observed_facts.leads_total}</div>
              </div>
              <div style={{ padding: "10px 12px", background: "var(--ip-paper)", borderRadius: 10, border: "1px solid var(--ip-line)" }}>
                <div style={{ fontSize: 11, color: "var(--ip-muted)", fontWeight: 600 }}>Email Replies</div>
                <div style={{ fontSize: 18, fontWeight: 800, color: "var(--ip-ink)" }}>{decisionIntel.observed_facts.email_replies}</div>
              </div>
              <div style={{ padding: "10px 12px", background: "var(--ip-paper)", borderRadius: 10, border: "1px solid var(--ip-line)" }}>
                <div style={{ fontSize: 11, color: "var(--ip-muted)", fontWeight: 600 }}>Ad Leads Captured</div>
                <div style={{ fontSize: 18, fontWeight: 800, color: "var(--ip-ink)" }}>{decisionIntel.observed_facts.ad_leads_captured}</div>
              </div>
              <div style={{ padding: "10px 12px", background: "var(--ip-paper)", borderRadius: 10, border: "1px solid var(--ip-line)" }}>
                <div style={{ fontSize: 11, color: "var(--ip-muted)", fontWeight: 600 }}>Overdue Invoices</div>
                <div style={{ fontSize: 18, fontWeight: 800, color: decisionIntel.observed_facts.overdue_invoices_count > 0 ? "var(--ip-error)" : "var(--ip-ink)" }}>
                  {decisionIntel.observed_facts.overdue_invoices_count}
                </div>
              </div>
            </div>
          )}

          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {(decisionIntel.predictions_and_recommendations || []).map((rec: any) => (
              <div
                key={rec.id}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: 12,
                  padding: "14px 16px",
                  borderRadius: 12,
                  border: "1px solid var(--ip-line)",
                  background: "var(--ip-paper)",
                }}
              >
                <div style={{ flex: 1, minWidth: 260 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
                    <strong style={{ fontSize: 14, color: "var(--ip-ink)" }}>{rec.title}</strong>
                    <span style={{ fontSize: 11, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", padding: "2px 8px", borderRadius: 6, fontWeight: 700 }}>
                      {Math.round((rec.confidence || 0.8) * 100)}% confidence
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>
                    <strong>Observed Evidence:</strong> {rec.evidence}
                  </div>
                  <div style={{ fontSize: 12, color: "var(--ip-muted)", marginTop: 2 }}>
                    <strong>Prediction:</strong> {rec.prediction}
                  </div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  {rec.deep_link && (
                    <Link
                      href={rec.deep_link}
                      style={{
                        padding: "7px 12px",
                        borderRadius: 8,
                        border: "1px solid var(--ip-line-strong)",
                        background: "var(--ip-surface)",
                        color: "var(--ip-ink)",
                        fontSize: 12,
                        fontWeight: 600,
                        textDecoration: "none",
                      }}
                    >
                      Open Workspace
                    </Link>
                  )}
                  <button
                    type="button"
                    disabled={executingId === rec.id || executedIds[rec.id]}
                    onClick={() => handleApproveAndExecute(rec)}
                    style={{
                      padding: "7px 14px",
                      borderRadius: 8,
                      border: "none",
                      background: executedIds[rec.id] ? "var(--ip-success)" : "var(--ip-primary)",
                      color: executedIds[rec.id] ? "var(--ip-on-success)" : "var(--ip-on-primary)",
                      fontSize: 12,
                      fontWeight: 700,
                      cursor: executedIds[rec.id] ? "default" : "pointer",
                    }}
                  >
                    {executedIds[rec.id]
                      ? "✓ Approved & Executed"
                      : executingId === rec.id
                      ? "Executing..."
                      : `Approve: ${rec.action_label}`}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
