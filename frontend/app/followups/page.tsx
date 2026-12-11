"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import OutreachWorkspace from "../../components/outreach-workspace";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";
import UiIcon from "../../components/ui-icon";

const API_BASE = getApiBase();

interface FollowupItem {
 id: string;
 title: string;
 description?: string | null;
 status: "open" | "done" | "cancelled";
 priority: "high" | "medium" | "low";
 due_at?: string | null;
 lead_id?: string | null;
 contact_id?: string | null;
 opportunity_id?: string | null;
 company_name?: string | null;
 lifecycle_stage?: string | null;
 is_customer?: boolean;
 contact_name?: string | null;
 contact_title?: string | null;
 contact_phone?: string | null;
 contact_email?: string | null;
 completed_at?: string | null;
 created_at: string;
}

export default function FollowupsPage() {
 const { fetchWithAuth, organization, token } = useAuth();
 const [activeTab, setActiveTab] = useState<"queue" | "sequences">("queue");
 const [tasks, setTasks] = useState<FollowupItem[]>([]);
 const [loading, setLoading] = useState<boolean>(true);
 const [statusFilter, setStatusFilter] = useState<"all" | "open" | "today" | "overdue" | "done">("open");
 const [searchQuery, setSearchQuery] = useState<string>("");
 const [statusNotice, setStatusNotice] = useState<string | null>(null);

  // New follow-up schedule modal state
 const [showScheduleModal, setShowScheduleModal] = useState<boolean>(false);
 const [newTitle, setNewTitle] = useState("");
 const [newDesc, setNewDesc] = useState("");
 const [newPriority, setNewPriority] = useState<"high" | "medium" | "low">("high");
 const [newDueAt, setNewDueAt] = useState("");
 const [isSubmitting, setIsSubmitting] = useState(false);

 const loadTasks = async () => {
 try {
 const res = await fetchWithAuth(`${API_BASE}/crm/tasks`);
 if (res.ok) {
 const data = await res.json();
 setTasks(Array.isArray(data) ? data : []);
 }
 } catch {
      // quiet fallback
 } finally {
 setLoading(false);
 }
 };

 useEffect(() => {
 loadTasks();
 }, [organization?.id, token]);

 const handleCompleteTask = async (taskId: string) => {
 try {
 const res = await fetchWithAuth(`${API_BASE}/crm/tasks/${taskId}/complete`, {
 method: "POST",
 });
 if (res.ok) {
 setStatusNotice("✓ Follow-up marked as completed and logged to CRM timeline.");
 loadTasks();
 }
 } catch {
 setStatusNotice("Failed to complete task.");
 } finally {
 setTimeout(() => setStatusNotice(null), 3500);
 }
 };

 const handleScheduleTask = async (e: React.FormEvent) => {
 e.preventDefault();
 if (!newTitle.trim()) return;
 setIsSubmitting(true);
 try {
 const res = await fetchWithAuth(`${API_BASE}/crm/tasks`, {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({
 title: newTitle.trim(),
 description: newDesc.trim() || null,
 priority: newPriority,
 due_at: newDueAt ? new Date(newDueAt).toISOString() : null,
 }),
 });
 if (res.ok) {
 setStatusNotice("✓ New revenue follow-up scheduled successfully.");
 setShowScheduleModal(false);
 setNewTitle("");
 setNewDesc("");
 setNewPriority("high");
 setNewDueAt("");
 loadTasks();
 }
 } catch {
 setStatusNotice("Failed to schedule follow-up.");
 } finally {
 setIsSubmitting(false);
 setTimeout(() => setStatusNotice(null), 3500);
 }
 };

 const now = new Date();
 const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
 const endOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 23, 59, 59);

 const overdueCount = tasks.filter((t) => t.status === "open" && t.due_at && new Date(t.due_at) < now).length;
 const todayCount = tasks.filter((t) => {
 if (t.status !== "open" || !t.due_at) return false;
 const d = new Date(t.due_at);
 return d >= startOfToday && d <= endOfToday;
 }).length;
 const openCount = tasks.filter((t) => t.status === "open").length;
 const completedCount = tasks.filter((t) => t.status === "done").length;

 const filteredTasks = tasks.filter((t) => {
 if (statusFilter === "open" && t.status !== "open") return false;
 if (statusFilter === "done" && t.status !== "done") return false;
 if (statusFilter === "overdue") {
 if (t.status !== "open" || !t.due_at || new Date(t.due_at) >= now) return false;
 }
 if (statusFilter === "today") {
 if (t.status !== "open" || !t.due_at) return false;
 const d = new Date(t.due_at);
 if (d < startOfToday || d > endOfToday) return false;
 }
 if (searchQuery.trim()) {
 const q = searchQuery.toLowerCase();
 const matchTitle = (t.title || "").toLowerCase().includes(q);
 const matchDesc = (t.description || "").toLowerCase().includes(q);
 const matchComp = (t.company_name || "").toLowerCase().includes(q);
 const matchContact = (t.contact_name || "").toLowerCase().includes(q);
 if (!matchTitle && !matchDesc && !matchComp && !matchContact) return false;
 }
 return true;
 });

 return (
    <div style={{ maxWidth: 1440, margin: "0 auto", padding: "24px 28px" }} className="anim-card-rise">
 {/* Top Banner */}
      <div style={{
 background: "#183C49",
 borderRadius: 16,
 padding: "24px 30px",
 color: "#ffffff",
 marginBottom: 24,
 boxShadow: "0 10px 25px -5px rgba(15, 23, 42, 0.25)",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 16,
 }}>
        <div style={{ maxWidth: 860 }}>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "3px 10px", borderRadius: 999, background: "rgba(99, 102, 241, 0.2)", border: "1px solid rgba(199, 210, 254, 0.3)", color: "#c7d2fe", fontSize: 11, fontWeight: 700, marginBottom: 6, textTransform: "uppercase", letterSpacing: "0.06em" }}>
            <span className="anim-live-blink" style={{ width: 6, height: 6, borderRadius: "50%", background: "#6366f1" }} />
 Revenue Operating System • Continuous Cadence Engine
          </div>
          <h1 style={{ fontSize: 24, fontWeight: 800, color: "#ffffff", margin: "0 0 6px 0", letterSpacing: "-0.02em" }}>
 Follow-up Command Center &amp; Sequences
          </h1>
          <p style={{ margin: 0, color: "#cbd5e1", fontSize: 13.5, lineHeight: 1.5 }}>
 Manage scheduled follow-ups across target prospect accounts, closed-won customer expansions, and automated multi-channel cadences in one unified workspace.
          </p>
        </div>

        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          <Link
 href="/omnichannel"
 style={{
 padding: "9px 16px",
 borderRadius: 8,
 background: "rgba(255, 255, 255, 0.1)",
 border: "1px solid rgba(255, 255, 255, 0.2)",
 color: "#ffffff",
 fontSize: 13,
 fontWeight: 700,
 textDecoration: "none",
 display: "flex",
 alignItems: "center",
 gap: 6,
 }}
 >
            <span><UiIcon name="chat" size={16} /></span> Open Omnichannel Inbox
          </Link>
          <button
 type="button"
 onClick={() => setShowScheduleModal(true)}
 style={{
 padding: "9px 18px",
 borderRadius: 8,
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 fontSize: 13,
 fontWeight: 700,
 cursor: "pointer",
 boxShadow: "0 4px 12px rgba(79, 70, 229, 0.35)",
 }}
 >
 + Schedule Follow-up
          </button>
        </div>
      </div>

 {/* Notifications */}
 {statusNotice && (
        <div style={{ padding: "10px 18px", borderRadius: 8, background: "var(--ip-success-soft)", border: "1px solid var(--ip-success-soft)", color: "var(--ip-success)", marginBottom: 20, fontSize: 13, fontWeight: 600, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <span>{statusNotice}</span>
          <button onClick={() => setStatusNotice(null)} style={{ background: "none", border: "none", color: "var(--ip-success)", cursor: "pointer", fontSize: 16 }}>✕</button>
        </div>
 )}

 {/* Metrics Row */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 14, marginBottom: 24 }}>
        <div style={{ background: "var(--ip-surface)", padding: "16px 20px", borderRadius: 12, border: "1px solid var(--ip-line)", boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)" }}>
          <span style={{ fontSize: 11, fontWeight: 800, color: overdueCount > 0 ? "#e11d48" : "#64748b", textTransform: "uppercase" }}>
 Overdue Attention
          </span>
          <div style={{ fontSize: 26, fontWeight: 800, color: overdueCount > 0 ? "#e11d48" : "#0f172a", marginTop: 4 }}>
 {overdueCount}
          </div>
          <small style={{ color: "var(--ip-muted)", fontSize: 11.5 }}>Requires immediate rep contact</small>
        </div>

        <div style={{ background: "var(--ip-surface)", padding: "16px 20px", borderRadius: 12, border: "1px solid var(--ip-line)", boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)" }}>
          <span style={{ fontSize: 11, fontWeight: 800, color: "var(--ip-primary)", textTransform: "uppercase" }}>
 Scheduled Today
          </span>
          <div style={{ fontSize: 26, fontWeight: 800, color: "var(--ip-ink)", marginTop: 4 }}>
 {todayCount}
          </div>
          <small style={{ color: "var(--ip-muted)", fontSize: 11.5 }}>Due before midnight</small>
        </div>

        <div style={{ background: "var(--ip-surface)", padding: "16px 20px", borderRadius: 12, border: "1px solid var(--ip-line)", boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)" }}>
          <span style={{ fontSize: 11, fontWeight: 800, color: "#059669", textTransform: "uppercase" }}>
 Active Queue
          </span>
          <div style={{ fontSize: 26, fontWeight: 800, color: "var(--ip-ink)", marginTop: 4 }}>
 {openCount}
          </div>
          <small style={{ color: "var(--ip-muted)", fontSize: 11.5 }}>Total pending across accounts</small>
        </div>

        <div style={{ background: "var(--ip-surface)", padding: "16px 20px", borderRadius: 12, border: "1px solid var(--ip-line)", boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)" }}>
          <span style={{ fontSize: 11, fontWeight: 800, color: "var(--ip-success)", textTransform: "uppercase" }}>
 Completed
          </span>
          <div style={{ fontSize: 26, fontWeight: 800, color: "var(--ip-ink)", marginTop: 4 }}>
 {completedCount}
          </div>
          <small style={{ color: "var(--ip-muted)", fontSize: 11.5 }}>Logged to CRM timeline</small>
        </div>
      </div>

 {/* Main Workspace Navigation Tabs */}
      <div style={{
 display: "flex",
 alignItems: "center",
 gap: 8,
 background: "var(--ip-surface)",
 padding: "6px 8px",
 borderRadius: 12,
 border: "1px solid var(--ip-line)",
 marginBottom: 24,
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)",
 }}>
        <button
 type="button"
 onClick={() => setActiveTab("queue")}
 style={{
 padding: "9px 22px",
 borderRadius: 8,
 border: "none",
 fontSize: 13.5,
 fontWeight: 700,
 cursor: "pointer",
 background: activeTab === "queue" ? "#0f172a" : "transparent",
 color: activeTab === "queue" ? "#ffffff" : "#475569",
 display: "flex",
 alignItems: "center",
 gap: 8,
 }}
 >
          <span><UiIcon name="bolt" size={16} /></span> Active Follow-up Queue ({openCount})
        </button>
        <button
 type="button"
 onClick={() => setActiveTab("sequences")}
 style={{
 padding: "9px 22px",
 borderRadius: 8,
 border: "none",
 fontSize: 13.5,
 fontWeight: 700,
 cursor: "pointer",
 background: activeTab === "sequences" ? "#4f46e5" : "transparent",
 color: activeTab === "sequences" ? "#ffffff" : "#475569",
 display: "flex",
 alignItems: "center",
 gap: 8,
 }}
 >
          <span><UiIcon name="inbox" size={16} /></span> Automated Email Sequences &amp; Mailboxes
        </button>
      </div>

 {/* TAB 1: ACTIVE FOLLOW-UP QUEUE */}
 {activeTab === "queue" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
 {/* Controls Bar */}
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
 {(["open", "today", "overdue", "done", "all"] as const).map((filterKey) => {
 const isSelected = statusFilter === filterKey;
 const labels: Record<string, string> = {
 open: `Open (${openCount})`,
 today: `Due Today (${todayCount})`,
 overdue: `Overdue (${overdueCount})`,
 done: `Completed (${completedCount})`,
 all: `All Tasks (${tasks.length})`,
 };
 return (
                  <button
 key={filterKey}
 type="button"
 onClick={() => setStatusFilter(filterKey)}
 style={{
 padding: "6px 14px",
 borderRadius: 20,
 fontSize: 12,
 fontWeight: 700,
 cursor: "pointer",
 border: isSelected ? "1px solid #4f46e5" : "1px solid #cbd5e1",
 background: isSelected ? "#eef2ff" : "#ffffff",
 color: isSelected ? "#4338ca" : "#334155",
 }}
 >
 {labels[filterKey]}
                  </button>
 );
 })}
            </div>

            <input
 placeholder="Search by company, title, or stakeholder..."
 value={searchQuery}
 onChange={(e) => setSearchQuery(e.target.value)}
 style={{
 padding: "7px 14px",
 borderRadius: 8,
 border: "1px solid var(--ip-line-strong)",
 fontSize: 12.5,
 width: 300,
 background: "var(--ip-surface)",
 }}
            />
          </div>

 {/* Follow-up Cards List */}
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
 {loading ? (
              <div style={{ textAlign: "center", padding: 40, color: "var(--ip-muted)" }}>Loading follow-up queue...</div>
 ) : filteredTasks.length > 0 ? (
 filteredTasks.map((t) => {
 const isOpen = t.status === "open";
 const isOverdue = isOpen && t.due_at && new Date(t.due_at) < now;

 return (
                  <div
 key={t.id}
 style={{
 background: isOpen ? "#ffffff" : "#f8fafc",
 border: isOverdue ? "1px solid #fecaca" : "1px solid #e2e8f0",
 borderRadius: 12,
 padding: "16px 20px",
 boxShadow: isOpen ? "0 1px 3px rgba(15, 23, 42, 0.04)" : "none",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 16,
 opacity: isOpen ? 1 : 0.7,
 }}
 >
                    <div style={{ flex: 1, minWidth: 320 }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
                        <span style={{
 fontSize: 10,
 fontWeight: 800,
 textTransform: "uppercase",
 padding: "2px 7px",
 borderRadius: 4,
 background: t.priority === "high" ? "#fee2e2" : "#f1f5f9",
 color: t.priority === "high" ? "#991b1b" : "#475569",
 }}>
 {t.priority}
                        </span>

 {t.is_customer ? (
                          <span style={{ fontSize: 10.5, fontWeight: 800, background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "2px 8px", borderRadius: 4, border: "1px solid var(--ip-success-soft)" }}>
 Customer Account
                          </span>
 ) : (
                          <span style={{ fontSize: 10.5, fontWeight: 800, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", padding: "2px 8px", borderRadius: 4, border: "1px solid var(--ip-line-strong)" }}>
 Prospect Lead
                          </span>
 )}

                        <span style={{
 fontSize: 10,
 fontWeight: 700,
 padding: "2px 6px",
 borderRadius: 4,
 background: isOpen ? (isOverdue ? "#fee2e2" : "#fef3c7") : "#ecfdf5",
 color: isOpen ? (isOverdue ? "#991b1b" : "#92400e") : "#065f46",
 }}>
 {isOpen ? (isOverdue ? "OVERDUE" : "PENDING") : "COMPLETED ✓"}
                        </span>
                      </div>

                      <div style={{ fontSize: 15, fontWeight: 800, color: "var(--ip-ink)", textDecoration: isOpen ? "none" : "line-through" }}>
 {t.title}
                      </div>

 {t.description && (
                        <div style={{ fontSize: 13, color: "var(--ip-muted)", marginTop: 3 }}>{t.description}</div>
 )}

                      <div style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap", marginTop: 8, fontSize: 12, color: "var(--ip-muted)" }}>
                        <div>
                          <strong> {t.company_name || "Enterprise Account"}</strong>
                        </div>
 {t.contact_name && (
                          <div>
 Stakeholder: <strong>{t.contact_name}</strong> {t.contact_title && `(${t.contact_title})`}
                          </div>
 )}
 {t.due_at && (
                          <div style={{ color: isOverdue ? "#e11d48" : "#475569", fontWeight: isOverdue ? 700 : 500 }}>
 Due: {new Date(t.due_at).toLocaleDateString([], { month: "short", day: "numeric" })} at {new Date(t.due_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                          </div>
 )}
                      </div>
                    </div>

 {/* Action Bar */}
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <Link
 href="/omnichannel"
 style={{
 padding: "7px 14px",
 borderRadius: 6,
 background: "var(--ip-success-soft)",
 color: "var(--ip-success)",
 border: "1px solid var(--ip-success-soft)",
 fontSize: 12,
 fontWeight: 700,
 textDecoration: "none",
 display: "flex",
 alignItems: "center",
 gap: 4,
 }}
 >
                        <span><UiIcon name="chat" size={16} /></span> WhatsApp / Thread
                      </Link>

                      <Link
 href="/telephony"
 style={{
 padding: "7px 14px",
 borderRadius: 6,
 background: "#e0f2fe",
 color: "#0369a1",
 border: "1px solid #bae6fd",
 fontSize: 12,
 fontWeight: 700,
 textDecoration: "none",
 display: "flex",
 alignItems: "center",
 gap: 4,
 }}
 >
                        <span><UiIcon name="phone" size={16} /></span> Call
                      </Link>

 {isOpen && (
                        <button
 type="button"
 onClick={() => handleCompleteTask(t.id)}
 style={{
 padding: "7px 16px",
 borderRadius: 6,
 background: "#059669",
 color: "#ffffff",
 border: "none",
 fontSize: 12,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 ✓ Complete
                        </button>
 )}
                    </div>
                  </div>
 );
 })
 ) : (
              <div style={{ textAlign: "center", padding: "50px 20px", background: "var(--ip-surface)", borderRadius: 12, border: "1px solid var(--ip-line)" }}>
                <div style={{ fontSize: 36, marginBottom: 12 }}><UiIcon name="spark" size={16} /></div>
                <strong style={{ fontSize: 16, color: "var(--ip-ink)", display: "block" }}>No follow-ups match this filter</strong>
                <p style={{ color: "var(--ip-muted)", fontSize: 13, margin: "6px 0 16px 0" }}>All customer checkpoints and lead outreach are on schedule.</p>
                <button
 type="button"
 onClick={() => setShowScheduleModal(true)}
 style={{ padding: "8px 18px", borderRadius: 6, background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", fontSize: 13, fontWeight: 700, cursor: "pointer" }}
 >
 + Schedule Follow-up
                </button>
              </div>
 )}
          </div>
        </div>
 )}

 {/* TAB 2: AUTOMATED OUTREACH SEQUENCES */}
 {activeTab === "sequences" && (
        <div style={{ background: "var(--ip-surface)", borderRadius: 14, border: "1px solid var(--ip-line)", padding: 20 }}>
          <OutreachWorkspace />
        </div>
 )}

 {/* SCHEDULE FOLLOW-UP MODAL */}
 {showScheduleModal && (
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
          <form
 onSubmit={handleScheduleTask}
 style={{
 background: "var(--ip-surface)",
 borderRadius: 14,
 padding: 24,
 maxWidth: 480,
 width: "100%",
 boxShadow: "0 20px 25px -5px rgba(0, 0, 0, 0.2)",
 }}
 className="anim-card-rise"
 >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ fontSize: 20 }}><UiIcon name="clock" size={16} /></span>
                <strong style={{ fontSize: 17, color: "var(--ip-ink)" }}>Schedule Revenue Follow-up</strong>
              </div>
              <button
 type="button"
 onClick={() => setShowScheduleModal(false)}
 style={{ background: "none", border: "none", fontSize: 18, color: "var(--ip-muted)", cursor: "pointer" }}
 >
 ✕
              </button>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div>
                <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 4 }}>
 Follow-up Action / Title *
                </label>
                <input
 required
 placeholder="e.g. WhatsApp Followup: Send revised CPQ quote &amp; GST breakdown"
 value={newTitle}
 onChange={(e) => setNewTitle(e.target.value)}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                />
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                <div>
                  <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 4 }}>
 Priority
                  </label>
                  <select
 value={newPriority}
 onChange={(e) => setNewPriority(e.target.value as any)}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13, background: "var(--ip-surface)" }}
 >
                    <option value="high"> High Priority</option>
                    <option value="medium"> Medium Priority</option>
                    <option value="low"> Low Priority</option>
                  </select>
                </div>

                <div>
                  <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 4 }}>
 Due Date &amp; Time
                  </label>
                  <input
 type="datetime-local"
 value={newDueAt}
 onChange={(e) => setNewDueAt(e.target.value)}
 style={{ width: "100%", padding: "7px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 12 }}
                  />
                </div>
              </div>

              <div>
                <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 4 }}>
 Follow-up Context / Remarks
                </label>
                <textarea
 rows={2}
 placeholder="Notes, required documents, or discussion agenda..."
 value={newDesc}
 onChange={(e) => setNewDesc(e.target.value)}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 12.5 }}
                />
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 10 }}>
                <button
 type="button"
 onClick={() => setShowScheduleModal(false)}
 style={{ padding: "8px 16px", borderRadius: 6, background: "var(--ip-surface-2)", border: "1px solid var(--ip-line-strong)", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
 >
 Cancel
                </button>
                <button
 type="submit"
 disabled={isSubmitting}
 style={{ padding: "8px 20px", borderRadius: 6, background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", fontSize: 13, fontWeight: 700, cursor: "pointer" }}
 >
 {isSubmitting ? "Scheduling..." : "Schedule Follow-up"}
                </button>
              </div>
            </div>
          </form>
        </div>
 )}
    </div>
 );
}
