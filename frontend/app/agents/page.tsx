"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";

const API_BASE = getApiBase();

interface ActionSpec {
  key: string;
  name: string;
  description: string;
  min_role: string;
  parameters: string[];
  target_entity_type: string;
}

interface AgentDefinition {
  id: string;
  name: string;
  slug: string;
  agent_type: string;
  description?: string | null;
  system_prompt?: string | null;
  tools: string[];
  provider: string;
  requires_approval: boolean;
  max_steps: number;
  is_active: boolean;
}

interface Approval {
  id: string;
  agent_definition_id?: string | null;
  action_type: string;
  payload: Record<string, any>;
  status: string;
  decision_note?: string | null;
  created_at?: string | null;
}

interface ActionLog {
  id: string;
  action_type: string;
  status: string;
  target_entity_id?: string | null;
  error?: string | null;
  result?: Record<string, any>;
  created_at?: string | null;
}

interface RunResult {
  run_id: string;
  status: string;
  summary: string;
  tokens_used: number;
  results: { action: string; status: string; result?: Record<string, any>; error?: string; approval_id?: string }[];
  approvals: Approval[];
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
const input: React.CSSProperties = { width: "100%", padding: "8px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 };
const label: React.CSSProperties = { display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 };
const primary: React.CSSProperties = { background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", padding: "9px 16px", borderRadius: 8, fontSize: 13, fontWeight: 600, cursor: "pointer" };
const ghost: React.CSSProperties = { background: "var(--ip-surface)", color: "var(--ip-ink)", border: "1px solid var(--ip-line-strong)", padding: "6px 12px", borderRadius: 6, fontSize: 12, fontWeight: 600, cursor: "pointer" };
const danger: React.CSSProperties = { background: "#fee2e2", color: "#991b1b", border: "1px solid #fecaca", padding: "6px 12px", borderRadius: 6, fontSize: 12, fontWeight: 600, cursor: "pointer" };
const badge = (color: string, text: string) => (
  <span style={{ display: "inline-block", padding: "2px 8px", borderRadius: 10, fontSize: 11, fontWeight: 700, background: color, color: "#fff", textTransform: "capitalize" }}>{text}</span>
);

function slugify(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 80);
}

export default function AgentsPage() {
  const { fetchWithAuth } = useAuth();
  const [actions, setActions] = useState<ActionSpec[]>([]);
  const [definitions, setDefinitions] = useState<AgentDefinition[]>([]);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [logs, setLogs] = useState<ActionLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Definition form
  const [editingId, setEditingId] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [slugTouched, setSlugTouched] = useState(false);
  const [agentType, setAgentType] = useState("followup");
  const [description, setDescription] = useState("");
  const [systemPrompt, setSystemPrompt] = useState("");
  const [provider, setProvider] = useState("auto");
  const [requiresApproval, setRequiresApproval] = useState(false);
  const [maxSteps, setMaxSteps] = useState(3);
  const [selectedTools, setSelectedTools] = useState<string[]>([]);

  // Run form
  const [runDefinitionId, setRunDefinitionId] = useState("");
  const [runPrompt, setRunPrompt] = useState("");
  const [runAction, setRunAction] = useState("");
  const [runParams, setRunParams] = useState("{}");
  const [runLeadId, setRunLeadId] = useState("");
  const [runResult, setRunResult] = useState<RunResult | null>(null);

  const load = useCallback(async () => {
    try {
      const [actionsRes, defsRes, approvalsRes, logsRes] = await Promise.all([
        fetchWithAuth(`${API_BASE}/agents/actions`),
        fetchWithAuth(`${API_BASE}/agents/definitions`),
        fetchWithAuth(`${API_BASE}/agents/approvals`),
        fetchWithAuth(`${API_BASE}/agents/action-logs?limit=50`),
      ]);
      if (actionsRes.ok) setActions((await actionsRes.json()).actions || []);
      if (defsRes.ok) {
        const defs: AgentDefinition[] = await defsRes.json();
        setDefinitions(defs);
        setRunDefinitionId((prev) => prev || defs[0]?.id || "");
      }
      if (approvalsRes.ok) setApprovals(await approvalsRes.json());
      if (logsRes.ok) setLogs(await logsRes.json());
    } catch {
      setError("Could not connect to the server.");
    } finally {
      setLoading(false);
    }
  }, [fetchWithAuth]);

  useEffect(() => {
    load();
  }, [load]);

  const resetForm = () => {
    setEditingId(null);
    setName("");
    setSlug("");
    setSlugTouched(false);
    setAgentType("followup");
    setDescription("");
    setSystemPrompt("");
    setProvider("auto");
    setRequiresApproval(false);
    setMaxSteps(3);
    setSelectedTools([]);
  };

  const startEdit = (d: AgentDefinition) => {
    setEditingId(d.id);
    setName(d.name);
    setSlug(d.slug);
    setSlugTouched(true);
    setAgentType(d.agent_type);
    setDescription(d.description || "");
    setSystemPrompt(d.system_prompt || "");
    setProvider(d.provider);
    setRequiresApproval(d.requires_approval);
    setMaxSteps(d.max_steps);
    setSelectedTools(d.tools || []);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const toggleTool = (key: string) => {
    setSelectedTools((prev) => (prev.includes(key) ? prev.filter((t) => t !== key) : [...prev, key]));
  };

  const saveDefinition = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setStatus(null);
    try {
      const finalSlug = slugTouched && slug ? slug : slugify(name);
      const payload = {
        name: name.trim(),
        slug: finalSlug,
        agent_type: agentType.trim() || "custom",
        description: description.trim() || null,
        system_prompt: systemPrompt.trim() || null,
        provider,
        requires_approval: requiresApproval,
        max_steps: maxSteps,
        tools: selectedTools,
      };
      const res = await fetchWithAuth(
        editingId ? `${API_BASE}/agents/definitions/${editingId}` : `${API_BASE}/agents/definitions`,
        {
          method: editingId ? "PATCH" : "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(editingId ? { ...payload, slug: undefined } : payload),
        },
      );
      if (!res.ok) {
        setError(await readError(res, "Could not save the agent."));
        return;
      }
      const saved: AgentDefinition = await res.json();
      setStatus(editingId ? `Agent "${saved.name}" updated.` : `Agent "${saved.name}" created.`);
      resetForm();
      setRunDefinitionId(saved.id);
      await load();
    } finally {
      setBusy(false);
    }
  };

  const deleteDefinition = async (d: AgentDefinition) => {
    setBusy(true);
    setError(null);
    try {
      const res = await fetchWithAuth(`${API_BASE}/agents/definitions/${d.id}`, { method: "DELETE" });
      if (!res.ok) {
        setError(await readError(res, "Could not delete the agent."));
        return;
      }
      setStatus(`Agent "${d.name}" deleted.`);
      if (runDefinitionId === d.id) setRunDefinitionId("");
      if (editingId === d.id) resetForm();
      await load();
    } finally {
      setBusy(false);
    }
  };

  const runAgent = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setStatus(null);
    setRunResult(null);
    try {
      let parsed: Record<string, any> = {};
      if (runParams.trim()) {
        try {
          parsed = JSON.parse(runParams);
        } catch {
          setError("Action parameters must be valid JSON. Example: {\"title\": \"Call buyer\"}");
          return;
        }
      }
      const body: Record<string, any> = {
        prompt: runPrompt.trim(),
        actions: runAction ? [{ action: runAction, parameters: parsed }] : [],
      };
      if (runLeadId.trim()) body.target_lead_id = runLeadId.trim();
      const res = await fetchWithAuth(`${API_BASE}/agents/definitions/${runDefinitionId}/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        setError(await readError(res, "The agent run was refused."));
        return;
      }
      setRunResult(await res.json());
      await load();
    } finally {
      setBusy(false);
    }
  };

  const decideApproval = async (id: string, approve: boolean) => {
    setBusy(true);
    setError(null);
    try {
      const res = await fetchWithAuth(`${API_BASE}/agents/approvals/${id}/${approve ? "approve" : "reject"}`, { method: "POST" });
      if (!res.ok) {
        setError(await readError(res, "Could not record the approval decision."));
        return;
      }
      setStatus(approve ? "Action approved and executed." : "Action rejected.");
      await load();
    } finally {
      setBusy(false);
    }
  };

  const runTarget = definitions.find((d) => d.id === runDefinitionId) || null;

  return (
    <div style={{ padding: "28px 32px", maxWidth: 1200, margin: "0 auto" }}>
      <div style={{ marginBottom: 22 }}>
        <h1 style={{ fontSize: 24, fontWeight: 700, margin: "0 0 6px 0", color: "var(--ip-ink)" }}>AI Agents</h1>
        <p style={{ margin: 0, fontSize: 14, color: "var(--ip-muted)" }}>
          Configure agents, choose which real workspace actions they can run, require human approval for changes, and read every action log.
        </p>
      </div>

      {error && <div style={{ ...card, background: "#fee2e2", color: "#991b1b", borderColor: "#fecaca" }}>{error}</div>}
      {status && <div style={{ ...card, background: "var(--ip-success-soft)", color: "var(--ip-success)" }}>{status}</div>}

      <div style={card}>
        <h3 style={{ margin: "0 0 12px 0", fontSize: 17, fontWeight: 700, color: "var(--ip-ink)" }}>
          {editingId ? "Edit agent" : "Create an agent"}
        </h3>
        <form onSubmit={saveDefinition} style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
          <div>
            <label style={label}>Name *</label>
            <input
              style={input}
              required
              value={name}
              onChange={(e) => { setName(e.target.value); if (!slugTouched && !editingId) setSlug(slugify(e.target.value)); }}
              placeholder="Deal follow-up agent"
            />
          </div>
          <div>
            <label style={label}>Slug (letters, numbers, dashes) *</label>
            <input
              style={input}
              required
              disabled={!!editingId}
              value={slug}
              onChange={(e) => { setSlug(e.target.value); setSlugTouched(true); }}
              placeholder="deal-followup-agent"
            />
          </div>
          <div>
            <label style={label}>Agent type</label>
            <select style={input} value={agentType} onChange={(e) => setAgentType(e.target.value)}>
              <option value="followup">Follow-up</option>
              <option value="sales">Sales</option>
              <option value="prospecting">Prospecting</option>
              <option value="support">Support</option>
              <option value="analyst">Analyst</option>
              <option value="custom">Custom</option>
            </select>
          </div>
          <div>
            <label style={label}>Provider</label>
            <select style={input} value={provider} onChange={(e) => setProvider(e.target.value)}>
              <option value="auto">Auto (workspace default)</option>
              <option value="openai">OpenAI</option>
              <option value="anthropic">Anthropic</option>
              <option value="gemini">Gemini</option>
              <option value="local">Local / rules only</option>
            </select>
          </div>
          <div style={{ gridColumn: "1 / -1" }}>
            <label style={label}>System prompt</label>
            <textarea style={{ ...input, minHeight: 70 }} value={systemPrompt} onChange={(e) => setSystemPrompt(e.target.value)} placeholder="Instructions for this agent." />
          </div>
          <div style={{ gridColumn: "1 / -1" }}>
            <label style={label}>Enabled actions (the agent can run only these)</label>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 8 }}>
              {actions.map((a) => (
                <label key={a.key} style={{ display: "flex", gap: 8, alignItems: "flex-start", padding: 10, background: "var(--ip-paper)", borderRadius: 8, fontSize: 12.5, cursor: "pointer" }}>
                  <input type="checkbox" checked={selectedTools.includes(a.key)} onChange={() => toggleTool(a.key)} style={{ marginTop: 2 }} />
                  <span>
                    <strong>{a.name}</strong> <span style={{ color: "var(--ip-muted)" }}>({a.key})</span>
                    <div style={{ color: "var(--ip-muted)" }}>{a.description}</div>
                  </span>
                </label>
              ))}
            </div>
          </div>
          <div>
            <label style={label}>Max actions per run</label>
            <input style={input} type="number" min={1} max={10} value={maxSteps} onChange={(e) => setMaxSteps(Math.max(1, Math.min(10, Number(e.target.value) || 1)))} />
          </div>
          <div style={{ display: "flex", alignItems: "end", gap: 16 }}>
            <label style={{ display: "flex", gap: 6, alignItems: "center", fontSize: 13 }}>
              <input type="checkbox" checked={requiresApproval} onChange={(e) => setRequiresApproval(e.target.checked)} />
              Require manager approval before actions run
            </label>
          </div>
          <div style={{ gridColumn: "1 / -1", display: "flex", gap: 10 }}>
            <button type="submit" style={primary} disabled={busy}>{editingId ? "Save changes" : "Create agent"}</button>
            {editingId && <button type="button" style={ghost} onClick={resetForm}>Cancel edit</button>}
          </div>
        </form>
      </div>

      <div style={card}>
        <h3 style={{ margin: "0 0 12px 0", fontSize: 17, fontWeight: 700, color: "var(--ip-ink)" }}>Configured agents ({definitions.length})</h3>
        {loading && <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>Loading agents...</div>}
        {!loading && definitions.length === 0 && <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>No agents yet. Create one above.</div>}
        {definitions.map((d) => (
          <div key={d.id} style={{ padding: 14, background: "var(--ip-paper)", borderRadius: 10, marginBottom: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
              <div>
                <strong style={{ fontSize: 14 }}>{d.name}</strong>{" "}
                <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>({d.slug})</span>{" "}
                {badge(d.is_active ? "#059669" : "#64748b", d.is_active ? "active" : "inactive")}{" "}
                {d.requires_approval && badge("#b45309", "needs approval")}
                <div style={{ fontSize: 12.5, color: "var(--ip-muted)", marginTop: 4 }}>
                  Type: {d.agent_type} · Provider: {d.provider} · Max actions: {d.max_steps}
                </div>
                <div style={{ fontSize: 12.5, color: "var(--ip-muted)", marginTop: 2 }}>
                  Actions: {d.tools.length ? d.tools.join(", ") : "none"}
                </div>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" style={ghost} onClick={() => { setRunDefinitionId(d.id); setRunAction(d.tools[0] || ""); }}>Select for run</button>
                <button type="button" style={ghost} onClick={() => startEdit(d)}>Edit</button>
                <button type="button" style={danger} disabled={busy} onClick={() => deleteDefinition(d)}>Delete</button>
              </div>
            </div>
          </div>
        ))}
      </div>

      <div style={card}>
        <h3 style={{ margin: "0 0 12px 0", fontSize: 17, fontWeight: 700, color: "var(--ip-ink)" }}>Run an agent</h3>
        {definitions.length === 0 ? (
          <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>Create an agent first.</div>
        ) : (
          <form onSubmit={runAgent} style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <div>
              <label style={label}>Agent</label>
              <select style={input} value={runDefinitionId} onChange={(e) => setRunDefinitionId(e.target.value)}>
                {definitions.map((d) => <option key={d.id} value={d.id}>{d.name}{d.requires_approval ? " (needs approval)" : ""}</option>)}
              </select>
            </div>
            <div>
              <label style={label}>Optional lead ID (for lead actions)</label>
              <input style={input} value={runLeadId} onChange={(e) => setRunLeadId(e.target.value)} placeholder="Lead UUID" />
            </div>
            <div style={{ gridColumn: "1 / -1" }}>
              <label style={label}>Prompt *</label>
              <input style={input} required value={runPrompt} onChange={(e) => setRunPrompt(e.target.value)} placeholder="What should the agent do?" />
            </div>
            <div>
              <label style={label}>Action to run (optional)</label>
              <select style={input} value={runAction} onChange={(e) => setRunAction(e.target.value)}>
                <option value="">No action (prompt only)</option>
                {(runTarget?.tools || []).map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </div>
            <div>
              <label style={label}>Action parameters (JSON)</label>
              <input style={input} value={runParams} onChange={(e) => setRunParams(e.target.value)} placeholder='{"title": "Call buyer"}' />
            </div>
            <div style={{ gridColumn: "1 / -1" }}>
              <button type="submit" style={primary} disabled={busy || !runDefinitionId}>{busy ? "Running..." : "Run agent"}</button>
            </div>
          </form>
        )}
        {runResult && (
          <div style={{ marginTop: 14, padding: 14, background: "var(--ip-paper)", borderRadius: 10, fontSize: 13 }}>
            <div><strong>Run status:</strong> {badge(runResult.status === "completed" ? "#059669" : runResult.status === "pending_approval" ? "#b45309" : "#b91c1c", runResult.status.replace("_", " "))} · {runResult.tokens_used} tokens</div>
            <div style={{ marginTop: 6, color: "var(--ip-muted)" }}>{runResult.summary}</div>
            {runResult.results.map((r, idx) => (
              <div key={idx} style={{ marginTop: 8, padding: 10, background: "var(--ip-surface)", borderRadius: 8 }}>
                <strong>{r.action}</strong> · {r.status.replace("_", " ")}
                {r.error && <div style={{ color: "#991b1b" }}>{r.error}</div>}
                {r.result && <pre style={{ margin: "6px 0 0 0", fontSize: 11.5, whiteSpace: "pre-wrap", wordBreak: "break-word" }}>{JSON.stringify(r.result, null, 2)}</pre>}
              </div>
            ))}
          </div>
        )}
      </div>

      <div style={card}>
        <h3 style={{ margin: "0 0 12px 0", fontSize: 17, fontWeight: 700, color: "var(--ip-ink)" }}>Approvals ({approvals.length})</h3>
        {approvals.length === 0 && <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>No approval requests.</div>}
        {approvals.map((a) => (
          <div key={a.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, padding: "10px 12px", background: "var(--ip-paper)", borderRadius: 8, marginBottom: 8, flexWrap: "wrap" }}>
            <div style={{ fontSize: 13 }}>
              <strong>{a.action_type}</strong> · {badge(a.status === "approved" ? "#059669" : a.status === "rejected" ? "#b91c1c" : "#b45309", a.status)}
              <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>
                {a.created_at ? new Date(a.created_at).toLocaleString() : ""} · {JSON.stringify(a.payload).slice(0, 160)}
              </div>
            </div>
            {a.status === "pending" && (
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" style={primary} disabled={busy} onClick={() => decideApproval(a.id, true)}>Approve</button>
                <button type="button" style={danger} disabled={busy} onClick={() => decideApproval(a.id, false)}>Reject</button>
              </div>
            )}
          </div>
        ))}
      </div>

      <div style={card}>
        <h3 style={{ margin: "0 0 12px 0", fontSize: 17, fontWeight: 700, color: "var(--ip-ink)" }}>Recent action logs ({logs.length})</h3>
        {logs.length === 0 && <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>No actions have run yet.</div>}
        {logs.map((l) => (
          <div key={l.id} style={{ fontSize: 12.5, padding: "8px 0", borderBottom: "1px solid var(--ip-line)" }}>
            <strong>{l.action_type}</strong> · {badge(l.status === "completed" ? "#059669" : l.status === "failed" ? "#b91c1c" : "#b45309", l.status.replace("_", " "))}
            {l.target_entity_id ? ` · target ${l.target_entity_id}` : ""}
            <span style={{ color: "var(--ip-muted)" }}> · {l.created_at ? new Date(l.created_at).toLocaleString() : ""}</span>
            {l.error && <div style={{ color: "#991b1b" }}>{l.error}</div>}
          </div>
        ))}
      </div>
    </div>
  );
}
