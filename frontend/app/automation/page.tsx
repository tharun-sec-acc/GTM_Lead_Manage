"use client";

import React, { useEffect, useState } from "react";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";

const API_BASE = getApiBase();

interface Workflow {
  id: string;
  name: string;
  description: string | null;
  status: string;
  trigger_type: string;
  trigger_config: Record<string, any>;
  is_active: boolean;
  enrolled_count: number;
  completed_count: number;
  node_count: number;
  created_at: string;
}

interface ApprovalGate {
  id: string;
  execution_id: string;
  action_type: string;
  summary: string;
  proposed_payload: Record<string, any>;
  status: string;
  created_at: string;
}

interface Segment {
  id: string;
  name: string;
  description: string | null;
  rules: Record<string, any>;
  lead_count: number;
}

export default function AutomationPage() {
  const { fetchWithAuth, organization } = useAuth();
  const [activeTab, setActiveTab] = useState<"workflows" | "approvals" | "segments">("workflows");
  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("view") === "approvals") {
      setActiveTab("approvals");
    }
  }, []);

  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [approvals, setApprovals] = useState<ApprovalGate[]>([]);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // New Workflow modal state
  const [showNewWorkflow, setShowNewWorkflow] = useState(false);
  const [wfName, setWfName] = useState("");
  const [wfDescription, setWfDescription] = useState("");
  const [wfTrigger, setWfTrigger] = useState("lead_created");
  const [saving, setSaving] = useState(false);
  const [executions, setExecutions] = useState<{ id: string; workflow_id: string; status: string; error_message?: string }[]>([]);
  const [debugInfo, setDebugInfo] = useState<any>(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [wfRes, appRes, segRes] = await Promise.all([
        fetchWithAuth("/api/automation/workflows"),
        fetchWithAuth("/api/automation/approvals"),
        fetchWithAuth("/api/automation/segments"),
      ]);

      if (wfRes.ok) setWorkflows(await wfRes.json());
      if (appRes.ok) setApprovals(await appRes.json());
      if (segRes.ok) setSegments(await segRes.json());
    } catch (err: any) {
      setError(err.message || "Failed to load automation data.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [organization?.id]);

  const toggleWorkflow = async (wf: Workflow) => {
    const endpoint = wf.is_active ? `/api/automation/workflows/${wf.id}/pause` : `/api/automation/workflows/${wf.id}/activate`;
    try {
      const res = await fetchWithAuth(endpoint, { method: "POST" });
      if (res.ok) {
        setWorkflows(workflows.map(w => w.id === wf.id ? { ...w, is_active: !wf.is_active, status: !wf.is_active ? "active" : "paused" } : w));
      }
    } catch (err: any) {
      alert("Failed to toggle workflow state.");
    }
  };

  const handleResolveApproval = async (gateId: string, decision: "approve" | "reject") => {
    try {
      const res = await fetchWithAuth(`/api/automation/approvals/${gateId}/resolve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: decision }),
      });
      if (res.ok) {
        setApprovals(approvals.filter(a => a.id !== gateId));
      }
    } catch {
      alert("Failed to resolve approval gate.");
    }
  };

  const handleCreateWorkflow = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!wfName) return;
    setSaving(true);
    try {
      const res = await fetchWithAuth("/api/automation/workflows", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: wfName,
          description: wfDescription || null,
          trigger_type: wfTrigger,
          is_active: true,
          nodes: [
            { id: "node-1", node_type: "trigger", name: `Trigger: ${wfTrigger}`, next_node_id: "node-2" },
            { id: "node-2", node_type: "condition", name: "Score >= 50 Check", config: { field: "score", comparator: ">=", value: 50 }, next_node_id: "node-3", alternate_node_id: "node-4" },
            { id: "node-3", node_type: "action", name: "VIP Followup Task", action_type: "create_task", config: { title: "Call high intent lead" } },
            { id: "node-4", node_type: "action", name: "Nurture Sequence", action_type: "update_lifecycle_stage", config: { lifecycle_stage: "mql" } },
          ],
        }),
      });
      if (res.ok) {
        setShowNewWorkflow(false);
        setWfName("");
        setWfDescription("");
        await loadData();
      }
    } catch {
      alert("Failed to create workflow.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={{ padding: "24px 32px", maxWidth: 1280, margin: "0 auto" }}>
      {/* Top Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 24 }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <h1 className="workspace-title" style={{ fontSize: 30, margin: 0, color: "var(--text-primary, var(--ip-ink))" }}>
              Marketing Automation & Journeys
            </h1>
            <span style={{ fontSize: 11, fontWeight: 700, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", padding: "3px 8px", borderRadius: 999 }}>
              RELEASE 5
            </span>
          </div>
          <p style={{ margin: "6px 0 0 0", color: "var(--ip-muted)", fontSize: 14 }}>
            Multi-channel campaign journeys, event triggers, conditional scoring, and supervisor approval gates.
          </p>
        </div>

        <button
          onClick={() => setShowNewWorkflow(true)}
          style={{
            background: "var(--ip-primary)",
            color: "var(--ip-on-primary)",
            border: "none",
            borderRadius: 8,
            padding: "9px 18px",
            fontSize: 14,
            fontWeight: 600,
            cursor: "pointer",
            boxShadow: "0 2px 4px rgba(79, 70, 229, 0.2)",
          }}
        >
          + Create Journey
        </button>
      </div>

      {/* Tabs */}
      <div style={{ display: "flex", gap: 8, borderBottom: "1px solid var(--ip-line)", marginBottom: 24 }}>
        <button
          onClick={() => setActiveTab("workflows")}
          style={{
            padding: "10px 16px",
            border: "none",
            background: "none",
            fontSize: 14,
            fontWeight: activeTab === "workflows" ? 700 : 500,
            color: activeTab === "workflows" ? "var(--ip-primary)" : "var(--ip-muted)",
            borderBottom: activeTab === "workflows" ? "2px solid var(--ip-primary)" : "2px solid transparent",
            cursor: "pointer",
          }}
        >
          Journeys & Workflows ({workflows.length})
        </button>
        <button
          onClick={() => setActiveTab("approvals")}
          style={{
            padding: "10px 16px",
            border: "none",
            background: "none",
            fontSize: 14,
            fontWeight: activeTab === "approvals" ? 700 : 500,
            color: activeTab === "approvals" ? "var(--ip-primary)" : "var(--ip-muted)",
            borderBottom: activeTab === "approvals" ? "2px solid var(--ip-primary)" : "2px solid transparent",
            cursor: "pointer",
            display: "flex",
            alignItems: "center",
            gap: 6,
          }}
        >
          Pending Approvals
          {approvals.length > 0 && (
            <span style={{ background: "#ef4444", color: "var(--ip-on-primary)", fontSize: 11, padding: "1px 6px", borderRadius: 999, fontWeight: 700 }}>
              {approvals.length}
            </span>
          )}
        </button>
        <button
          onClick={() => setActiveTab("segments")}
          style={{
            padding: "10px 16px",
            border: "none",
            background: "none",
            fontSize: 14,
            fontWeight: activeTab === "segments" ? 700 : 500,
            color: activeTab === "segments" ? "var(--ip-primary)" : "var(--ip-muted)",
            borderBottom: activeTab === "segments" ? "2px solid var(--ip-primary)" : "2px solid transparent",
            cursor: "pointer",
          }}
        >
          Audience Segments ({segments.length})
        </button>
      </div>

      {loading && <div style={{ padding: 40, textAlign: "center", color: "var(--ip-muted)" }}>Loading automation engine...</div>}

      {/* TAB 1: Workflows */}
      {!loading && activeTab === "workflows" && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(360px, 1fr))", gap: 20 }}>
          {workflows.length === 0 && (
            <div style={{ gridColumn: "1/-1", padding: 48, textAlign: "center", background: "var(--ip-paper)", borderRadius: 12, border: "1px dashed var(--ip-line-strong)" }}>
              <p style={{ fontWeight: 600, color: "var(--ip-ink)", margin: 0 }}>No automated journeys configured.</p>
              <p style={{ fontSize: 13, color: "var(--ip-muted)", marginTop: 4 }}>Create your first visual workflow to automate lead nurturing and follow-ups.</p>
            </div>
          )}

          {workflows.map((wf) => (
            <div
              key={wf.id}
              style={{
                background: "var(--ip-surface)",
                border: "1px solid var(--ip-line)",
                borderRadius: 12,
                padding: 20,
                boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
                display: "flex",
                flexDirection: "column",
                justifyContent: "space-between",
              }}
            >
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 8 }}>
                  <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: "var(--ip-ink)" }}>{wf.name}</h3>
                  <span
                    style={{
                      fontSize: 11,
                      fontWeight: 700,
                      padding: "2px 8px",
                      borderRadius: 999,
                      background: wf.is_active ? "var(--ip-success-soft)" : "var(--ip-surface-2)",
                      color: wf.is_active ? "var(--ip-success)" : "var(--ip-muted)",
                    }}
                  >
                    {wf.is_active ? "ACTIVE" : "PAUSED"}
                  </span>
                </div>
                <p style={{ fontSize: 13, color: "var(--ip-muted)", margin: "0 0 16px 0" }}>
                  {wf.description || "Automatic multi-step nurture journey."}
                </p>

                <div style={{ background: "var(--ip-paper)", padding: "10px 14px", borderRadius: 8, fontSize: 12, marginBottom: 16 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
                    <span style={{ color: "var(--ip-muted)" }}>Trigger Event:</span>
                    <strong style={{ color: "var(--ip-ink)" }}>{wf.trigger_type}</strong>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
                    <span style={{ color: "var(--ip-muted)" }}>Steps in Graph:</span>
                    <strong style={{ color: "var(--ip-ink)" }}>{wf.node_count} nodes</strong>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <span style={{ color: "var(--ip-muted)" }}>Enrolled / Completed:</span>
                    <strong style={{ color: "var(--ip-ink)" }}>{wf.enrolled_count} / {wf.completed_count}</strong>
                  </div>
                </div>
              </div>

              <div style={{ display: "flex", gap: 10, borderTop: "1px solid var(--ip-surface-2)", paddingTop: 14 }}>
                <button
                  onClick={() => toggleWorkflow(wf)}
                  style={{
                    flex: 1,
                    padding: "7px 12px",
                    borderRadius: 6,
                    border: "1px solid var(--ip-line-strong)",
                    background: wf.is_active ? "var(--ip-surface)" : "var(--ip-primary)",
                    color: wf.is_active ? "var(--ip-ink)" : "var(--ip-on-primary)",
                    fontSize: 12,
                    fontWeight: 600,
                    cursor: "pointer",
                  }}
                >
                  {wf.is_active ? "Pause Journey" : "Activate Journey"}
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* TAB 2: Approvals */}
      {!loading && activeTab === "approvals" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          {approvals.length === 0 && (
            <div style={{ padding: 48, textAlign: "center", background: "var(--ip-paper)", borderRadius: 12, border: "1px dashed var(--ip-line-strong)" }}>
              <p style={{ fontWeight: 600, color: "var(--ip-ink)", margin: 0 }}>No pending approval gates.</p>
              <p style={{ fontSize: 13, color: "var(--ip-muted)", marginTop: 4 }}>When high-impact actions trigger an approval checkpoint, they will appear here.</p>
            </div>
          )}

          {approvals.map((gate) => (
            <div
              key={gate.id}
              style={{
                background: "var(--ip-surface)",
                border: "1px solid var(--ip-warning-soft)",
                borderRadius: 10,
                padding: "16px 20px",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
                  <span style={{ fontSize: 11, fontWeight: 700, background: "var(--ip-warning-soft)", color: "var(--ip-warning)", padding: "2px 8px", borderRadius: 6 }}>
                    SUPERVISOR APPROVAL REQUIRED
                  </span>
                  <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>{new Date(gate.created_at).toLocaleString()}</span>
                </div>
                <h4 style={{ margin: 0, fontSize: 15, fontWeight: 700, color: "var(--ip-ink)" }}>{gate.summary}</h4>
                <p style={{ margin: "4px 0 0 0", fontSize: 12, color: "var(--ip-muted)" }}>
                  Action: <code>{gate.action_type}</code> | Payload: {JSON.stringify(gate.proposed_payload)}
                </p>
              </div>

              <div style={{ display: "flex", gap: 8 }}>
                <button
                  onClick={() => handleResolveApproval(gate.id, "reject")}
                  style={{
                    padding: "7px 14px",
                    borderRadius: 6,
                    border: "1px solid var(--ip-line-strong)",
                    background: "var(--ip-surface)",
                    color: "var(--ip-error)",
                    fontSize: 13,
                    fontWeight: 600,
                    cursor: "pointer",
                  }}
                >
                  Reject
                </button>
                <button
                  onClick={() => handleResolveApproval(gate.id, "approve")}
                  style={{
                    padding: "7px 14px",
                    borderRadius: 6,
                    border: "none",
                    background: "var(--ip-success)",
                    color: "var(--ip-on-success)",
                    fontSize: 13,
                    fontWeight: 600,
                    cursor: "pointer",
                  }}
                >
                  Approve & Execute
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* TAB 3: Audience Segments */}
      {!loading && activeTab === "segments" && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(320px, 1fr))", gap: 16 }}>
          {segments.length === 0 && (
            <div style={{ gridColumn: "1/-1", padding: 48, textAlign: "center", background: "var(--ip-paper)", borderRadius: 12, border: "1px dashed var(--ip-line-strong)" }}>
              <p style={{ fontWeight: 600, color: "var(--ip-ink)", margin: 0 }}>No audience segments defined.</p>
              <p style={{ fontSize: 13, color: "var(--ip-muted)", marginTop: 4 }}>Group your customer base by industry, qualification score, and lifecycle stages.</p>
            </div>
          )}

          {segments.map((seg) => (
            <div key={seg.id} style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 10, padding: 18 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 6 }}>
                <h4 style={{ margin: 0, fontSize: 15, fontWeight: 700, color: "var(--ip-ink)" }}>{seg.name}</h4>
                <span style={{ fontSize: 13, fontWeight: 700, color: "var(--ip-primary)" }}>{seg.lead_count} leads</span>
              </div>
              <p style={{ fontSize: 12, color: "var(--ip-muted)", margin: "0 0 12px 0" }}>{seg.description || "Dynamic target segment"}</p>
              <div style={{ background: "var(--ip-paper)", padding: "6px 10px", borderRadius: 6, fontSize: 11, color: "var(--ip-muted)" }}>
                Filter: <code>{JSON.stringify(seg.rules)}</code>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Modal: Create Journey */}
      {showNewWorkflow && (
        <div style={{
          position: "fixed",
          inset: 0,
          background: "rgba(15, 23, 42, 0.6)",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          zIndex: 9999,
        }}>
          <div style={{ background: "var(--ip-surface)", borderRadius: 14, width: "100%", maxWidth: 500, padding: 24, boxShadow: "0 20px 25px -5px rgba(0,0,0,0.2)" }}>
            <h3 style={{ margin: "0 0 16px 0", fontSize: 18, fontWeight: 700, color: "var(--ip-ink)" }}>Create Automation Journey</h3>
            <form onSubmit={handleCreateWorkflow} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div>
                <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "var(--ip-ink)", marginBottom: 4 }}>Journey Name *</label>
                <input
                  type="text"
                  required
                  value={wfName}
                  onChange={(e) => setWfName(e.target.value)}
                  placeholder="e.g. Website Form Inbound Nurture"
                  style={{ width: "100%", padding: "9px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 14 }}
                />
              </div>

              <div>
                <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "var(--ip-ink)", marginBottom: 4 }}>Trigger Event</label>
                <select
                  value={wfTrigger}
                  onChange={(e) => setWfTrigger(e.target.value)}
                  style={{ width: "100%", padding: "9px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 14 }}
                >
                  <option value="lead_created">New CRM Lead Created</option>
                  <option value="form_submitted">Website or Ad Form Submitted</option>
                  <option value="stage_changed">Opportunity Stage Changed</option>
                  <option value="reply_received">Prospect Replied to Email</option>
                  <option value="score_changed">Lead Qualification Score Changed</option>
                </select>
              </div>

              <div>
                <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "var(--ip-ink)", marginBottom: 4 }}>Description</label>
                <textarea
                  rows={3}
                  value={wfDescription}
                  onChange={(e) => setWfDescription(e.target.value)}
                  placeholder="Outline the steps and purpose of this journey..."
                  style={{ width: "100%", padding: "9px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 14 }}
                />
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 16 }}>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => setShowNewWorkflow(false)}
                  style={{
                    padding: "9px 18px",
                    borderRadius: 8,
                    border: "1px solid var(--ip-line-strong)",
                    background: "var(--ip-surface)",
                    color: "var(--ip-ink)",
                    fontWeight: 600,
                    fontSize: 13.5,
                    cursor: "pointer",
                    boxShadow: "0 1px 2px rgba(0, 0, 0, 0.04)",
                  }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  style={{
                    padding: "9px 20px",
                    borderRadius: 8,
                    border: "none",
                    background: "var(--ip-primary)",
                    color: "var(--ip-on-primary)",
                    fontWeight: 650,
                    fontSize: 13.5,
                    cursor: "pointer",
                    boxShadow: "0 1px 2px rgba(0, 0, 0, 0.05)",
                  }}
                >
                  {saving ? "Creating..." : "Create Journey"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Universal Automation Execution Replay & Step Debugger */}
      <div style={{ marginTop: 24, background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 20 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
          <h3 style={{ fontSize: 16, fontWeight: 700, margin: 0 }}>Execution Replay &amp; Step Debugger</h3>
          <button
            type="button"
            onClick={async () => {
              const res = await fetchWithAuth("/api/automation/executions");
              if (res.ok) setExecutions(await res.json());
            }}
            style={{ fontSize: 12, padding: "6px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", background: "var(--ip-paper)", fontWeight: 600, cursor: "pointer" }}
          >
            Load Executions
          </button>
        </div>
        {executions.length > 0 ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {executions.slice(0, 5).map((ex) => (
              <div key={ex.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "8px 12px", borderRadius: 8, border: "1px solid var(--ip-line)", fontSize: 13 }}>
                <span><strong>{ex.id.slice(0, 8)}</strong> · {ex.status} {ex.error_message ? `(${ex.error_message})` : ""}</span>
                <div style={{ display: "flex", gap: 8 }}>
                  <button
                    type="button"
                    onClick={async () => {
                      const r = await fetchWithAuth(`/api/automation/executions/${ex.id}/debug`);
                      if (r.ok) setDebugInfo(await r.json());
                    }}
                    style={{ fontSize: 12, padding: "4px 8px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", background: "var(--ip-surface)", cursor: "pointer" }}
                  >
                    Debug
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      await fetchWithAuth(`/api/automation/executions/${ex.id}/replay`, { method: "POST" });
                      const r = await fetchWithAuth("/api/automation/executions");
                      if (r.ok) setExecutions(await r.json());
                    }}
                    style={{ fontSize: 12, padding: "4px 8px", borderRadius: 6, border: "none", background: "var(--ip-primary)", color: "var(--ip-on-primary)", cursor: "pointer" }}
                  >
                    Replay
                  </button>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p style={{ margin: 0, fontSize: 12.5, color: "var(--ip-muted)" }}>Click Load Executions to inspect step logs or replay failed runs.</p>
        )}
        {debugInfo && (
          <pre style={{ marginTop: 12, padding: 12, borderRadius: 8, background: "var(--ip-paper)", color: "var(--ip-ink)", fontSize: 11.5, overflowX: "auto" }}>
            {JSON.stringify(debugInfo, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
}
