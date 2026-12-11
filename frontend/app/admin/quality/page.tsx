"use client";

import { useCallback, useEffect, useState } from "react";
import { getApiBase } from "../../../lib/api-config";

type CheckMap = {
  ui: boolean;
  api: boolean;
  e2e: boolean;
  security: boolean;
  live: boolean;
};

type FeatureRow = {
  id: string;
  name: string;
  category: string;
  ui_route: string;
  live_provider: string;
  lifecycle_state: string;
  checks: CheckMap;
  raw_statuses: Record<keyof CheckMap, string>;
};

type MatrixRow = {
  category: string;
  status: string;
  matched_tests: number;
};

type QualityRegistryResponse = {
  summary: {
    total_checks: number;
    completed_checks: number;
    completion_pct: number;
    feature_count: number;
    states_breakdown: Record<string, number>;
    last_backend_run_at: string | null;
    last_e2e_run_at: string | null;
    backend_total_tests: number;
    e2e_total_tests: number;
  };
  lifecycle_states: string[];
  features: FeatureRow[];
  testing_matrix: MatrixRow[];
};

function badgeStyle(state: string) {
  switch (state) {
    case "PRODUCTION_READY":
    case "LIVE_VERIFIED":
      return { background: "var(--ip-success-soft)", color: "var(--ip-success)", border: "1px solid #86efac" };
    case "TESTED":
      return { background: "#dbeafe", color: "#1e40af", border: "1px solid #93c5fd" };
    case "FAILING":
    case "BLOCKED":
      return { background: "var(--ip-error-soft)", color: "var(--ip-error)", border: "1px solid #fca5a5" };
    case "MOCK_ONLY":
    case "PARTIAL":
      return { background: "#fef9c3", color: "#854d0e", border: "1px solid #fde047" };
    default:
      return { background: "var(--ip-surface-2)", color: "var(--ip-ink)", border: "1px solid var(--ip-line-strong)" };
  }
}

function renderCheckCell(passed: boolean, raw: string) {
  if (raw === "failed") {
    return <span title="Failed" style={{ color: "#dc2626", fontWeight: 700 }}>[✗]</span>;
  }
  if (passed) {
    return <span title="Verified by automated test" style={{ color: "#16a34a", fontWeight: 700 }}>[✓]</span>;
  }
  return <span title="Not yet verified" style={{ color: "var(--ip-faint)" }}>[ ]</span>;
}

export default function AdminQualityRegistryPage() {
  const [data, setData] = useState<QualityRegistryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const loadRegistry = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${getApiBase()}/api/admin/quality/registry`, { cache: "no-store" });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Failed to load registry (${res.status})`);
      }
      setData(await res.json());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to load quality registry");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRegistry();
  }, [loadRegistry]);

  async function handleCopyReport() {
    if (!data) return;
    const lines = [
      `RevOS Feature Verification Registry — ${data.summary.completion_pct}% (${data.summary.completed_checks} of ${data.summary.total_checks} checks complete)`,
      "",
      "| Feature | State | UI | API | E2E | Sec. | Live |",
      "| --- | --- | --- | --- | --- | --- | --- |",
      ...data.features.map(
        (f) =>
          `| ${f.name} | ${f.lifecycle_state} | ${f.checks.ui ? "PASS" : "-"} | ${f.checks.api ? "PASS" : "-"} | ${f.checks.e2e ? "PASS" : "-"} | ${f.checks.security ? "PASS" : "-"} | ${f.checks.live ? "PASS" : "-"} |`
      ),
    ];
    await navigator.clipboard?.writeText(lines.join("\n"));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <div style={{ padding: "24px", maxWidth: 1200, margin: "0 auto" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap", marginBottom: 20 }}>
        <div>
          <h1 style={{ fontSize: 24, fontWeight: 700, margin: 0 }}>Feature Verification Registry</h1>
          <p style={{ margin: "6px 0 0", color: "var(--ip-muted)", fontSize: 14 }}>
            Populated automatically from backend pytest runs, Playwright E2E reports, and live tenant integration telemetry.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button
            type="button"
            onClick={loadRegistry}
            style={{ padding: "8px 14px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", background: "var(--ip-surface)", cursor: "pointer", fontWeight: 600 }}
          >
            Refresh
          </button>
          <button
            type="button"
            onClick={handleCopyReport}
            disabled={!data}
            style={{ padding: "8px 14px", borderRadius: 8, border: "none", background: "var(--ip-primary)", color: "var(--ip-on-primary)", cursor: "pointer", fontWeight: 600 }}
          >
            {copied ? "Copied!" : "Copy report"}
          </button>
        </div>
      </div>

      {loading && <div style={{ padding: 24, color: "var(--ip-muted)" }}>Loading verification registry…</div>}
      {error && (
        <div style={{ padding: 16, borderRadius: 8, background: "var(--ip-error-soft)", border: "1px solid var(--ip-error-soft)", color: "var(--ip-error)", marginBottom: 16 }}>
          {error}
        </div>
      )}

      {data && (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 14, marginBottom: 24 }}>
            <div style={{ padding: 16, borderRadius: 10, border: "1px solid var(--ip-line)", background: "var(--ip-surface)" }}>
              <div style={{ fontSize: 28, fontWeight: 800, color: "var(--ip-ink)" }}>{data.summary.completion_pct}%</div>
              <div style={{ fontSize: 13, color: "var(--ip-muted)", marginTop: 4 }}>
                {data.summary.completed_checks} of {data.summary.total_checks} verification checks complete
              </div>
            </div>
            <div style={{ padding: 16, borderRadius: 10, border: "1px solid var(--ip-line)", background: "var(--ip-surface)" }}>
              <div style={{ fontSize: 28, fontWeight: 800, color: "var(--ip-ink)" }}>{data.summary.backend_total_tests}</div>
              <div style={{ fontSize: 13, color: "var(--ip-muted)", marginTop: 4 }}>Automated backend tests recorded</div>
            </div>
            <div style={{ padding: 16, borderRadius: 10, border: "1px solid var(--ip-line)", background: "var(--ip-surface)" }}>
              <div style={{ fontSize: 28, fontWeight: 800, color: "var(--ip-ink)" }}>{data.summary.e2e_total_tests}</div>
              <div style={{ fontSize: 13, color: "var(--ip-muted)", marginTop: 4 }}>Playwright E2E specs recorded</div>
            </div>
          </div>

          <div style={{ overflowX: "auto", borderRadius: 10, border: "1px solid var(--ip-line)", background: "var(--ip-surface)", marginBottom: 28 }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
              <thead>
                <tr style={{ background: "var(--ip-paper)", borderBottom: "1px solid var(--ip-line)", textAlign: "left" }}>
                  <th style={{ padding: "12px 14px" }}>Feature</th>
                  <th style={{ padding: "12px 14px" }}>Workspace</th>
                  <th style={{ padding: "12px 14px" }}>Lifecycle State</th>
                  <th style={{ padding: "12px 14px", textAlign: "center" }}>UI</th>
                  <th style={{ padding: "12px 14px", textAlign: "center" }}>API</th>
                  <th style={{ padding: "12px 14px", textAlign: "center" }}>E2E</th>
                  <th style={{ padding: "12px 14px", textAlign: "center" }}>Sec.</th>
                  <th style={{ padding: "12px 14px", textAlign: "center" }}>Live</th>
                </tr>
              </thead>
              <tbody>
                {data.features.map((f) => (
                  <tr key={f.id} style={{ borderBottom: "1px solid #f1f5f9" }}>
                    <td style={{ padding: "11px 14px", fontWeight: 600 }}>{f.name}</td>
                    <td style={{ padding: "11px 14px", color: "var(--ip-muted)" }}>{f.category}</td>
                    <td style={{ padding: "11px 14px" }}>
                      <span
                        style={{
                          ...badgeStyle(f.lifecycle_state),
                          fontSize: 11,
                          fontWeight: 700,
                          padding: "3px 8px",
                          borderRadius: 999,
                        }}
                      >
                        {f.lifecycle_state}
                      </span>
                    </td>
                    <td style={{ padding: "11px 14px", textAlign: "center", fontFamily: "monospace" }}>
                      {renderCheckCell(f.checks.ui, f.raw_statuses.ui)}
                    </td>
                    <td style={{ padding: "11px 14px", textAlign: "center", fontFamily: "monospace" }}>
                      {renderCheckCell(f.checks.api, f.raw_statuses.api)}
                    </td>
                    <td style={{ padding: "11px 14px", textAlign: "center", fontFamily: "monospace" }}>
                      {renderCheckCell(f.checks.e2e, f.raw_statuses.e2e)}
                    </td>
                    <td style={{ padding: "11px 14px", textAlign: "center", fontFamily: "monospace" }}>
                      {renderCheckCell(f.checks.security, f.raw_statuses.security)}
                    </td>
                    <td style={{ padding: "11px 14px", textAlign: "center", fontFamily: "monospace" }}>
                      {renderCheckCell(f.checks.live, f.raw_statuses.live)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h2 style={{ fontSize: 18, fontWeight: 700, marginBottom: 12 }}>22-Category Verification Matrix</h2>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(230px, 1fr))", gap: 10 }}>
            {data.testing_matrix.map((m) => (
              <div
                key={m.category}
                style={{
                  padding: "10px 14px",
                  borderRadius: 8,
                  border: "1px solid var(--ip-line)",
                  background: "var(--ip-surface)",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  fontSize: 13,
                }}
              >
                <span style={{ fontWeight: 600 }}>{m.category}</span>
                <span
                  style={{
                    fontSize: 11,
                    fontWeight: 700,
                    padding: "2px 8px",
                    borderRadius: 999,
                    background: m.status === "passed" ? "#dcfce7" : m.status === "failed" ? "#fee2e2" : "#f1f5f9",
                    color: m.status === "passed" ? "#166534" : m.status === "failed" ? "#991b1b" : "#475569",
                  }}
                >
                  {m.status.toUpperCase()} ({m.matched_tests})
                </span>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
