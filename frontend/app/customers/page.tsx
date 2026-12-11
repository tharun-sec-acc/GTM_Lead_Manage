"use client";

import React, { useEffect, useState, useCallback } from "react";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";
import UiIcon from "../../components/ui-icon";
import ContactPanel from "../../components/contact-panel";

const API_BASE = getApiBase();

interface Message {
 id: string;
 sender_type: string;
 sender_email: string;
 body: string;
 is_internal: boolean;
 created_at: string;
}

interface Ticket {
 id: string;
 ticket_number: string;
 contact_email: string;
 contact_name?: string | null;
 contact_phone?: string | null;
 product_affected?: string | null;
 subject: string;
 description: string;
 category: string;
 priority: string;
 status: string;
 sla_due_at: string | null;
 resolved_at: string | null;
 csat_score: number | null;
 created_at: string;
 messages?: Message[];
}

interface TicketStats {
 total_tickets: number;
 open_tickets: number;
 in_progress_tickets: number;
 pending_tickets: number;
 resolved_tickets: number;
 closed_tickets: number;
 urgent_tickets: number;
 sla_breached_tickets: number;
 avg_csat_score: number;
 sla_compliance_pct: number;
}

interface CustomerHealth {
 id: string;
 lead_id: string;
 health_score: number;
 health_status: string;
 churn_risk_score: number;
 onboarding_pct: number;
 nps_score: number | null;
 notes: string | null;
}

export default function CustomersPage() {
 const { token, user } = useAuth();
 const [activeTab, setActiveTab] = useState<"tickets" | "health">("tickets");
 const [tickets, setTickets] = useState<Ticket[]>([]);
 const [healthRecords, setHealthRecords] = useState<CustomerHealth[]>([]);
 const [stats, setStats] = useState<TicketStats | null>(null);
 const [loading, setLoading] = useState<boolean>(true);

  // Search & Filter State
 const [searchQuery, setSearchQuery] = useState("");
 const [statusFilter, setStatusFilter] = useState("all");
 const [priorityFilter, setPriorityFilter] = useState("all");
 const [categoryFilter, setCategoryFilter] = useState("all");

  // Ticket Conversation Drawer State
 const [selectedTicket, setSelectedTicket] = useState<Ticket | null>(null);
 const [drawerLoading, setDrawerLoading] = useState(false);
 const [replyBody, setReplyBody] = useState("");
 const [isInternalNote, setIsInternalNote] = useState(false);
 const [sendingReply, setSendingReply] = useState(false);

  // New ticket modal state
 const [newTicketModal, setNewTicketModal] = useState<boolean>(false);
 const [contactName, setContactName] = useState("");
 const [contactEmail, setContactEmail] = useState("");
 const [contactPhone, setContactPhone] = useState("");
 const [productAffected, setProductAffected] = useState("Sarvam Voice Calling");
 const [subject, setSubject] = useState("");
 const [description, setDescription] = useState("");
 const [priority, setPriority] = useState("medium");
 const [category, setCategory] = useState("technical");
 const [submitting, setSubmitting] = useState(false);
 const [kbQuestion, setKbQuestion] = useState("");
 const [kbAnswer, setKbAnswer] = useState<{ grounded: boolean; answer: string } | null>(null);
 const [supportAnalytics, setSupportAnalytics] = useState<{ fcr_rate_pct?: number; backlog_count?: number; sla_compliance_pct?: number } | null>(null);

 const headers = {
    "Content-Type": "application/json",
 ...(token ? { Authorization: `Bearer ${token}` } : {}),
 };

 const loadData = useCallback(async () => {
 setLoading(true);
 try {
 const queryParams = new URLSearchParams();
 if (searchQuery.trim()) queryParams.set("query", searchQuery.trim());
 if (statusFilter !== "all") queryParams.set("status", statusFilter);
 if (priorityFilter !== "all") queryParams.set("priority", priorityFilter);
 if (categoryFilter !== "all") queryParams.set("category", categoryFilter);

 const [tckRes, hlthRes, statsRes] = await Promise.all([
 fetch(`${API_BASE}/customers/tickets?${queryParams.toString()}`, { headers, credentials: "include" }),
 fetch(`${API_BASE}/customers/health`, { headers, credentials: "include" }),
 fetch(`${API_BASE}/customers/tickets/stats`, { headers, credentials: "include" }),
 ]);

 if (tckRes.ok) setTickets(await tckRes.json());
 if (hlthRes.ok) setHealthRecords(await hlthRes.json());
 if (statsRes.ok) setStats(await statsRes.json());
 } catch {
      // quiet fail
 } finally {
 setLoading(false);
 }
 }, [searchQuery, statusFilter, priorityFilter, categoryFilter, token]);

 useEffect(() => {
 loadData();
 }, [loadData]);

  // Open conversation drawer and load full messages thread
 const handleOpenTicket = async (ticket: Ticket) => {
 setSelectedTicket(ticket);
 setDrawerLoading(true);
 try {
 const res = await fetch(`${API_BASE}/customers/tickets/${ticket.id}`, { headers, credentials: "include" });
 if (res.ok) {
 const fullTicket: Ticket = await res.json();
 setSelectedTicket(fullTicket);
 }
 } catch {
      // quiet fail
 } finally {
 setDrawerLoading(false);
 }
 };

 const handleCreateTicket = async (e: React.FormEvent) => {
 e.preventDefault();
 setSubmitting(true);
 try {
 const res = await fetch(`${API_BASE}/customers/tickets`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 contact_name: contactName || null,
 contact_email: contactEmail,
 contact_phone: contactPhone || null,
 product_affected: productAffected,
 subject,
 description,
 priority,
 category,
 }),
 });
 if (res.ok) {
 setNewTicketModal(false);
 setContactName("");
 setContactEmail("");
 setContactPhone("");
 setSubject("");
 setDescription("");
 loadData();
 }
 } catch {
 alert("Failed to submit ticket");
 } finally {
 setSubmitting(false);
 }
 };

 const handleSendReply = async (e: React.FormEvent) => {
 e.preventDefault();
 if (!selectedTicket || !replyBody.trim()) return;

 setSendingReply(true);
 try {
 const res = await fetch(`${API_BASE}/customers/tickets/${selectedTicket.id}/messages`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 body: replyBody.trim(),
 is_internal: isInternalNote,
 }),
 });
 if (res.ok) {
 setReplyBody("");
 handleOpenTicket(selectedTicket);
 loadData();
 } else {
 alert("Failed to send message.");
 }
 } catch {
 alert("Error posting reply.");
 } finally {
 setSendingReply(false);
 }
 };

 const handleUpdateStatus = async (ticketId: string, newStatus: string) => {
 try {
 const res = await fetch(`${API_BASE}/customers/tickets/${ticketId}/status`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({ status: newStatus }),
 });
 if (res.ok) {
 const updated = await res.json();
 if (selectedTicket && selectedTicket.id === ticketId) {
 setSelectedTicket(updated);
 }
 loadData();
 }
 } catch {
 alert("Error updating status.");
 }
 };

 const handleResolveTicket = async (ticketId: string) => {
 try {
 const res = await fetch(`${API_BASE}/customers/tickets/${ticketId}/resolve?csat_score=5`, {
 method: "POST",
 headers,
 credentials: "include",
 });
 if (res.ok) {
 const resolved = await res.json();
 if (selectedTicket && selectedTicket.id === ticketId) {
 setSelectedTicket(resolved);
 }
 loadData();
 }
 } catch {
 alert("Error resolving ticket");
 }
 };

 return (
    <div style={{ padding: "28px 32px", maxWidth: 1280, margin: "0 auto", fontFamily: "inherit" }}>
 {/* Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 24 }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 4 }}>
            <h1 style={{ fontSize: 24, fontWeight: 700, margin: 0, color: "var(--ip-ink)" }}>
 Customer 360 & Traditional Support Desk
            </h1>
            <span style={{ fontSize: 11, fontWeight: 700, background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "2px 8px", borderRadius: 4 }}>
 ENTERPRISE DESK ACTIVE
            </span>
          </div>
          <p style={{ margin: 0, fontSize: 14, color: "var(--ip-muted)" }}>
 Omnichannel ticket queue, dual-notification email dispatch, SLA timers, customer health radar, and interactive CSAT.
          </p>
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <a
 href="/portals"
 target="_blank"
 rel="noreferrer"
 style={{
 textDecoration: "none",
 background: "var(--ip-surface)",
 color: "var(--ip-ink)",
 border: "1px solid var(--ip-line-strong)",
 padding: "9px 16px",
 borderRadius: 8,
 fontSize: 13,
 fontWeight: 600,
 display: "flex",
 alignItems: "center",
 gap: 6,
 }}
 >
 Client portal view <UiIcon name="arrowUpRight" size={12} />
          </a>
          <button
 onClick={() => setNewTicketModal(true)}
 style={{
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 padding: "9px 18px",
 borderRadius: 8,
 fontSize: 13,
 fontWeight: 700,
 cursor: "pointer",
 boxShadow: "0 4px 6px -1px rgba(79, 70, 229, 0.25)",
 }}
 >
 + Log Support Ticket
          </button>
        </div>
      </div>

 {/* KPI Metrics Ribbon */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 14, marginBottom: 24 }}>
        <div style={{ background: "var(--ip-surface)", padding: "16px 18px", borderRadius: 12, border: "1px solid var(--ip-line)" }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", textTransform: "uppercase" }}>Total Inquiries</div>
          <div style={{ fontSize: 26, fontWeight: 800, color: "var(--ip-ink)", marginTop: 4 }}>
 {stats?.total_tickets ?? tickets.length}
          </div>
        </div>

        <div style={{ background: "var(--ip-surface)", padding: "16px 18px", borderRadius: 12, border: "1px solid var(--ip-line)" }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "var(--ip-primary)", textTransform: "uppercase" }}>Open Tickets</div>
          <div style={{ fontSize: 26, fontWeight: 800, color: "var(--ip-primary)", marginTop: 4 }}>
 {stats?.open_tickets ?? tickets.filter((t) => t.status === "open").length}
          </div>
        </div>

        <div style={{ background: "var(--ip-surface)", padding: "16px 18px", borderRadius: 12, border: "1px solid var(--ip-line)" }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "#ea580c", textTransform: "uppercase" }}>In Progress</div>
          <div style={{ fontSize: 26, fontWeight: 800, color: "#ea580c", marginTop: 4 }}>
 {stats?.in_progress_tickets ?? tickets.filter((t) => t.status === "in_progress" || t.status === "pending").length}
          </div>
        </div>

        <div style={{ background: "var(--ip-surface)", padding: "16px 18px", borderRadius: 12, border: "1px solid var(--ip-line)" }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "#dc2626", textTransform: "uppercase" }}>SLA Breaches</div>
          <div style={{ fontSize: 26, fontWeight: 800, color: stats && stats.sla_breached_tickets > 0 ? "#dc2626" : "#059669", marginTop: 4 }}>
 {stats?.sla_breached_tickets ?? 0}
          </div>
        </div>

        <div style={{ background: "var(--ip-surface)", padding: "16px 18px", borderRadius: 12, border: "1px solid var(--ip-line)" }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "#059669", textTransform: "uppercase" }}>SLA Compliance</div>
          <div style={{ fontSize: 26, fontWeight: 800, color: "#059669", marginTop: 4 }}>
 {stats?.sla_compliance_pct ?? 100}%
          </div>
        </div>

        <div style={{ background: "var(--ip-surface)", padding: "16px 18px", borderRadius: 12, border: "1px solid var(--ip-line)" }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "#d97706", textTransform: "uppercase" }}>Avg CSAT Rating</div>
          <div style={{ fontSize: 26, fontWeight: 800, color: "#d97706", marginTop: 4 }}>
 {stats?.avg_csat_score ? `${stats.avg_csat_score} ` : "5.0 "}
          </div>
        </div>
      </div>

      <div style={{ marginBottom: 24, maxWidth: 520 }}>
        <ContactPanel compact />
      </div>

 {/* Tabs */}
      <div style={{ display: "flex", gap: 8, borderBottom: "1px solid var(--ip-line)", marginBottom: 20 }}>
        <button
 onClick={() => setActiveTab("tickets")}
 style={{
 padding: "10px 18px",
 border: "none",
 background: "none",
 cursor: "pointer",
 fontSize: 14,
 fontWeight: activeTab === "tickets" ? 700 : 500,
 color: activeTab === "tickets" ? "#4f46e5" : "#64748b",
 borderBottom: activeTab === "tickets" ? "2px solid #4f46e5" : "2px solid transparent",
 }}
 >
 Support Tickets Queue ({tickets.length})
        </button>
        <button
 onClick={() => setActiveTab("health")}
 style={{
 padding: "10px 18px",
 border: "none",
 background: "none",
 cursor: "pointer",
 fontSize: 14,
 fontWeight: activeTab === "health" ? 700 : 500,
 color: activeTab === "health" ? "#4f46e5" : "#64748b",
 borderBottom: activeTab === "health" ? "2px solid #4f46e5" : "2px solid transparent",
 }}
 >
 Customer Health Radar ({healthRecords.length})
        </button>
      </div>

 {/* Tickets Tab View */}
 {activeTab === "tickets" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
 {/* Search & Filter Bar */}
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: "14px 18px", display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", gap: 10, flex: 1, minWidth: 260 }}>
              <input
 type="text"
 placeholder="Search ticket #, subject, customer email, keyword..."
 value={searchQuery}
 onChange={(e) => setSearchQuery(e.target.value)}
 style={{ flex: 1, padding: "8px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
              />
            </div>

 {/* Status Pills */}
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
 {["all", "open", "in_progress", "pending", "resolved", "closed"].map((st) => (
                <button
 key={st}
 onClick={() => setStatusFilter(st)}
 style={{
 padding: "5px 12px",
 borderRadius: 20,
 fontSize: 12,
 fontWeight: statusFilter === st ? 700 : 500,
 background: statusFilter === st ? "#4f46e5" : "#f1f5f9",
 color: statusFilter === st ? "#ffffff" : "#475569",
 border: "none",
 cursor: "pointer",
 textTransform: "capitalize",
 }}
 >
 {st.replace("_", " ")}
                </button>
 ))}
            </div>

 {/* Priority & Category Dropdowns */}
            <div style={{ display: "flex", gap: 8 }}>
              <select
 value={priorityFilter}
 onChange={(e) => setPriorityFilter(e.target.value)}
 style={{ padding: "6px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 12.5 }}
 >
                <option value="all">All Priorities</option>
                <option value="urgent">Urgent</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>

              <select
 value={categoryFilter}
 onChange={(e) => setCategoryFilter(e.target.value)}
 style={{ padding: "6px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 12.5 }}
 >
                <option value="all">All Categories</option>
                <option value="technical">Technical</option>
                <option value="billing">Billing</option>
                <option value="bug">Bug</option>
                <option value="feature_request">Feature Request</option>
                <option value="account">Account</option>
              </select>
            </div>
          </div>

 {/* Table */}
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, overflow: "hidden" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left", fontSize: 13 }}>
              <thead>
                <tr style={{ background: "var(--ip-paper)", borderBottom: "1px solid var(--ip-line)", color: "var(--ip-muted)", fontWeight: 600 }}>
                  <th style={{ padding: "12px 16px" }}>Ticket #</th>
                  <th style={{ padding: "12px 16px" }}>Requester & Subject</th>
                  <th style={{ padding: "12px 16px" }}>Product</th>
                  <th style={{ padding: "12px 16px" }}>Category</th>
                  <th style={{ padding: "12px 16px" }}>Priority</th>
                  <th style={{ padding: "12px 16px" }}>Status</th>
                  <th style={{ padding: "12px 16px" }}>SLA Due</th>
                  <th style={{ padding: "12px 16px", textAlign: "right" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
 {loading ? (
                  <tr>
                    <td colSpan={8} style={{ padding: "32px", textAlign: "center", color: "var(--ip-faint)" }}>
 Loading support desk inquiries...
                    </td>
                  </tr>
 ) : tickets.length === 0 ? (
                  <tr>
                    <td colSpan={8} style={{ padding: "32px", textAlign: "center", color: "var(--ip-faint)" }}>
 No tickets match the selected filters. All queues clear!
                    </td>
                  </tr>
 ) : (
 tickets.map((t) => (
                    <tr
 key={t.id}
 onClick={() => handleOpenTicket(t)}
 style={{
 borderBottom: "1px solid #f1f5f9",
 cursor: "pointer",
 background: selectedTicket?.id === t.id ? "#f8faff" : "inherit",
 transition: "background 0.15s",
 }}
 >
                      <td style={{ padding: "12px 16px", fontWeight: 700, color: "var(--ip-primary)" }}>
 #{t.ticket_number}
                      </td>
                      <td style={{ padding: "12px 16px", maxWidth: 300 }}>
                        <div style={{ fontWeight: 600, color: "var(--ip-ink)" }}>{t.subject}</div>
                        <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>
 {t.contact_name ? `${t.contact_name} (${t.contact_email})` : t.contact_email}
                        </div>
                      </td>
                      <td style={{ padding: "12px 16px", fontSize: 12.5, color: "var(--ip-muted)" }}>
 {t.product_affected || "InsightPilots core"}
                      </td>
                      <td style={{ padding: "12px 16px", textTransform: "capitalize", fontSize: 12.5 }}>
 {t.category}
                      </td>
                      <td style={{ padding: "12px 16px" }}>
                        <span style={{
 padding: "3px 8px",
 borderRadius: 12,
 fontSize: 11,
 fontWeight: 700,
 background: t.priority === "urgent" ? "#fee2e2" : t.priority === "high" ? "#ffedd5" : "#f1f5f9",
 color: t.priority === "urgent" ? "#991b1b" : t.priority === "high" ? "#9a3412" : "#475569",
 }}>
 {t.priority.toUpperCase()}
                        </span>
                      </td>
                      <td style={{ padding: "12px 16px" }}>
                        <span style={{
 padding: "3px 8px",
 borderRadius: 12,
 fontSize: 11,
 fontWeight: 700,
 background: t.status === "resolved" ? "#dcfce7" : t.status === "in_progress" ? "#fef3c7" : "#e0e7ff",
 color: t.status === "resolved" ? "#166534" : t.status === "in_progress" ? "#92400e" : "#3730a3",
 textTransform: "uppercase",
 }}>
 {t.status.replace("_", " ")}
                        </span>
                      </td>
                      <td style={{ padding: "12px 16px", fontSize: 12, color: "var(--ip-muted)" }}>
 {t.sla_due_at ? new Date(t.sla_due_at).toLocaleDateString([], { month: "short", day: "numeric", hour: "2-digit" }) : "48h SLA"}
                      </td>
                      <td style={{ padding: "12px 16px", textAlign: "right" }} onClick={(e) => e.stopPropagation()}>
                        <div style={{ display: "flex", gap: 6, justifyContent: "flex-end" }}>
                          <button
 onClick={() => handleOpenTicket(t)}
 style={{
 background: "#0f172a",
 color: "#ffffff",
 border: "none",
 padding: "5px 10px",
 borderRadius: 6,
 fontSize: 11.5,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 Thread
                          </button>
 {t.status !== "resolved" && (
                            <button
 onClick={() => handleResolveTicket(t.id)}
 style={{
 background: "#059669",
 color: "#ffffff",
 border: "none",
 padding: "5px 10px",
 borderRadius: 6,
 fontSize: 11.5,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 Resolve
                            </button>
 )}
                        </div>
                      </td>
                    </tr>
 ))
 )}
              </tbody>
            </table>
          </div>
        </div>
 )}

 {/* Health Radar Tab View */}
 {activeTab === "health" && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(320px, 1fr))", gap: 16 }}>
 {healthRecords.length === 0 ? (
            <div style={{ gridColumn: "1 / -1", padding: "40px", textAlign: "center", background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, color: "var(--ip-faint)" }}>
 No customer health records yet. Health scores are updated automatically from account engagement.
            </div>
 ) : (
 healthRecords.map((h) => (
              <div key={h.id} style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 20 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
                  <span style={{ fontSize: 13, fontWeight: 700, color: "var(--ip-ink)" }}>Account Health Radar</span>
                  <span style={{
 padding: "3px 10px",
 borderRadius: 12,
 fontSize: 11,
 fontWeight: 700,
 background: h.health_status === "healthy" ? "#dcfce7" : "#fee2e2",
 color: h.health_status === "healthy" ? "#166534" : "#991b1b",
 }}>
 {h.health_status.toUpperCase()}
                  </span>
                </div>
                <div style={{ fontSize: 32, fontWeight: 800, color: "var(--ip-ink)", marginBottom: 12 }}>
 {h.health_score}<span style={{ fontSize: 16, fontWeight: 400, color: "var(--ip-faint)" }}>/100</span>
                </div>
                <div style={{ marginBottom: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, color: "var(--ip-muted)", marginBottom: 4 }}>
                    <span>Onboarding Progress</span>
                    <span>{h.onboarding_pct}%</span>
                  </div>
                  <div style={{ width: "100%", height: 6, background: "var(--ip-surface-2)", borderRadius: 3, overflow: "hidden" }}>
                    <div style={{ width: `${h.onboarding_pct}%`, height: "100%", background: "#6366f1" }} />
                  </div>
                </div>
                <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>
                  <strong>Churn Risk:</strong> {h.churn_risk_score}% &bull; <strong>NPS:</strong> {h.nps_score ?? "N/A"}
                </div>
              </div>
 ))
 )}
        </div>
 )}

 {/* Ticket Conversation Thread Drawer / Modal */}
 {selectedTicket && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(15, 23, 42, 0.6)", display: "flex", justifyContent: "flex-end", zIndex: 100 }}>
          <div style={{ background: "var(--ip-surface)", width: "100%", maxWidth: 640, height: "100%", display: "flex", flexDirection: "column", boxShadow: "-4px 0 25px rgba(0,0,0,0.15)" }}>
 {/* Drawer Header */}
            <div style={{ padding: "18px 24px", borderBottom: "1px solid var(--ip-line)", background: "var(--ip-paper)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 10 }}>
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span style={{ fontSize: 16, fontWeight: 800, color: "var(--ip-primary)" }}>
 #{selectedTicket.ticket_number}
                    </span>
                    <span style={{
 padding: "2px 8px",
 borderRadius: 10,
 fontSize: 11,
 fontWeight: 700,
 background: selectedTicket.priority === "urgent" ? "#fee2e2" : selectedTicket.priority === "high" ? "#ffedd5" : "#f1f5f9",
 color: selectedTicket.priority === "urgent" ? "#991b1b" : selectedTicket.priority === "high" ? "#9a3412" : "#475569",
 }}>
 {selectedTicket.priority.toUpperCase()}
                    </span>
                  </div>
                  <h3 style={{ margin: "4px 0 2px 0", fontSize: 17, fontWeight: 700, color: "var(--ip-ink)" }}>
 {selectedTicket.subject}
                  </h3>
                  <div style={{ fontSize: 12.5, color: "var(--ip-muted)" }}>
 Requester: <strong>{selectedTicket.contact_name || selectedTicket.contact_email}</strong> ({selectedTicket.contact_email})
 {selectedTicket.contact_phone && ` • ${selectedTicket.contact_phone}`}
                  </div>
                </div>
                <button
 onClick={() => setSelectedTicket(null)}
 style={{ background: "none", border: "none", fontSize: 20, cursor: "pointer", color: "var(--ip-muted)" }}
 >
 ✕
                </button>
              </div>

 {/* Status & Action Bar */}
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, marginTop: 12 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span style={{ fontSize: 12, fontWeight: 600, color: "var(--ip-muted)" }}>Status:</span>
                  <select
 value={selectedTicket.status}
 onChange={(e) => handleUpdateStatus(selectedTicket.id, e.target.value)}
 style={{ padding: "4px 8px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 12, fontWeight: 600 }}
 >
                    <option value="open">Open</option>
                    <option value="in_progress">In Progress</option>
                    <option value="pending">Pending</option>
                    <option value="resolved">Resolved</option>
                    <option value="closed">Closed</option>
                  </select>
                </div>

 {selectedTicket.status !== "resolved" && (
                  <button
 onClick={() => handleResolveTicket(selectedTicket.id)}
 style={{
 background: "#059669",
 color: "#ffffff",
 border: "none",
 padding: "5px 12px",
 borderRadius: 6,
 fontSize: 12,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 ✓ Resolve & Send CSAT Email
                  </button>
 )}
              </div>
            </div>

 {/* Conversation Messages Thread */}
            <div style={{ flex: 1, overflowY: "auto", padding: 24, display: "flex", flexDirection: "column", gap: 14 }}>
 {drawerLoading ? (
                <div style={{ textAlign: "center", color: "var(--ip-faint)", padding: 20 }}>
 Loading conversation thread...
                </div>
 ) : selectedTicket.messages && selectedTicket.messages.length > 0 ? (
 selectedTicket.messages.map((m) => {
 const isAgent = m.sender_type === "agent";
 const isInternal = m.is_internal;
 return (
                    <div
 key={m.id}
 style={{
 alignSelf: isAgent ? "flex-end" : "flex-start",
 maxWidth: "88%",
 background: isInternal ? "#fffbeb" : isAgent ? "#f0f4ff" : "#f8fafc",
 border: `1px solid ${isInternal ? "#fde68a" : isAgent ? "#c7d2fe" : "#e2e8f0"}`,
 borderRadius: 12,
 padding: "12px 16px",
 }}
 >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, marginBottom: 4 }}>
                        <span style={{ fontSize: 11.5, fontWeight: 700, color: isInternal ? "#b45309" : isAgent ? "#4338ca" : "#475569" }}>
 {isInternal ? " Internal Team Note" : isAgent ? " Support Agent" : " Customer"}
                        </span>
                        <span style={{ fontSize: 11, color: "var(--ip-faint)" }}>
 {new Date(m.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                        </span>
                      </div>
                      <div style={{ fontSize: 13.5, color: "var(--ip-ink)", lineHeight: 1.5, whiteSpace: "pre-wrap" }}>
 {m.body}
                      </div>
                    </div>
 );
 })
 ) : (
                <div style={{ background: "var(--ip-paper)", padding: 16, borderRadius: 8, fontSize: 13.5, color: "var(--ip-ink)" }}>
 {selectedTicket.description}
                </div>
 )}
            </div>

 {/* Dual Mode Reply Box */}
            <form onSubmit={handleSendReply} style={{ padding: "18px 24px", borderTop: "1px solid var(--ip-line)", background: "var(--ip-paper)" }}>
 {/* Mode Selector Tabs */}
              <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
                <button
 type="button"
 onClick={() => setIsInternalNote(false)}
 style={{
 padding: "5px 12px",
 borderRadius: 6,
 fontSize: 12,
 fontWeight: !isInternalNote ? 700 : 500,
 background: !isInternalNote ? "#4f46e5" : "#e2e8f0",
 color: !isInternalNote ? "#ffffff" : "#475569",
 border: "none",
 cursor: "pointer",
 }}
 >
 Public Reply (Emails Customer)
                </button>
                <button
 type="button"
 onClick={() => setIsInternalNote(true)}
 style={{
 padding: "5px 12px",
 borderRadius: 6,
 fontSize: 12,
 fontWeight: isInternalNote ? 700 : 500,
 background: isInternalNote ? "#d97706" : "#e2e8f0",
 color: isInternalNote ? "#ffffff" : "#475569",
 border: "none",
 cursor: "pointer",
 }}
 >
 Internal Note (Team Only)
                </button>
              </div>

 {/* Quick Canned Snippets */}
              <div style={{ display: "flex", gap: 6, marginBottom: 10, flexWrap: "wrap" }}>
 {[
                  "Investigating with VoIP engineers.",
                  "A hotfix has been deployed. Please test and confirm.",
                  "Could you provide webhook payload logs?",
 ].map((snippet) => (
                  <button
 key={snippet}
 type="button"
 onClick={() => setReplyBody((prev) => (prev ? `${prev} ${snippet}` : snippet))}
 style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 4,
 fontSize: 11,
 padding: "3px 8px",
 cursor: "pointer",
 color: "var(--ip-muted)",
 }}
 >
 + &quot;{snippet.slice(0, 24)}...&quot;
                  </button>
 ))}
              </div>

              <textarea
 rows={3}
 required
 value={replyBody}
 onChange={(e) => setReplyBody(e.target.value)}
 placeholder={isInternalNote ? "Write a private note visible only to your internal team..." : "Write a response to the customer. This will automatically be emailed to them..."}
 style={{
 width: "100%",
 padding: "10px 12px",
 border: `1px solid ${isInternalNote ? "#f59e0b" : "#cbd5e1"}`,
 borderRadius: 8,
 fontSize: 13,
 marginBottom: 10,
 }}
              />

              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: 11.5, color: "var(--ip-muted)" }}>
 {isInternalNote ? " Internal notes will NOT be sent to the customer." : ` Will be dispatched to ${selectedTicket.contact_email}`}
                </span>
                <button
 type="submit"
 disabled={sendingReply || !replyBody.trim()}
 style={{
 background: isInternalNote ? "#d97706" : "#4f46e5",
 color: "#ffffff",
 border: "none",
 padding: "8px 18px",
 borderRadius: 6,
 fontSize: 13,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 {sendingReply ? "Sending..." : isInternalNote ? "Save Internal Note" : "Send Customer Reply"}
                </button>
              </div>
            </form>
          </div>
        </div>
 )}

 {/* New Ticket Modal */}
 {newTicketModal && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(15, 23, 42, 0.6)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100, padding: 20 }}>
          <div style={{ background: "var(--ip-surface)", padding: 28, borderRadius: 16, width: "100%", maxWidth: 500, boxShadow: "0 20px 25px -5px rgba(0,0,0,0.1)" }}>
            <h3 style={{ margin: "0 0 4px 0", fontSize: 18, fontWeight: 700, color: "var(--ip-ink)" }}>
 Log Customer Support Ticket
            </h3>
            <p style={{ margin: "0 0 16px 0", fontSize: 12.5, color: "var(--ip-muted)" }}>
 Dispatches dual notifications: customer confirmation email + support alert.
            </p>

            <form onSubmit={handleCreateTicket}>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginBottom: 12 }}>
                <div>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>
 Customer Name
                  </label>
                  <input
 type="text"
 value={contactName}
 onChange={(e) => setContactName(e.target.value)}
 style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
 placeholder="Priya Nair"
                  />
                </div>
                <div>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>
 Customer Email *
                  </label>
                  <input
 type="email"
 required
 value={contactEmail}
 onChange={(e) => setContactEmail(e.target.value)}
 style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
 placeholder="priya@enterprise.com"
                  />
                </div>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginBottom: 12 }}>
                <div>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>
 Affected Product
                  </label>
                  <select
 value={productAffected}
 onChange={(e) => setProductAffected(e.target.value)}
 style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
 >
                    <option value="Sarvam Voice Calling">Sarvam Indic Voice Agents</option>
                    <option value="Omnichannel WhatsApp">WhatsApp & OmniFlow</option>
                    <option value="GSTIN Radar">Product-Aware GSTIN Radar</option>
                    <option value="GTM Lead Engine">GTM Lead Engine</option>
                    <option value="Invoicing & Billing">Invoicing & Razorpay</option>
                    <option value="General Platform">General Platform</option>
                  </select>
                </div>
                <div>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>
 Priority & SLA
                  </label>
                  <select
 value={priority}
 onChange={(e) => setPriority(e.target.value)}
 style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
 >
                    <option value="low">Low (48h SLA)</option>
                    <option value="medium">Medium (24h SLA)</option>
                    <option value="high">High (12h SLA)</option>
                    <option value="urgent">Urgent (4h SLA)</option>
                  </select>
                </div>
              </div>

              <div style={{ marginBottom: 12 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>
 Subject *
                </label>
                <input
 required
 value={subject}
 onChange={(e) => setSubject(e.target.value)}
 style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
 placeholder="Webhook latency on Gujarati voice corridor"
                />
              </div>

              <div style={{ marginBottom: 16 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>
 Description *
                </label>
                <textarea
 required
 rows={4}
 value={description}
 onChange={(e) => setDescription(e.target.value)}
 style={{ width: "100%", padding: "8px 10px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
 placeholder="Detailed problem description or customer issue..."
                />
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
                <button
 type="button"
 onClick={() => setNewTicketModal(false)}
 style={{
 padding: "8px 14px",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 6,
 background: "var(--ip-surface)",
 color: "var(--ip-ink)",
 fontWeight: 500,
 cursor: "pointer",
 }}
 >
 Cancel
                </button>
                <button
 type="submit"
 disabled={submitting}
 style={{
 padding: "8px 18px",
 border: "none",
 borderRadius: 6,
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 {submitting ? "Logging..." : "Create Ticket"}
                </button>
              </div>
            </form>
          </div>
        </div>
 )}

      {/* Knowledge Base Grounded AI Support & Support Analytics */}
      <div style={{ marginTop: 24, background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 20 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12, flexWrap: "wrap", gap: 10 }}>
          <h3 style={{ fontSize: 16, fontWeight: 700, margin: 0 }}>Knowledge-Grounded AI Support &amp; Analytics</h3>
          <button
            type="button"
            onClick={async () => {
              const res = await fetch(`${API_BASE}/customers/support/analytics`, { headers, credentials: "include" });
              if (res.ok) setSupportAnalytics(await res.json());
            }}
            style={{ fontSize: 12, padding: "6px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", background: "var(--ip-paper)", fontWeight: 600, cursor: "pointer" }}
          >
            Load Support Analytics
          </button>
        </div>
        {supportAnalytics && (
          <div style={{ marginBottom: 12, fontSize: 13, color: "var(--ip-ink)" }}>
            FCR Rate: <strong>{supportAnalytics.fcr_rate_pct}%</strong> · Backlog: <strong>{supportAnalytics.backlog_count}</strong> · SLA Compliance: <strong>{supportAnalytics.sla_compliance_pct}%</strong>
          </div>
        )}
        <div style={{ display: "flex", gap: 8 }}>
          <input
            type="text"
            value={kbQuestion}
            onChange={(e) => setKbQuestion(e.target.value)}
            placeholder="Ask Knowledge Base AI Agent..."
            style={{ flex: 1, padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
          />
          <button
            type="button"
            onClick={async () => {
              if (!kbQuestion.trim()) return;
              const res = await fetch(`${API_BASE}/customers/kb/ai-answer`, {
                method: "POST",
                headers,
                credentials: "include",
                body: JSON.stringify({ question: kbQuestion.trim() }),
              });
              if (res.ok) setKbAnswer(await res.json());
            }}
            style={{ padding: "8px 14px", borderRadius: 6, background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
          >
            Ask KB Agent
          </button>
        </div>
        {kbAnswer && (
          <div style={{ marginTop: 10, padding: 10, borderRadius: 8, background: "var(--ip-paper)", border: "1px solid var(--ip-line)", fontSize: 13 }}>
            <strong>{kbAnswer.grounded ? "Grounded Answer:" : "No KB Match:"}</strong> {kbAnswer.answer}
          </div>
        )}
      </div>
    </div>
 );
}
