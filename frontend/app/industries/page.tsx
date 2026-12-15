"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";

const API_BASE = getApiBase();

interface EditionStage {
  name: string;
  probability: number;
  is_won: boolean;
  is_lost: boolean;
}

interface Edition {
  key: string;
  name: string;
  description: string;
  lifecycle: EditionStage[];
  terminology: Record<string, string>;
  typical_entities: string[];
  data_requirements: string[];
  commercial_workflows: string[];
  external_systems: string[];
  qualification_fields: string[];
  enabled_modules: string[];
  playbook: string;
  applied: boolean;
}

interface EditionConfig {
  id: string;
  edition_key: string;
  name: string;
  description?: string | null;
  is_active: boolean;
  terminology: Record<string, string>;
  pipeline_stages: EditionStage[];
  qualification_fields: string[];
  enabled_modules: string[];
  dashboard_widgets: string[];
  pipeline_id?: string | null;
}

async function readError(res: Response, fallback: string): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) return body.detail.map((d: any) => d.msg).join(" ");
  } catch {
    // ignore
  }
  return fallback;
}

const card: React.CSSProperties = { background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 22, marginBottom: 18 };
const primary: React.CSSProperties = { background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", padding: "9px 16px", borderRadius: 8, fontSize: 13, fontWeight: 600, cursor: "pointer" };
const ghost: React.CSSProperties = { background: "var(--ip-surface)", color: "var(--ip-ink)", border: "1px solid var(--ip-line-strong)", padding: "7px 14px", borderRadius: 8, fontSize: 12.5, fontWeight: 600, cursor: "pointer" };
const chip: React.CSSProperties = { display: "inline-block", padding: "3px 9px", borderRadius: 999, fontSize: 11.5, fontWeight: 600, background: "var(--ip-paper)", border: "1px solid var(--ip-line)", margin: "0 6px 6px 0" };

export default function IndustriesPage() {
  const { fetchWithAuth } = useAuth();
  const [editions, setEditions] = useState<Edition[]>([]);
  const [config, setConfig] = useState<EditionConfig | null>(null);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [editionsRes, configRes] = await Promise.all([
        fetchWithAuth(`${API_BASE}/industries/editions`),
        fetchWithAuth(`${API_BASE}/industries/config`),
      ]);
      if (editionsRes.ok) setEditions(await editionsRes.json());
      if (configRes.ok) {
        const data = await configRes.json();
        setConfig(data.config || null);
        setActiveKey(data.edition_key || null);
      }
    } catch {
      setError("Could not connect to the server.");
    } finally {
      setLoading(false);
    }
  }, [fetchWithAuth]);

  useEffect(() => {
    load();
  }, [load]);

  const applyEdition = async (key: string) => {
    setBusyKey(key);
    setError(null);
    setStatus(null);
    try {
      const res = await fetchWithAuth(`${API_BASE}/industries/editions/${key}/apply`, { method: "POST" });
      if (!res.ok) {
        setError(await readError(res, "Could not apply this industry edition. Manager role is required."));
        return;
      }
      const data = await res.json();
      setStatus(`${data.config.name} edition applied. Pipeline "${data.pipeline.name}" now has ${data.pipeline.stages_created} new stage(s).`);
      await load();
    } finally {
      setBusyKey(null);
    }
  };

  const resetEdition = async () => {
    setBusyKey("reset");
    setError(null);
    setStatus(null);
    try {
      const res = await fetchWithAuth(`${API_BASE}/industries/config`, { method: "DELETE" });
      if (!res.ok) {
        setError(await readError(res, "Could not reset the industry edition. Manager role is required."));
        return;
      }
      setStatus("Industry edition reset.");
      await load();
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div style={{ padding: "28px 32px", maxWidth: 1200, margin: "0 auto" }}>
      <div style={{ marginBottom: 22 }}>
        <h1 style={{ fontSize: 24, fontWeight: 700, margin: "0 0 6px 0", color: "var(--ip-ink)" }}>Industry Edition</h1>
        <p style={{ margin: 0, fontSize: 14, color: "var(--ip-muted)" }}>
          Apply an industry edition to set the pipeline stages, terminology, qualification fields and suggested modules for your workspace.
        </p>
      </div>

      {error && <div style={{ ...card, background: "#fee2e2", color: "#991b1b", borderColor: "#fecaca" }}>{error}</div>}
      {status && <div style={{ ...card, background: "var(--ip-success-soft)", color: "var(--ip-success)" }}>{status}</div>}

      {config && (
        <div style={card}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
            <div>
              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-primary)", textTransform: "uppercase" }}>Active edition</div>
              <h2 style={{ margin: "4px 0 4px 0", fontSize: 20, fontWeight: 700, color: "var(--ip-ink)" }}>{config.name}</h2>
              <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>
                Pipeline: {config.pipeline_id ? <code>{config.pipeline_id}</code> : "not linked"} · Modules: {(config.enabled_modules || []).join(", ") || "none"}
              </div>
            </div>
            <button type="button" style={ghost} disabled={busyKey !== null} onClick={resetEdition}>Reset edition</button>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(230px, 1fr))", gap: 16, marginTop: 16 }}>
            <div>
              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 6 }}>PIPELINE STAGES</div>
              {(config.pipeline_stages || []).map((s, idx) => (
                <div key={idx} style={{ fontSize: 13, padding: "3px 0" }}>
                  {idx + 1}. {s.name} <span style={{ color: "var(--ip-muted)" }}>({s.probability}%{s.is_won ? ", won" : ""}{s.is_lost ? ", lost" : ""})</span>
                </div>
              ))}
            </div>
            <div>
              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 6 }}>TERMINOLOGY</div>
              {Object.entries(config.terminology || {}).map(([k, v]) => (
                <div key={k} style={{ fontSize: 13, padding: "3px 0" }}>
                  <strong>{k}:</strong> {v}
                </div>
              ))}
              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", margin: "12px 0 6px 0" }}>QUALIFICATION FIELDS</div>
              {(config.qualification_fields || []).map((f) => <span key={f} style={chip}>{f}</span>)}
            </div>
            <div>
              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 6 }}>DASHBOARD WIDGETS</div>
              {(config.dashboard_widgets || []).map((w) => <span key={w} style={chip}>{w}</span>)}
            </div>
          </div>
        </div>
      )}

      {loading ? (
        <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>Loading industry editions...</div>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))", gap: 16 }}>
          {editions.map((ed) => (
            <div key={ed.key} style={{ ...card, marginBottom: 0 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <h3 style={{ margin: 0, fontSize: 17, fontWeight: 700, color: "var(--ip-ink)" }}>{ed.name}</h3>
                {ed.applied && (
                  <span style={{ fontSize: 11, fontWeight: 700, background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "3px 8px", borderRadius: 8 }}>ACTIVE</span>
                )}
              </div>
              <p style={{ fontSize: 13, color: "var(--ip-muted)", margin: "6px 0 12px 0" }}>{ed.description}</p>

              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>LIFECYCLE</div>
              <div style={{ fontSize: 12.5, color: "var(--ip-ink)", marginBottom: 10 }}>{ed.lifecycle.map((s) => s.name).join(" → ")}</div>

              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>TYPICAL ENTITIES</div>
              <div style={{ marginBottom: 8 }}>{ed.typical_entities.map((e) => <span key={e} style={chip}>{e}</span>)}</div>

              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>DATA REQUIREMENTS</div>
              <div style={{ marginBottom: 8 }}>{ed.data_requirements.map((e) => <span key={e} style={chip}>{e}</span>)}</div>

              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>COMMERCIAL WORKFLOWS</div>
              <div style={{ fontSize: 12.5, color: "var(--ip-muted)", marginBottom: 8 }}>{ed.commercial_workflows.join(" · ")}</div>

              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>REFERENCE SYSTEMS</div>
              <div style={{ marginBottom: 10 }}>{ed.external_systems.map((e) => <span key={e} style={chip}>{e}</span>)}</div>

              <div style={{ fontSize: 12.5, color: "var(--ip-muted)", fontStyle: "italic", marginBottom: 12 }}>{ed.playbook}</div>

              <button
                type="button"
                style={ed.applied ? ghost : primary}
                disabled={busyKey !== null || ed.applied}
                onClick={() => applyEdition(ed.key)}
              >
                {ed.applied ? "Applied" : busyKey === ed.key ? "Applying..." : `Apply ${ed.name} edition`}
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
