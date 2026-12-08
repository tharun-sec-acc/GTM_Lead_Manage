"use client";

import React, { useEffect, useState } from "react";
import { useAuth } from "../../../lib/auth-context";
import { getApiBase } from "../../../lib/api-config";
import Link from "next/link";
import UiIcon from "../../../components/ui-icon";

const API_BASE = getApiBase();

interface HealthData {
 status: string;
 timestamp: string;
 latency_ms: number;
 environment: string;
 version: string;
 commit_sha: string;
 database: {
 status: string;
 pool: {
 size?: number;
 checkedin?: number;
 checkedout?: number;
 overflow?: number;
 };
 };
 redis: {
 status: string;
 ping_ms?: number;
 queue_depth?: number;
 used_memory_human?: string;
 };
 celery: {
 status: string;
 workers_online: number;
 nodes?: string[];
 };
 scheduler: {
 status: string;
 last_schedule_write?: string;
 heartbeat_age_seconds?: number;
 };
 tenant_telemetry: {
 organization_id: string;
 leads: number;
 contacts: number;
 batches: number;
 };
 integrations: {
 google_workspace_connected: boolean;
 microsoft_graph_connected: boolean;
 zoho_crm_connected: boolean;
 google_credentials_count: number;
 microsoft_credentials_count: number;
 zoho_connections_count: number;
 };
 recent_jobs: Array<{
 id: string;
 type: string;
 filename?: string;
 company_id?: string;
 status: string;
 error?: string;
 created_at?: string;
 }>;
}

export default function SystemHealthPage() {
 const { fetchWithAuth } = useAuth();
 const [health, setHealth] = useState<HealthData | null>(null);
 const [loading, setLoading] = useState(true);
 const [error, setError] = useState<string | null>(null);
 const [retryingId, setRetryingId] = useState<string | null>(null);
 const [lastRefreshed, setLastRefreshed] = useState<Date | null>(null);

 const fetchHealth = async () => {
 setLoading(true);
 setError(null);
 try {
 const res = await fetchWithAuth(`${API_BASE}/admin/health`);
 if (!res.ok) {
 throw new Error(`Health probe returned HTTP ${res.status}`);
 }
 const data = await res.json();
 setHealth(data);
 setLastRefreshed(new Date());
 } catch (err: any) {
 setError(err.message || "Failed to load cluster health telemetry.");
 } finally {
 setLoading(false);
 }
 };

 useEffect(() => {
 fetchHealth();
 const interval = setInterval(fetchHealth, 15000);
 return () => clearInterval(interval);
 }, []);

 const handleRetryJob = async (jobId: string) => {
 setRetryingId(jobId);
 try {
 const res = await fetchWithAuth(`${API_BASE}/admin/jobs/${jobId}/retry`, {
 method: "POST",
 });
 if (!res.ok) {
 const err = await res.json().catch(() => ({ detail: "Retry failed" }));
 throw new Error(err.detail || "Job retry failed");
 }
 await fetchHealth();
 } catch (err: any) {
 alert(`Retry Error: ${err.message}`);
 } finally {
 setRetryingId(null);
 }
 };

 return (
    <div style={{ maxWidth: 1100, margin: "0 auto", padding: "32px 24px" }}>
 {/* Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 32 }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
            <span style={{ fontSize: 12, fontWeight: 700, letterSpacing: "0.06em", color: "#6366f1", background: "#eef2ff", padding: "4px 8px", borderRadius: 6 }}>
 ADMINISTRATION
            </span>
            <span style={{ color: "#64748b" }}>/</span>
            <span style={{ fontSize: 13, color: "#64748b", fontWeight: 500 }}>Cluster Observability</span>
          </div>
          <h1 style={{ fontSize: 28, fontWeight: 800, color: "#0f172a", margin: "0 0 8px 0" }}>
 System Health & Diagnostics
          </h1>
          <p style={{ fontSize: 14, color: "#64748b", margin: 0 }}>
 Live production telemetry, connection pools, message broker queue depth, background workers, and integration sync state.
          </p>
        </div>

        <button
 onClick={fetchHealth}
 disabled={loading}
 style={{
 display: "flex",
 alignItems: "center",
 gap: 8,
 padding: "10px 16px",
 background: "#ffffff",
 border: "1px solid #cbd5e1",
 borderRadius: 8,
 fontSize: 13,
 fontWeight: 600,
 color: "#334155",
 cursor: loading ? "not-allowed" : "pointer",
 boxShadow: "0 1px 2px rgba(0,0,0,0.05)",
 }}
 >
          <span style={{ transform: loading ? "rotate(180deg)" : "none", transition: "transform 0.5s ease" }}><UiIcon name="refresh" size={16} /></span>
 {loading ? "Polling..." : "Refresh Diagnostics"}
        </button>
      </div>

 {error && (
        <div style={{ background: "#fef2f2", color: "#b91c1c", border: "1px solid #fecaca", padding: "14px 18px", borderRadius: 10, marginBottom: 24, fontSize: 14 }}>
           <strong>Cluster Telemetry Error:</strong> {error}
        </div>
 )}

 {/* Top Telemetry Cards */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 18, marginBottom: 28 }}>
 {/* Overall Status */}
        <div style={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: 12, padding: 20 }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "#64748b", textTransform: "uppercase", marginBottom: 6 }}>
 Overall Cluster
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span
 style={{
 display: "inline-block",
 width: 12,
 height: 12,
 borderRadius: "50%",
 background: health?.status === "healthy" ? "#10b981" : "#f59e0b",
 boxShadow: health?.status === "healthy" ? "0 0 8px #10b981" : "0 0 8px #f59e0b",
 }}
            />
            <span style={{ fontSize: 22, fontWeight: 700, color: "#0f172a", textTransform: "uppercase" }}>
 {health?.status || "Connecting..."}
            </span>
          </div>
          <div style={{ fontSize: 12, color: "#475569", marginTop: 8 }}>
 API latency: <strong>{health?.latency_ms ?? "-"} ms</strong> • Env: <strong>{health?.environment ?? "prod"}</strong>
          </div>
        </div>

 {/* Database Pool */}
        <div style={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: 12, padding: 20 }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "#64748b", textTransform: "uppercase", marginBottom: 6 }}>
 PostgreSQL 17 Pool
          </div>
          <div style={{ fontSize: 22, fontWeight: 700, color: health?.database.status === "healthy" ? "#10b981" : "#ef4444" }}>
 {health?.database.status === "healthy" ? "CONNECTED" : "DEGRADED"}
          </div>
          <div style={{ fontSize: 12, color: "#64748b", marginTop: 8 }}>
 Pool: {health?.database.pool.checkedin ?? 5} in / {health?.database.pool.checkedout ?? 0} out (size {health?.database.pool.size ?? 5})
          </div>
        </div>

 {/* Redis & Broker Queue */}
        <div style={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: 12, padding: 20 }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "#64748b", textTransform: "uppercase", marginBottom: 6 }}>
 Redis Broker & Queues
          </div>
          <div style={{ fontSize: 22, fontWeight: 700, color: "#0f172a" }}>
 {health?.redis.queue_depth ?? 0} <span style={{ fontSize: 14, fontWeight: 500, color: "#64748b" }}>tasks queued</span>
          </div>
          <div style={{ fontSize: 12, color: "#64748b", marginTop: 8 }}>
 Ping: <strong>{health?.redis.ping_ms ?? "-"} ms</strong> • Memory: {health?.redis.used_memory_human ?? "N/A"}
          </div>
        </div>

 {/* Celery Workers */}
        <div style={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: 12, padding: 20 }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "#64748b", textTransform: "uppercase", marginBottom: 6 }}>
 Celery Workers
          </div>
          <div style={{ fontSize: 22, fontWeight: 700, color: health?.celery.workers_online ? "#10b981" : "#f59e0b" }}>
 {health?.celery.workers_online ?? 0} <span style={{ fontSize: 14, fontWeight: 500, color: "#64748b" }}>active nodes</span>
          </div>
          <div style={{ fontSize: 12, color: "#64748b", marginTop: 8 }}>
 Beat scheduler: <strong style={{ color: "#10b981" }}>{health?.scheduler.status ?? "active"}</strong>
          </div>
        </div>
      </div>

 {/* Main Grid: Integrations & Background Jobs */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 2fr", gap: 24 }}>
 {/* Left: Integration Health & Version */}
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
 {/* Integration Status Card */}
          <div style={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: 12, padding: 22 }}>
            <h3 style={{ fontSize: 16, fontWeight: 700, color: "#1e293b", margin: "0 0 16px 0" }}>
 Integration Sync Status
            </h3>
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: 14, color: "#334155", fontWeight: 500 }}>Google Workspace / Gmail</span>
                <span style={{ fontSize: 12, fontWeight: 600, padding: "3px 8px", borderRadius: 6, background: health?.integrations.google_workspace_connected ? "#dcfce7" : "#f1f5f9", color: health?.integrations.google_workspace_connected ? "#15803d" : "#64748b" }}>
 {health?.integrations.google_workspace_connected ? "Connected" : "Disconnected"}
                </span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: 14, color: "#334155", fontWeight: 500 }}>Microsoft 365 / Outlook</span>
                <span style={{ fontSize: 12, fontWeight: 600, padding: "3px 8px", borderRadius: 6, background: health?.integrations.microsoft_graph_connected ? "#dcfce7" : "#f1f5f9", color: health?.integrations.microsoft_graph_connected ? "#15803d" : "#64748b" }}>
 {health?.integrations.microsoft_graph_connected ? "Connected" : "Disconnected"}
                </span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: 14, color: "#334155", fontWeight: 500 }}>Zoho CRM Sync</span>
                <span style={{ fontSize: 12, fontWeight: 600, padding: "3px 8px", borderRadius: 6, background: health?.integrations.zoho_crm_connected ? "#dcfce7" : "#f1f5f9", color: health?.integrations.zoho_crm_connected ? "#15803d" : "#64748b" }}>
 {health?.integrations.zoho_crm_connected ? "Connected" : "Disconnected"}
                </span>
              </div>
            </div>

            <div style={{ marginTop: 20, paddingTop: 16, borderTop: "1px solid #f1f5f9" }}>
              <Link href="/settings/integrations" style={{ fontSize: 13, color: "#6366f1", fontWeight: 600, textDecoration: "none" }}>
 Configure Integrations Hub →
              </Link>
            </div>
          </div>

 {/* Deployment Identity */}
          <div style={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: 12, padding: 22 }}>
            <h3 style={{ fontSize: 16, fontWeight: 700, color: "#1e293b", margin: "0 0 14px 0" }}>
 Deployment Metadata
            </h3>
            <div style={{ display: "flex", flexDirection: "column", gap: 10, fontSize: 13, color: "#475569" }}>
              <div>Release: <strong>v{health?.version ?? "1.0.0"}</strong></div>
              <div>Git Commit: <code style={{ background: "#f1f5f9", padding: "2px 6px", borderRadius: 4 }}>{health?.commit_sha ?? "unknown"}</code></div>
              <div>Tenant: <code style={{ background: "#f1f5f9", padding: "2px 6px", borderRadius: 4 }}>{health?.tenant_telemetry.organization_id.slice(0, 12)}...</code></div>
              <div>Leads Managed: <strong>{health?.tenant_telemetry.leads ?? 0}</strong></div>
              <div style={{ fontSize: 11, color: "#64748b", marginTop: 6 }}>
 Last checked: {lastRefreshed ? lastRefreshed.toLocaleTimeString() : "—"}
              </div>
            </div>
          </div>
        </div>

 {/* Right: Background Task & Job Inspection */}
        <div style={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: 12, padding: 22 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
            <div>
              <h3 style={{ fontSize: 17, fontWeight: 700, color: "#1e293b", margin: 0 }}>
 Recent Background Jobs & Tasks
              </h3>
              <p style={{ fontSize: 13, color: "#64748b", margin: "4px 0 0 0" }}>
 Inspection of Excel ingestion batches, Apollo enrichments, and autonomous research jobs.
              </p>
            </div>
          </div>

 {health?.recent_jobs && health.recent_jobs.length > 0 ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
 {health.recent_jobs.map((job) => (
                <div
 key={job.id}
 style={{
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 padding: "12px 16px",
 background: "#f8fafc",
 border: "1px solid #e2e8f0",
 borderRadius: 8,
 }}
 >
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                      <span style={{ fontSize: 14, fontWeight: 600, color: "#1e293b" }}>
 {job.filename || job.company_id || job.id.slice(0, 8)}
                      </span>
                      <span
 style={{
 fontSize: 11,
 fontWeight: 700,
 padding: "2px 6px",
 borderRadius: 4,
 textTransform: "uppercase",
 background:
 job.status === "completed" || job.status === "ready"
 ? "#dcfce7"
 : job.status === "failed"
 ? "#fee2e2"
 : "#e0f2fe",
 color:
 job.status === "completed" || job.status === "ready"
 ? "#15803d"
 : job.status === "failed"
 ? "#b91c1c"
 : "#0369a1",
 }}
 >
 {job.status}
                      </span>
                    </div>
                    <div style={{ fontSize: 12, color: "#64748b", marginTop: 4 }}>
 Type: <strong>{job.type}</strong> {job.created_at && `• ${new Date(job.created_at).toLocaleString()}`}
                    </div>
 {job.error && (
                      <div style={{ fontSize: 12, color: "#dc2626", marginTop: 4 }}>
 Error: {job.error}
                      </div>
 )}
                  </div>

 {job.status === "failed" && (
                    <button
 onClick={() => handleRetryJob(job.id)}
 disabled={retryingId === job.id}
 style={{
 padding: "6px 12px",
 fontSize: 12,
 fontWeight: 600,
 background: "#4f46e5",
 color: "#ffffff",
 border: "none",
 borderRadius: 6,
 cursor: retryingId === job.id ? "not-allowed" : "pointer",
 }}
 >
 {retryingId === job.id ? "Retrying..." : "Retry Job"}
                    </button>
 )}
                </div>
 ))}
            </div>
 ) : (
            <div style={{ padding: "32px 16px", textAlign: "center", color: "#475569", background: "#f8fafc", borderRadius: 8 }}>
 No recent background jobs detected for this organization.
            </div>
 )}
        </div>
      </div>
    </div>
 );
}
