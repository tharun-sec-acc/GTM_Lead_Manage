"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import UiIcon from "../../components/ui-icon";
import { ChannelBrandIcon } from "../../components/brand-icon";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";
import workspace from "./workspace.module.css";
import CustomerIntelligencePanel from "../../components/customer-intelligence-panel";
import UnifiedComposer from "../../components/unified-composer";
import { useLiveEvents } from "../../lib/use-live-events";

const API_BASE = getApiBase();

interface MessageItem {
 id: string;
 conversation_id: string;
 direction: "inbound" | "outbound" | "note";
 is_bot_draft?: boolean;
 channel: string;
 author_user_id?: string | null;
 subject?: string | null;
 body: string;
 status: string;
 external_id?: string | null;
 error?: string | null;
 created_at: string;
}

const replyLabels: Record<string, string> = {
 whatsapp: "WhatsApp", email: "Email", sms: "SMS", web_chat: "Website chat",
};

interface LeadContact {
 id: string;
 name?: string | null;
 title?: string | null;
 email?: string | null;
 phone?: string | null;
 department?: string | null;
 seniority?: string | null;
 linkedin_url?: string | null;
 is_key_decision_maker?: boolean;
 verification_status?: string;
 open_followups_count?: number;
}

interface LeadFollowup {
 id: string;
 title: string;
 description?: string | null;
 status: "open" | "done" | "cancelled";
 priority: "high" | "medium" | "low";
 due_at?: string | null;
 contact_id?: string | null;
 contact_name?: string | null;
 completed_at?: string | null;
 created_at?: string | null;
}

interface LeadOpportunity {
 id: string;
 name: string;
 stage: string;
 amount_cents: number;
 probability: number;
 expected_close_date?: string | null;
}

interface LeadActivity {
 id: string;
 activity_type: string;
 subject: string;
 body?: string | null;
 created_at?: string | null;
}

interface Lead360Data {
 id: string;
 company_name: string;
 domain?: string | null;
 industry?: string | null;
 designation?: string | null;
 location?: string | null;
 email?: string | null;
 phone?: string | null;
 revenue?: string | null;
 score: number;
 lifecycle_stage: string;
 qualification_status: string;
 is_customer?: boolean;
 entity_type?: string;
 extra?: Record<string, any>;
 contacts: LeadContact[];
 followups?: LeadFollowup[];
 opportunities: LeadOpportunity[];
 recent_activities: LeadActivity[];
}

interface ConversationItem {
 id: string;
 channel: string;
 subject?: string | null;
 lead_id?: string | null;
 lead_name?: string | null;
 lead_email?: string | null;
 lead_phone?: string | null;
 lead_lifecycle_stage?: string | null;
 lead_qualification_status?: string | null;
 lead_score?: number | null;
 lead_industry?: string | null;
 lead_location?: string | null;
 lead_designation?: string | null;
 lead_domain?: string | null;
 status: string;
 priority: string;
 tags: string[];
 unread_count: number;
 last_message_at: string;
 preview?: string | null;
 preview_direction?: string | null;
 messages?: MessageItem[];
 lead_360?: Lead360Data | null;
}

const INBOX_VIEWS: { key: string; label: string }[] = [
  { key: "all", label: "All" },
  { key: "mine", label: "My conversations" },
  { key: "team", label: "Team" },
  { key: "unassigned", label: "Unassigned" },
  { key: "unread", label: "Unread" },
  { key: "waiting_customer", label: "Waiting for customer" },
  { key: "waiting_agent", label: "Waiting for agent" },
  { key: "snoozed", label: "Snoozed" },
  { key: "resolved", label: "Resolved" },
  { key: "missed_calls", label: "Missed calls" },
  { key: "callback_required", label: "Callback required" },
  { key: "followup_overdue", label: "Follow-up overdue" },
  { key: "high_priority", label: "High priority" },
  { key: "sla_at_risk", label: "SLA at risk" },
];

export default function OmnichannelInboxPage() {
 const { fetchWithAuth, organization, user } = useAuth();
 const [conversations, setConversations] = useState<ConversationItem[]>([]);
 const [activeChannel, setActiveChannel] = useState<string>("all");
 const [activeView, setActiveView] = useState<string>("all");
 const [viewCounts, setViewCounts] = useState<Record<string, number>>({});
 const [serverChannelCounts, setServerChannelCounts] = useState<Record<string, number>>({});
 const [bulkMode, setBulkMode] = useState<boolean>(false);
 const [bulkSelected, setBulkSelected] = useState<string[]>([]);
 const [bulkBusy, setBulkBusy] = useState<boolean>(false);
 const [selectedConvId, setSelectedConvId] = useState<string | null>(null);
 const [selectedConv, setSelectedConv] = useState<ConversationItem | null>(null);
 const [slaSummary, setSlaSummary] = useState<{ open_count?: number; breached_count?: number; compliance_pct?: number } | null>(null);
 const [channelCaps, setChannelCaps] = useState<{ channel: string; connected?: boolean; capabilities: string[]; accounts?: { sender_id?: string | null; display_name?: string | null; provider?: string | null }[] }[]>([]);
 const [loading, setLoading] = useState<boolean>(true);
 const [inboxUnavailable, setInboxUnavailable] = useState(false);
 const [searchQuery, setSearchQuery] = useState<string>("");
 const [composerInject, setComposerInject] = useState<{ text: string; nonce: number } | null>(null);
 const injectComposerText = (text: string) =>
   setComposerInject({ text, nonce: Date.now() });
 const [statusNotice, setStatusNotice] = useState<string | null>(null);

  // Lead 360 Inline Editing State
 const [isEditingLead, setIsEditingLead] = useState<boolean>(false);
 const [leadForm, setLeadForm] = useState({
 company_name: "",
 designation: "",
 email: "",
 phone: "",
 location: "",
 revenue: "",
 lifecycle_stage: "opportunity",
 qualification_status: "qualified",
 score: 90,
 });
 const [isSavingLead, setIsSavingLead] = useState<boolean>(false);

  // Active Selected Stakeholder Lead inside Organization
 const [activeContactId, setActiveContactId] = useState<string | null>(null);

  // Follow-up Management State
 const [isCreatingFollowup, setIsCreatingFollowup] = useState<boolean>(false);
 const [newFollowup, setNewFollowup] = useState({
 title: "",
 description: "",
 priority: "high" as "high" | "medium" | "low",
 due_at: "",
 contact_id: "",
 });
 const [isSavingFollowup, setIsSavingFollowup] = useState<boolean>(false);

  // Add Stakeholder Lead State
 const [isAddingContact, setIsAddingContact] = useState<boolean>(false);
 const [newContact, setNewContact] = useState({
 name: "",
 title: "",
 email: "",
 phone: "",
 department: "",
 seniority: "VP",
 is_key_decision_maker: true,
 });
 const [isSavingContact, setIsSavingContact] = useState<boolean>(false);

 const handleCompleteFollowup = async (taskId: string) => {
 try {
 const res = await fetchWithAuth(`${API_BASE}/crm/tasks/${taskId}/complete`, {
 method: "POST",
 });
 if (res.ok) {
 setStatusNotice("✓ Follow-up marked as completed and logged to CRM timeline.");
 if (selectedConvId) loadConversationDetail(selectedConvId);
 }
 } catch {
 setStatusNotice("Failed to complete follow-up.");
 }
 };

 const handleCreateFollowup = async (e: React.FormEvent) => {
 e.preventDefault();
 if (!newFollowup.title.trim() || !selectedConv?.lead_id) return;
 setIsSavingFollowup(true);
 try {
 const res = await fetchWithAuth(`${API_BASE}/crm/tasks`, {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({
 lead_id: selectedConv.lead_id,
 contact_id: newFollowup.contact_id || activeContactId || null,
 title: newFollowup.title.trim(),
 description: newFollowup.description.trim() || null,
 priority: newFollowup.priority,
 due_at: newFollowup.due_at ? new Date(newFollowup.due_at).toISOString() : null,
 }),
 });
 if (res.ok) {
 setStatusNotice("✓ New follow-up scheduled and added to CRM cadence.");
 setIsCreatingFollowup(false);
 setNewFollowup({ title: "", description: "", priority: "high", due_at: "", contact_id: "" });
 if (selectedConvId) loadConversationDetail(selectedConvId);
 }
 } catch {
 setStatusNotice("Failed to schedule follow-up.");
 } finally {
 setIsSavingFollowup(false);
 }
 };

 const handleAddContact = async (e: React.FormEvent) => {
 e.preventDefault();
 if (!newContact.name.trim() || !selectedConv?.lead_id) return;
 setIsSavingContact(true);
 try {
 const res = await fetchWithAuth(`${API_BASE}/leads/${selectedConv.lead_id}/contacts`, {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify(newContact),
 });
 if (res.ok) {
 setStatusNotice(`✓ Stakeholder ${newContact.name} added as an individual lead to ${selectedConv.lead_name}.`);
 setIsAddingContact(false);
 setNewContact({ name: "", title: "", email: "", phone: "", department: "", seniority: "VP", is_key_decision_maker: true });
 if (selectedConvId) loadConversationDetail(selectedConvId);
 }
 } catch {
 setStatusNotice("Failed to add stakeholder.");
 } finally {
 setIsSavingContact(false);
 }
 };

 const loadConversations = async (
   targetIdToSelect?: string,
   opts?: { view?: string; channel?: string; query?: string },
 ) => {
 try {
 const view = opts?.view ?? activeView;
 const channel = opts?.channel ?? activeChannel;
 const q = (opts?.query ?? searchQuery).trim();
 const params = new URLSearchParams();
 params.set("view", view);
 if (channel && channel !== "all") params.set("channel", channel);
 if (q) params.set("query", q);
 params.set("limit", "100");
 const res = await fetchWithAuth(`${API_BASE}/api/inbox/list?${params.toString()}`);
 if (!res.ok) throw new Error("Inbox unavailable");
 const payload = await res.json();
 const data: ConversationItem[] = payload.items || [];
 setConversations(data);
 setViewCounts(payload.counts?.views || {});
 setServerChannelCounts(payload.counts?.channels || {});
 setInboxUnavailable(false);
 const preferred = targetIdToSelect || selectedConvId;
 const toSelect = (preferred && data.some((c) => c.id === preferred)) ? preferred : (data.length > 0 ? data[0].id : null);
 if (toSelect) {
 loadConversationDetail(toSelect);
 } else {
 setSelectedConvId(null);
 setSelectedConv(null);
 }
 } catch {
 setInboxUnavailable(true);
 } finally {
 setLoading(false);
 }
 };

 const runConversationAction = async (convId: string, action: "read" | "resolve" | "reopen" | "snooze") => {
   try {
     let res: Response;
     if (action === "read") {
       res = await fetchWithAuth(`${API_BASE}/api/inbox/${encodeURIComponent(convId)}/read`, { method: "POST" });
     } else if (action === "snooze") {
       const until = new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString();
       res = await fetchWithAuth(`${API_BASE}/api/inbox/${encodeURIComponent(convId)}/snooze`, {
         method: "POST", headers: { "Content-Type": "application/json" },
         body: JSON.stringify({ snoozed_until: until }),
       });
     } else {
       res = await fetchWithAuth(`${API_BASE}/api/inbox/${encodeURIComponent(convId)}`, {
         method: "PATCH", headers: { "Content-Type": "application/json" },
         body: JSON.stringify({ status: action === "resolve" ? "resolved" : "open" }),
       });
     }
     if (res.ok) {
       setStatusNotice(action === "read" ? "Marked as read." : action === "resolve" ? "Conversation resolved." : action === "reopen" ? "Conversation reopened." : "Snoozed for 1 day.");
       await loadConversations(convId);
     }
   } catch {
     setStatusNotice("Could not update the conversation.");
   }
 };

 const runBulkAction = async (action: "mark_read" | "resolve" | "assign") => {
   if (bulkSelected.length === 0) return;
   setBulkBusy(true);
   try {
     const body: Record<string, any> = { conversation_ids: bulkSelected, action };
     if (action === "assign") body.assignee_id = user?.id;
     const res = await fetchWithAuth(`${API_BASE}/api/inbox/bulk`, {
       method: "POST", headers: { "Content-Type": "application/json" },
       body: JSON.stringify(body),
     });
     if (res.ok) {
       const data = await res.json();
       setStatusNotice(`Bulk action applied to ${data.updated} conversation(s).`);
       setBulkSelected([]);
       await loadConversations();
     } else {
       setStatusNotice("Bulk action was refused.");
     }
   } catch {
     setStatusNotice("Could not run bulk action.");
   } finally {
     setBulkBusy(false);
   }
 };

 const loadConversationDetail = async (convId: string) => {
 setSelectedConvId(convId);
 try {
 const res = await fetchWithAuth(`${API_BASE}/api/inbox/${encodeURIComponent(convId)}`);
 if (res.ok) {
 const detail: ConversationItem = await res.json();
 setSelectedConv(detail);
 if (detail.lead_360) {
 setLeadForm({
 company_name: detail.lead_360.company_name || "",
 designation: detail.lead_360.designation || "",
 email: detail.lead_360.email || "",
 phone: detail.lead_360.phone || "",
 location: detail.lead_360.location || "",
 revenue: detail.lead_360.revenue || "",
 lifecycle_stage: detail.lead_360.lifecycle_stage || "opportunity",
 qualification_status: detail.lead_360.qualification_status || "qualified",
 score: detail.lead_360.score || 90,
 });
 }
 }
 } catch {
      // quiet fallback
 }
 };

 useEffect(() => {
 const requested = new URLSearchParams(window.location.search).get("conversation");
 loadConversations(requested || undefined);
 }, [organization?.id, user?.id]);

 // Load channel capability and account info up front so the composer can show
 // real connection state, sender identity and only supported controls.
 useEffect(() => {
   if (!user) return;
   let active = true;
   fetchWithAuth(`${API_BASE}/inbox/channels/capabilities`)
     .then(async (res) => {
       if (!active || !res.ok) return;
       const data = await res.json();
       setChannelCaps(data.channels || []);
     })
     .catch(() => {});
   return () => { active = false; };
   // eslint-disable-next-line react-hooks/exhaustive-deps
 }, [organization?.id, user?.id]);

 useEffect(() => {
   if (!user) return;
   const timer = setTimeout(() => {
     void loadConversations(selectedConvId || undefined, { view: activeView, channel: activeChannel, query: searchQuery });
   }, 250);
   return () => clearTimeout(timer);
   // eslint-disable-next-line react-hooks/exhaustive-deps
 }, [activeView, activeChannel, searchQuery]);

 // Real-time: refresh inbox + open thread on inbound comms/call events.
 useLiveEvents((ev) => {
 if (["message.received", "call.completed", "call.missed",
 "conversation.assigned", "conversation.updated",
 "note.created", "customer.updated"].includes(ev.event)) {
 void loadConversations(selectedConvId || undefined);
 }
 }, { enabled: !!user });

 const handleUpdateLeadStatus = async (newStage: string) => {
 if (!selectedConv?.lead_id) return;
 try {
 const res = await fetchWithAuth(`${API_BASE}/crm/leads/${selectedConv.lead_id}`, {
 method: "PATCH",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({ lifecycle_stage: newStage }),
 });
 if (res.ok) {
 setStatusNotice(`Lead stage updated to ${newStage.toUpperCase()} in CRM.`);
 if (selectedConvId) loadConversationDetail(selectedConvId);
 }
 } catch {
      // quiet fallback
 }
 };

 const handleSaveLeadProfile = async (e: React.FormEvent) => {
 e.preventDefault();
 if (!selectedConv?.lead_id) return;
 setIsSavingLead(true);
 try {
 const res = await fetchWithAuth(`${API_BASE}/crm/leads/${selectedConv.lead_id}`, {
 method: "PATCH",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify(leadForm),
 });
 if (res.ok) {
 setStatusNotice(`Lead and organization profile updated across all channels.`);
 setIsEditingLead(false);
 if (selectedConvId) loadConversationDetail(selectedConvId);
 }
 } catch {
 setStatusNotice(`Failed to update lead.`);
 } finally {
 setIsSavingLead(false);
 }
 };

 // Filtering, sorting and counts are computed on the server; the list is already scoped.
 const filteredConversations = conversations;

 const getChannelBadge = (ch: string) => {
 switch (ch) {
 case "whatsapp":
 return { label: "WhatsApp", icon: "message", bg: "var(--ip-success-soft)", text: "var(--ip-success)", border: "var(--ip-success-soft)" };
 case "instagram":
 return { label: "Instagram", icon: "image", bg: "#fce7f3", text: "#9d174d", border: "#fbcfe8" };
 case "linkedin":
 return { label: "LinkedIn", icon: "link", bg: "var(--ip-secondary-soft)", text: "var(--ip-info)", border: "#bae6fd" };
 case "email":
 return { label: "Email", icon: "mail", bg: "var(--ip-error-soft)", text: "var(--ip-error)", border: "var(--ip-error-soft)" };
 case "sms":
 return { label: "SMS", icon: "", bg: "var(--ip-warning-soft)", text: "var(--ip-warning)", border: "var(--ip-warning-soft)" };
 default:
 return { label: ch, icon: "", bg: "var(--ip-surface-2)", text: "var(--ip-ink)", border: "var(--ip-line)" };
 }
 };

 const channelCounts = {
 all: viewCounts.all ?? conversations.length,
 whatsapp: serverChannelCounts.whatsapp ?? 0,
 instagram: serverChannelCounts.instagram ?? 0,
 linkedin: serverChannelCounts.linkedin ?? 0,
 email: serverChannelCounts.email ?? 0,
 sms: serverChannelCounts.sms ?? 0,
 };

 return (
    <div style={{ maxWidth: 1440, margin: "0 auto", padding: "24px 28px" }} className="anim-card-rise">
      <header className="explorer-discovery-header">
        <div>
          <h1 className="workspace-title" style={{ fontSize: 28, color: "var(--ip-ink)", margin: "0 0 6px 0", letterSpacing: "-0.02em" }}>
 Unified Omnichannel Inbox &amp; Lead 360
          </h1>
          <p style={{ margin: 0, color: "var(--ip-muted)", fontSize: 13.5, lineHeight: 1.5 }}>
 Review customer history and reply through configured channels. LinkedIn and Instagram entries are available for reference and internal notes.
          </p>
        </div>

      </header>

 {/* Notifications */}
 {statusNotice && (
        <div style={{ padding: "10px 16px", borderRadius: 8, background: "var(--ip-success-soft)", border: "1px solid var(--ip-success-soft)", color: "var(--ip-success)", marginBottom: 16, fontSize: 13, fontWeight: 600, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <span role="status">{statusNotice}</span>
          <button onClick={() => setStatusNotice(null)} style={{ background: "none", border: "none", color: "var(--ip-success)", cursor: "pointer", fontSize: 16 }}>✕</button>
        </div>
 )}

 {/* =========================================================================
 TOP CHANNEL SELECTOR TABS
 ========================================================================= */}
      <div style={{
 display: "flex",
 alignItems: "center",
 gap: 8,
 background: "var(--ip-surface)",
 padding: "6px 8px",
 borderRadius: 12,
 border: "1px solid var(--ip-line)",
 marginBottom: 20,
 overflowX: "auto",
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.03)",
 }}>
 {[
 { id: "all", label: "All Channels", channel: "", count: channelCounts.all },
 { id: "whatsapp", label: "WhatsApp Business", channel: "whatsapp", count: channelCounts.whatsapp, color: "var(--ip-success)" },
 { id: "instagram", label: "Instagram Direct", channel: "instagram", count: channelCounts.instagram, color: "#E4405F" },
 { id: "linkedin", label: "LinkedIn Messages", channel: "linkedin", count: channelCounts.linkedin, color: "#0A66C2" },
 { id: "email", label: "Email Outbox", channel: "email", count: channelCounts.email, color: "var(--ip-error)" },
 { id: "sms", label: "SMS & Telephony", channel: "sms", count: channelCounts.sms, color: "var(--ip-warning)" },
 ].map((tab) => {
 const isActive = activeChannel === tab.id;
 return (
            <button
 key={tab.id}
 type="button"
 onClick={() => setActiveChannel(tab.id)}
 style={{
 padding: "8px 16px",
 borderRadius: 8,
 border: "none",
 fontSize: 13,
 fontWeight: 700,
 cursor: "pointer",
 transition: "all 0.15s ease",
 background: isActive ? "var(--ip-ink)" : "transparent",
 color: isActive ? "var(--ip-surface)" : "var(--ip-muted)",
 display: "inline-flex",
 alignItems: "center",
 gap: 8,
 whiteSpace: "nowrap",
 }}
 >
              {tab.channel === "whatsapp" || tab.channel === "instagram" || tab.channel === "linkedin"
                ? <ChannelBrandIcon channel={tab.channel} size={15} />
                : <UiIcon name={tab.channel === "email" ? "mail" : tab.channel === "sms" ? "phone" : "grid"} size={14} />}
              <span>{tab.label}</span>
              <span style={{
 fontSize: 11,
 padding: "1px 6px",
 borderRadius: 999,
 background: isActive ? "rgba(255, 255, 255, 0.2)" : "var(--ip-surface-2)",
 color: isActive ? "var(--ip-surface)" : "var(--ip-muted)",
 }}>
 {tab.count}
              </span>
            </button>
 );
 })}
      </div>

 {/* =========================================================================
 TRI-PANE OMNICHANNEL WORKSPACE LAYOUT
 PANE 1: Thread List (28%)
 PANE 2: Unified Message Timeline & Composer (44%)
 PANE 3: Lead 360 & Organization Context Command Panel (28%)
 ========================================================================= */}
      <div className={workspace.inboxGrid}>
 {/* ---------------------------------------------------------------------
 PANE 1: THREAD LIST
 --------------------------------------------------------------------- */}
        <div style={{
 background: "var(--ip-surface)",
 borderRadius: 14,
 border: "1px solid var(--ip-line)",
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)",
 display: "flex",
 flexDirection: "column",
 overflow: "hidden",
 maxHeight: "780px",
 }}>
 {/* Thread List Header & Search */}
          <div style={{ padding: "14px 16px", borderBottom: "1px solid var(--ip-surface-2)" }}>
            <input
 value={searchQuery}
 onChange={(e) => setSearchQuery(e.target.value)}
 placeholder="Search company, lead, or keyword..."
 aria-label="Search conversations"
 style={{
 width: "100%",
 padding: "8px 12px",
 borderRadius: 8,
 border: "1px solid var(--ip-line-strong)",
 fontSize: 12.5,
 background: "var(--ip-paper)",
 }}
            />
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 10 }}>
              {INBOX_VIEWS.map((v) => {
                const active = activeView === v.key;
                return (
                  <button
                    key={v.key}
                    type="button"
                    onClick={() => setActiveView(v.key)}
                    aria-pressed={active}
                    style={{
                      padding: "4px 8px", fontSize: 11, fontWeight: 600, cursor: "pointer",
                      borderRadius: 999, border: "1px solid var(--ip-line)",
                      background: active ? "var(--ip-primary)" : "var(--ip-paper)",
                      color: active ? "#fff" : "var(--ip-muted)",
                    }}
                  >
                    {v.label} ({viewCounts[v.key] ?? 0})
                  </button>
                );
              })}
            </div>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 10, alignItems: "center" }}>
              <button type="button" onClick={() => { setBulkMode(!bulkMode); setBulkSelected([]); }}
                style={{ padding: "4px 8px", fontSize: 11, fontWeight: 600, borderRadius: 6, border: "1px solid var(--ip-line)", background: bulkMode ? "var(--ip-ink)" : "var(--ip-paper)", color: bulkMode ? "#fff" : "var(--ip-muted)", cursor: "pointer" }}>
                {bulkMode ? "Cancel select" : "Bulk select"}
              </button>
              {bulkMode && (
                <>
                  <button type="button" disabled={bulkBusy || bulkSelected.length === 0} onClick={() => runBulkAction("mark_read")} style={{ padding: "4px 8px", fontSize: 11, borderRadius: 6, border: "1px solid var(--ip-line)", cursor: "pointer" }}>Mark read ({bulkSelected.length})</button>
                  <button type="button" disabled={bulkBusy || bulkSelected.length === 0} onClick={() => runBulkAction("resolve")} style={{ padding: "4px 8px", fontSize: 11, borderRadius: 6, border: "1px solid var(--ip-line)", cursor: "pointer" }}>Resolve</button>
                  <button type="button" disabled={bulkBusy || bulkSelected.length === 0 || !user?.id} onClick={() => runBulkAction("assign")} style={{ padding: "4px 8px", fontSize: 11, borderRadius: 6, border: "1px solid var(--ip-line)", cursor: "pointer" }}>Assign to me</button>
                </>
              )}
            </div>
            {selectedConvId && !bulkMode && (
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 8 }}>
                <button type="button" onClick={() => runConversationAction(selectedConvId, "read")} style={{ padding: "4px 8px", fontSize: 11, fontWeight: 600, borderRadius: 6, border: "1px solid var(--ip-line)", background: "var(--ip-surface)", cursor: "pointer" }}>Mark read</button>
                <button type="button" onClick={() => runConversationAction(selectedConvId, "resolve")} style={{ padding: "4px 8px", fontSize: 11, fontWeight: 600, borderRadius: 6, border: "1px solid var(--ip-line)", background: "var(--ip-surface)", cursor: "pointer" }}>Resolve</button>
                <button type="button" onClick={() => runConversationAction(selectedConvId, "reopen")} style={{ padding: "4px 8px", fontSize: 11, fontWeight: 600, borderRadius: 6, border: "1px solid var(--ip-line)", background: "var(--ip-surface)", cursor: "pointer" }}>Reopen</button>
                <button type="button" onClick={() => runConversationAction(selectedConvId, "snooze")} style={{ padding: "4px 8px", fontSize: 11, fontWeight: 600, borderRadius: 6, border: "1px solid var(--ip-line)", background: "var(--ip-surface)", cursor: "pointer" }}>Snooze 1 day</button>
              </div>
            )}
          </div>

 {/* Conversation Cards List */}
          <div style={{ overflowY: "auto", flex: 1, padding: 8, display: "flex", flexDirection: "column", gap: 6 }}>
 {loading ? (
              <div style={{ padding: 32, textAlign: "center", color: "var(--ip-muted)", fontSize: 13 }}>Loading conversations...</div>
 ) : inboxUnavailable ? (
              <div role="alert" style={{ padding: 24, color: "var(--ip-error)", fontSize: 13 }}>
                Conversations couldn’t be loaded.
                <button type="button" className="secondary" onClick={() => { setLoading(true); void loadConversations(); }}>Retry</button>
              </div>
 ) : filteredConversations.length === 0 ? (
              <div style={{ padding: 32, textAlign: "center", color: "var(--ip-muted)", fontSize: 13 }}>No conversations in this channel.</div>
 ) : (
 filteredConversations.map((conv) => {
 const isSelected = selectedConvId === conv.id;
 const badge = getChannelBadge(conv.channel);
 return (
                  <div
 key={conv.id}
 onClick={() => {
   if (bulkMode) {
     setBulkSelected((prev) => prev.includes(conv.id) ? prev.filter((id) => id !== conv.id) : [...prev, conv.id]);
   } else {
     loadConversationDetail(conv.id);
   }
 }}
 className="hover-elevate"
 style={{
 padding: "12px 14px",
 borderRadius: 10,
 cursor: "pointer",
 background: isSelected ? "var(--ip-primary-soft)" : "var(--ip-surface)",
 border: isSelected ? "1.5px solid var(--ip-primary)" : "1px solid var(--ip-surface-2)",
 boxShadow: isSelected ? "0 4px 12px rgba(99, 102, 241, 0.1)" : "none",
 display: "flex",
 flexDirection: "column",
 gap: 6,
 }}
 >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                        {bulkMode && (
                          <input type="checkbox" checked={bulkSelected.includes(conv.id)} onChange={() => {}} aria-label={`Select conversation ${conv.id}`} />
                        )}
                        <span style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 4,
 fontSize: 10.5,
 fontWeight: 700,
 padding: "1px 6px",
 borderRadius: 4,
 background: badge.bg,
 color: badge.text,
 border: `1px solid ${badge.border}`,
 }}>
                        <ChannelBrandIcon channel={conv.channel} size={11} /> {badge.label}
                        </span>
                      </span>
                      <span style={{ fontSize: 10.5, color: "var(--ip-muted)" }}>
 {new Date(conv.last_message_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                      </span>
                    </div>

                    <div>
                      <strong style={{ fontSize: 13.5, color: "var(--ip-ink)", display: "block", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
 {conv.lead_name || "Enterprise Lead"}
                      </strong>
                      <div style={{ fontSize: 12, color: "var(--ip-muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", marginTop: 2 }}>
 {conv.subject || "Omnichannel Conversation"}
                      </div>
                    </div>

                    <div style={{ fontSize: 11.5, color: "var(--ip-muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
 {conv.preview || "No message preview"}
                    </div>

                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 2 }}>
                      <span style={{
 fontSize: 10,
 fontWeight: 700,
 textTransform: "uppercase",
 color: conv.priority === "urgent" ? "#e11d48" : "var(--ip-primary)",
 }}>
 {conv.priority}
                      </span>
 {conv.unread_count > 0 && (
                        <span className="anim-live-blink" style={{ width: 8, height: 8, borderRadius: "50%", background: "var(--ip-primary)" }} />
 )}
                    </div>
                  </div>
 );
 })
 )}
          </div>
        </div>

 {/* ---------------------------------------------------------------------
 PANE 2: UNIFIED MESSAGE TIMELINE & OMNICHANNEL COMPOSER
 --------------------------------------------------------------------- */}
        <div style={{
 background: "var(--ip-surface)",
 borderRadius: 14,
 border: "1px solid var(--ip-line)",
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)",
 display: "flex",
 flexDirection: "column",
 overflow: "hidden",
 height: "780px",
 }}>
 {selectedConv ? (
            <>
 {/* Lead Top Entity Bar (Interactive & Modifiable) */}
              <div style={{
 padding: "16px 20px",
 borderBottom: "1px solid var(--ip-surface-2)",
 background: "var(--ip-paper)",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 12,
 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <div style={{
 width: 42,
 height: 42,
 borderRadius: "50%",
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 fontWeight: 800,
 fontSize: 16,
 }}>
 {selectedConv.lead_name ? selectedConv.lead_name.charAt(0) : "L"}
                  </div>
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <strong style={{ fontSize: 16, color: "var(--ip-ink)" }}>{selectedConv.lead_name}</strong>
 {selectedConv.lead_360?.is_customer ? (
                        <span style={{ fontSize: 11, fontWeight: 800, padding: "2px 8px", borderRadius: 999, background: "var(--ip-success-soft)", color: "var(--ip-success)", border: "1px solid var(--ip-success-soft)", display: "flex", alignItems: "center", gap: 4 }}>
 ACTIVE CUSTOMER
                        </span>
 ) : (
                        <span style={{ fontSize: 11, fontWeight: 800, padding: "2px 8px", borderRadius: 999, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", border: "1px solid var(--ip-line-strong)", display: "flex", alignItems: "center", gap: 4 }}>
 PIPELINE PROSPECT
                        </span>
 )}
                      <span style={{ fontSize: 11, fontWeight: 700, padding: "2px 8px", borderRadius: 999, background: "var(--ip-paper)", color: "var(--ip-ink)", border: "1px solid var(--ip-line)" }}>
 Score: {selectedConv.lead_score || 92}/100
                      </span>
                    </div>
                    <div style={{ fontSize: 12, color: "var(--ip-muted)", marginTop: 2 }}>
 {selectedConv.lead_360?.entity_type || "Lead Organization"} • {selectedConv.lead_designation || "Executive Sponsor"} • {selectedConv.lead_email || selectedConv.lead_phone || "Reachable"}
                    </div>
                  </div>
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
 {/* Dynamic Stage Modifier Selector */}
                  <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    <small style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)" }}>LIFECYCLE:</small>
                    <select
 value={selectedConv.lead_lifecycle_stage || "opportunity"}
 onChange={(e) => handleUpdateLeadStatus(e.target.value)}
 style={{
 padding: "5px 10px",
 borderRadius: 6,
 border: "1px solid var(--ip-line-strong)",
 fontSize: 12,
 fontWeight: 700,
 background: "var(--ip-surface)",
 color: "var(--ip-ink)",
 }}
 >
                      <option value="lead">New Lead (Cold)</option>
                      <option value="mql">Marketing Qualified (MQL)</option>
                      <option value="sql">Sales Qualified (SQL)</option>
                      <option value="opportunity">Active Opportunity</option>
                      <option value="customer">Won Customer (Expansion)</option>
                      <option value="churned">Closed Lost / Inactive</option>
                    </select>
                  </div>

                  <button
 type="button"
 onClick={() => setIsEditingLead(!isEditingLead)}
 style={{
 padding: "5px 12px",
 borderRadius: 6,
 background: isEditingLead ? "var(--ip-ink)" : "var(--ip-surface)",
 color: isEditingLead ? "var(--ip-surface)" : "var(--ip-ink)",
 border: "1px solid var(--ip-line-strong)",
 fontSize: 12,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 {isEditingLead ? "Close Lead Form" : "Edit Lead 360"}
                  </button>
                </div>
              </div>

 {/* Stakeholders & People-Leads Roster Bar */}
              <div style={{
 padding: "8px 18px",
 background: "var(--ip-surface)",
 borderBottom: "1px solid var(--ip-surface-2)",
 display: "flex",
 alignItems: "center",
 gap: 8,
 overflowX: "auto",
 }}>
                <span style={{ fontSize: 11, fontWeight: 800, color: "var(--ip-muted)", textTransform: "uppercase", whiteSpace: "nowrap" }}>
 Stakeholders:
                </span>
                <button
 type="button"
 onClick={() => setActiveContactId(null)}
 style={{
 padding: "4px 10px",
 borderRadius: 20,
 fontSize: 11.5,
 fontWeight: 700,
 cursor: "pointer",
 border: "none",
 background: activeContactId === null ? "var(--ip-ink)" : "var(--ip-surface-2)",
 color: activeContactId === null ? "var(--ip-surface)" : "var(--ip-muted)",
 whiteSpace: "nowrap",
 }}
 >
 All Organization Stream
                </button>
 {selectedConv.lead_360?.contacts?.map((c) => {
 const isActive = activeContactId === c.id;
 return (
                    <button
 key={c.id}
 type="button"
 onClick={() => setActiveContactId(isActive ? null : c.id)}
 style={{
 padding: "4px 10px",
 borderRadius: 20,
 fontSize: 11.5,
 fontWeight: 600,
 cursor: "pointer",
 border: "1px solid",
 borderColor: isActive ? "var(--ip-primary)" : "var(--ip-line)",
 background: isActive ? "var(--ip-primary-soft)" : "var(--ip-surface)",
 color: isActive ? "var(--ip-primary)" : "var(--ip-ink)",
 display: "flex",
 alignItems: "center",
 gap: 5,
 whiteSpace: "nowrap",
 }}
 >
                      <span><UiIcon name="user" size={16} /></span>
                      <span>{c.name}</span>
                      <small style={{ color: isActive ? "var(--ip-primary)" : "var(--ip-muted)" }}>({c.seniority || c.title?.split(" ")[0]})</small>
 {(c.open_followups_count || 0) > 0 && (
                        <span style={{ background: "var(--ip-error-soft)", color: "var(--ip-error)", fontSize: 10, fontWeight: 800, padding: "1px 6px", borderRadius: 10 }}>
 {c.open_followups_count}
                        </span>
 )}
                    </button>
 );
 })}
                <button
 type="button"
 onClick={() => setIsAddingContact(true)}
 style={{
 padding: "4px 10px",
 borderRadius: 20,
 fontSize: 11.5,
 fontWeight: 700,
 cursor: "pointer",
 background: "var(--ip-paper)",
 color: "var(--ip-primary)",
 border: "1px dashed var(--ip-line-strong)",
 whiteSpace: "nowrap",
 }}
 >
 + Add Stakeholder Lead
                </button>
              </div>

 {/* Scheduled Follow-up HUD Bar */}
 {(() => {
 const openFollowups = selectedConv.lead_360?.followups?.filter(f => f.status === "open") || [];
 const nextFollowup = openFollowups[0];
 return (
                  <div style={{
 padding: "9px 20px",
 background: nextFollowup ? (nextFollowup.priority === "high" ? "var(--ip-error-soft)" : "var(--ip-success-soft)") : "var(--ip-paper)",
 borderBottom: "1px solid var(--ip-surface-2)",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 gap: 12,
 fontSize: 12.5,
 }}>
 {nextFollowup ? (
                      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                        <span style={{
 padding: "2px 8px",
 borderRadius: 6,
 fontSize: 10.5,
 fontWeight: 800,
 textTransform: "uppercase",
 background: nextFollowup.priority === "high" ? "#e11d48" : "var(--ip-success)",
 color: "var(--ip-on-primary)",
 }}>
 {nextFollowup.priority} FOLLOW-UP
                        </span>
                        <strong style={{ color: "var(--ip-ink)" }}>{nextFollowup.title}</strong>
                        <span style={{ color: "var(--ip-muted)" }}>
 → Contact: <strong>{nextFollowup.contact_name || selectedConv.lead_name}</strong>
                        </span>
                        <span style={{ color: "var(--ip-muted)" }}>
 Due: {nextFollowup.due_at ? new Date(nextFollowup.due_at).toLocaleString([], { dateStyle: "short", timeStyle: "short" }) : "Today"}
                        </span>
                      </div>
 ) : (
                      <div style={{ color: "var(--ip-muted)", display: "flex", alignItems: "center", gap: 6 }}>
                        <span><UiIcon name="spark" size={16} /></span>
                        <span>No pending follow-ups scheduled for this account.</span>
                      </div>
 )}
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
 {nextFollowup && (
                        <button
 type="button"
 onClick={() => handleCompleteFollowup(nextFollowup.id)}
 style={{
 padding: "4px 10px",
 borderRadius: 6,
 background: "var(--ip-success)",
 color: "var(--ip-on-success)",
 border: "none",
 fontSize: 11.5,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 ✓ Mark Complete
                        </button>
 )}
                      <button
 type="button"
 onClick={() => setIsCreatingFollowup(true)}
 style={{
 padding: "4px 10px",
 borderRadius: 6,
 background: "var(--ip-surface)",
 color: "var(--ip-ink)",
 border: "1px solid var(--ip-line-strong)",
 fontSize: 11.5,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 + Schedule Follow-up
                      </button>
                    </div>
                  </div>
 );
 })()}

 {/* Inline Lead Profile Modifier Drawer */}
 {isEditingLead && (
                <form
 onSubmit={handleSaveLeadProfile}
 style={{
 background: "var(--ip-paper)",
 borderBottom: "1px solid var(--ip-line)",
 padding: "16px 20px",
 display: "grid",
 gridTemplateColumns: "1fr 1fr",
 gap: 12,
 }}
 className="anim-card-rise"
 >
                  <div>
                    <label style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", display: "block" }}>Company Name</label>
                    <input
 value={leadForm.company_name}
 onChange={(e) => setLeadForm({ ...leadForm, company_name: e.target.value })}
 style={{ width: "100%", padding: "6px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 12 }}
                    />
                  </div>
                  <div>
                    <label style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", display: "block" }}>Decision Maker Title</label>
                    <input
 value={leadForm.designation}
 onChange={(e) => setLeadForm({ ...leadForm, designation: e.target.value })}
 style={{ width: "100%", padding: "6px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 12 }}
                    />
                  </div>
                  <div>
                    <label style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", display: "block" }}>Official Email</label>
                    <input
 value={leadForm.email}
 onChange={(e) => setLeadForm({ ...leadForm, email: e.target.value })}
 style={{ width: "100%", padding: "6px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 12 }}
                    />
                  </div>
                  <div>
                    <label style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", display: "block" }}>Phone Number</label>
                    <input
 value={leadForm.phone}
 onChange={(e) => setLeadForm({ ...leadForm, phone: e.target.value })}
 style={{ width: "100%", padding: "6px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 12 }}
                    />
                  </div>
                  <div style={{ gridColumn: "span 2", display: "flex", justifyContent: "flex-end", gap: 8 }}>
                    <button
 type="button"
 onClick={() => setIsEditingLead(false)}
 style={{ padding: "5px 12px", background: "var(--ip-surface)", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 12 }}
 >
 Cancel
                    </button>
                    <button
 type="submit"
 disabled={isSavingLead}
 style={{ padding: "5px 14px", background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", borderRadius: 6, fontSize: 12, fontWeight: 700 }}
 >
 {isSavingLead ? "Saving..." : "Save Updates"}
                    </button>
                  </div>
                </form>
 )}

 {/* Chronological Unified Omnichannel Message Stream */}
              <div style={{ flex: 1, overflowY: "auto", padding: 20, display: "flex", flexDirection: "column", gap: 14, background: "var(--ip-paper)" }}>
                <div style={{ textAlign: "center", margin: "4px 0 8px 0" }}>
                  <span style={{ fontSize: 11, color: "var(--ip-muted)", background: "var(--ip-surface)", padding: "3px 10px", borderRadius: 999, border: "1px solid var(--ip-line)" }}>
 Customer conversation history
                  </span>
                </div>

 {selectedConv.messages && selectedConv.messages.length > 0 ? (
 selectedConv.messages.map((m) => {
 const isOutbound = m.direction === "outbound";
 const isNote = m.direction === "note";
 const chBadge = getChannelBadge(m.channel);

 if (isNote) {
 return (
                        <div
 key={m.id}
 style={{
 background: "var(--ip-warning-soft)",
 border: "1px solid var(--ip-warning-soft)",
 borderRadius: 10,
 padding: "10px 14px",
 fontSize: 12.5,
 color: "#78350f",
 maxWidth: "85%",
 margin: "0 auto",
 }}
 >
                          <div style={{ fontWeight: 700, fontSize: 11, display: "flex", alignItems: "center", gap: 6, marginBottom: 4 }}>
                            <span>{m.is_bot_draft ? "PulseFlow reply draft" : "Internal note"}</span>
                            <span>• {new Date(m.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
                          </div>
                          <div style={{ whiteSpace: "pre-wrap" }}>{m.body}</div>
                          {m.is_bot_draft && selectedConv.channel === "whatsapp" && (
                            <button type="button" className="secondary" onClick={() => {
                              injectComposerText(m.body);
                            }}>Use draft in reply</button>
                          )}
                        </div>
 );
 }

 return (
                      <div
 key={m.id}
 style={{
 display: "flex",
 flexDirection: "column",
 alignItems: isOutbound ? "flex-end" : "flex-start",
 }}
 >
 {/* Channel Badge Indicator */}
                        <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 4, padding: "0 4px" }}>
                          <span style={{
 fontSize: 10,
 fontWeight: 700,
 padding: "1px 6px",
 borderRadius: 4,
 background: chBadge.bg,
 color: chBadge.text,
 border: `1px solid ${chBadge.border}`,
 }}>
 <ChannelBrandIcon channel={m.channel} size={11} /> {chBadge.label}
                          </span>
                          <span style={{ fontSize: 10.5, color: "var(--ip-muted)" }}>
 {new Date(m.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                          </span>
                        </div>

 {/* Message Bubble */}
                        <div
 style={{
 maxWidth: "85%",
 borderRadius: isOutbound ? "12px 0 12px 12px" : "0 12px 12px 12px",
 padding: "12px 16px",
 fontSize: 13,
 lineHeight: 1.5,
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.05)",
 background: isOutbound
 ? m.channel === "whatsapp" ? "var(--ip-success-soft)" : m.channel === "instagram" ? "#fce7f3" : "var(--ip-secondary-soft)"
 : "var(--ip-surface)",
 border: isOutbound
 ? m.channel === "whatsapp" ? "1px solid var(--ip-success-soft)" : m.channel === "instagram" ? "1px solid #fbcfe8" : "1px solid #bfdbfe"
 : "1px solid var(--ip-line)",
 color: "var(--ip-ink)",
 }}
 >
 {m.subject && (
                            <div style={{ fontWeight: 700, fontSize: 12, marginBottom: 4, color: "var(--ip-muted)", borderBottom: "1px solid rgba(0,0,0,0.06)", paddingBottom: 4 }}>
 Subject: {m.subject}
                            </div>
 )}
                          <div style={{ whiteSpace: "pre-wrap" }}>{m.body}</div>

                          <div style={{ display: "flex", justifyContent: "flex-end", alignItems: "center", gap: 4, marginTop: 6, fontSize: 10, color: "var(--ip-muted)" }}>
                            <span>{isOutbound ? "Sent by your team" : "Inbound customer"}</span>
 {isOutbound && (
   <span title={m.error || undefined} style={{ fontWeight: 700, color: m.status === "failed" ? "var(--ip-error, #b91c1c)" : m.status === "read" || m.status === "delivered" ? "var(--ip-success)" : "var(--ip-muted)" }}>
     {m.status === "read" ? "✓✓ Read"
       : m.status === "delivered" ? "✓✓ Delivered"
       : m.status === "sent" ? "✓ Sent"
       : m.status === "queued" ? "… Sending"
       : m.status === "failed" ? "⚠ Failed"
       : m.status}
   </span>
 )}
                          </div>
                        </div>
                      </div>
 );
 })
 ) : (
                  <div style={{ textAlign: "center", padding: 40, color: "var(--ip-muted)" }}>No messages recorded yet in this stream.</div>
 )}
              </div>

 {/* Unified multi-channel composer */}
              <UnifiedComposer
 conversation={{
 id: selectedConv.id,
 channel: selectedConv.channel,
 subject: selectedConv.subject,
 lead_id: selectedConv.lead_id,
 lead_name: selectedConv.lead_name,
 lead_email: selectedConv.lead_email,
 lead_phone: selectedConv.lead_phone,
 participants: [
   ...(selectedConv.lead_email ? [selectedConv.lead_email] : []),
   ...((selectedConv.lead_360?.contacts || []).map((c) => c.email).filter(Boolean) as string[]),
 ],
 messages: selectedConv.messages,
 }}
 channelCaps={channelCaps}
 injectText={composerInject}
 onSent={() => {
 if (selectedConvId) {
 loadConversationDetail(selectedConvId);
 loadConversations(selectedConvId);
 }
 }}
 />
            </>
 ) : (
            <div style={{ display: "flex", alignItems: "center", justifyContent: "center", height: "100%", color: "var(--ip-muted)" }}>
 Select a conversation to view the omnichannel stream.
            </div>
 )}
        </div>

 {/* ---------------------------------------------------------------------
 PANE 3: LEAD 360 & ORGANIZATION CONTEXT COMMAND PANEL
 --------------------------------------------------------------------- */}
        {selectedConv?.lead_360 ? (
        <div style={{
 background: "var(--ip-surface)",
 borderRadius: 14,
 border: "1px solid var(--ip-line)",
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.04)",
 display: "flex",
 flexDirection: "column",
 gap: 16,
 padding: 18,
 maxHeight: "780px",
 overflowY: "auto",
 }}>
          {selectedConv.lead_id && (
            <CustomerIntelligencePanel leadId={selectedConv.lead_id} />
          )}
          <div>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 2 }}>
              <span style={{ fontSize: 11, fontWeight: 800, color: "var(--ip-primary)", textTransform: "uppercase", letterSpacing: "0.06em" }}>
 Enterprise Organization 360
              </span>
 {selectedConv?.lead_360?.is_customer ? (
                <span style={{ fontSize: 10.5, fontWeight: 800, background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "2px 8px", borderRadius: 4, border: "1px solid var(--ip-success-soft)" }}>
 Customer Account
                </span>
 ) : (
                <span style={{ fontSize: 10.5, fontWeight: 800, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", padding: "2px 8px", borderRadius: 4, border: "1px solid var(--ip-line-strong)" }}>
 Prospect Lead
                </span>
 )}
            </div>
            <h3 style={{ fontSize: 17, fontWeight: 800, color: "var(--ip-ink)", margin: "2px 0 0 0" }}>
 {selectedConv?.lead_360?.company_name || selectedConv?.lead_name || "Account Profile"}
            </h3>
          </div>

 {/* Organization Intelligence Card */}
          <div style={{ background: "var(--ip-paper)", borderRadius: 10, padding: 14, border: "1px solid var(--ip-line)", display: "flex", flexDirection: "column", gap: 8, fontSize: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ color: "var(--ip-muted)" }}>Account Type:</span>
              <strong style={{ color: selectedConv?.lead_360?.is_customer ? "var(--ip-success)" : "var(--ip-primary)" }}>
 {selectedConv?.lead_360?.is_customer ? "Customer" : "Prospect"}
              </strong>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ color: "var(--ip-muted)" }}>Industry:</span>
              <strong style={{ color: "var(--ip-ink)" }}>{selectedConv?.lead_360?.industry || "Unavailable"}</strong>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ color: "var(--ip-muted)" }}>Headquarters:</span>
              <strong style={{ color: "var(--ip-ink)" }}>{selectedConv?.lead_360?.location || "Unavailable"}</strong>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ color: "var(--ip-muted)" }}>Revenue Tier:</span>
              <strong style={{ color: "var(--ip-ink)" }}>{selectedConv?.lead_360?.revenue || "₹ 45 Cr"}</strong>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ color: "var(--ip-muted)" }}>Statutory GSTIN:</span>
              <span style={{ fontFamily: "monospace", color: "var(--ip-success)", fontWeight: 700 }}>
 {selectedConv?.lead_360?.extra?.gstin || "Unavailable"}
              </span>
            </div>
          </div>

 {/* =========================================================================
 PROPER FOLLOW-UPS & CADENCE CENTER
 ========================================================================= */}
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <strong style={{ fontSize: 13, color: "var(--ip-ink)" }}>Scheduled Follow-ups</strong>
                <span style={{ fontSize: 11, background: "var(--ip-error-soft)", color: "var(--ip-error)", fontWeight: 800, padding: "1px 6px", borderRadius: 10 }}>
 {selectedConv?.lead_360?.followups?.filter(f => f.status === "open").length || 0} Open
                </span>
              </div>
              <button
 type="button"
 onClick={() => setIsCreatingFollowup(true)}
 style={{
 fontSize: 11,
 color: "var(--ip-primary)",
 fontWeight: 700,
 background: "none",
 border: "none",
 cursor: "pointer",
 padding: 0,
 }}
 >
 + Schedule Follow-up
              </button>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
 {selectedConv?.lead_360?.followups && selectedConv.lead_360.followups.length > 0 ? (
 selectedConv.lead_360.followups.map((f) => {
 const isOpen = f.status === "open";
 return (
                    <div
 key={f.id}
 style={{
 background: isOpen ? "var(--ip-surface)" : "var(--ip-paper)",
 border: isOpen ? (f.priority === "high" ? "1px solid var(--ip-error-soft)" : "1px solid var(--ip-line-strong)") : "1px solid var(--ip-line)",
 borderRadius: 8,
 padding: "10px 12px",
 boxShadow: isOpen ? "0 1px 3px rgba(15, 23, 42, 0.04)" : "none",
 opacity: isOpen ? 1 : 0.75,
 }}
 >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                        <div style={{ flex: 1 }}>
                          <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 3 }}>
                            <span style={{
 fontSize: 9.5,
 fontWeight: 800,
 textTransform: "uppercase",
 padding: "1px 5px",
 borderRadius: 4,
 background: f.priority === "high" ? "var(--ip-error-soft)" : "var(--ip-surface-2)",
 color: f.priority === "high" ? "var(--ip-error)" : "var(--ip-muted)",
 }}>
 {f.priority}
                            </span>
                            <span style={{
 fontSize: 9.5,
 fontWeight: 700,
 padding: "1px 5px",
 borderRadius: 4,
 background: isOpen ? "var(--ip-warning-soft)" : "var(--ip-success-soft)",
 color: isOpen ? "var(--ip-warning)" : "var(--ip-success)",
 }}>
 {isOpen ? "PENDING" : "COMPLETED ✓"}
                            </span>
                          </div>
                          <div style={{ fontSize: 12.5, fontWeight: 700, color: "var(--ip-ink)", textDecoration: isOpen ? "none" : "line-through" }}>
 {f.title}
                          </div>
 {f.description && (
                            <div style={{ fontSize: 11.5, color: "var(--ip-muted)", marginTop: 2 }}>{f.description}</div>
 )}
                          <div style={{ fontSize: 11, color: "var(--ip-muted)", marginTop: 4, display: "flex", alignItems: "center", gap: 6 }}>
                            <span> {f.contact_name || selectedConv.lead_name}</span>
 {f.due_at && (
                              <span>• {new Date(f.due_at).toLocaleDateString([], { month: "short", day: "numeric" })} at {new Date(f.due_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
 )}
                          </div>
                        </div>

 {isOpen && (
                          <button
 type="button"
 onClick={() => handleCompleteFollowup(f.id)}
 title="Mark follow-up completed"
 style={{
 padding: "4px 8px",
 borderRadius: 6,
 background: "var(--ip-success-soft)",
 color: "var(--ip-success)",
 border: "1px solid var(--ip-success-soft)",
 fontSize: 11,
 fontWeight: 700,
 cursor: "pointer",
 whiteSpace: "nowrap",
 }}
 >
 ✓ Done
                          </button>
 )}
                      </div>
                    </div>
 );
 })
 ) : (
                <div style={{ background: "var(--ip-paper)", padding: "14px", borderRadius: 8, border: "1px dashed var(--ip-line-strong)", textAlign: "center", fontSize: 12, color: "var(--ip-muted)" }}>
 No follow-ups recorded yet. Click above to schedule one.
                </div>
 )}
            </div>
          </div>

 {/* =========================================================================
 PEOPLE / BUYING COMMITTEE (INDIVIDUAL LEADS INSIDE ORGANIZATION)
 ========================================================================= */}
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <strong style={{ fontSize: 13, color: "var(--ip-ink)" }}>
 Stakeholder Leads ({selectedConv?.lead_360?.contacts?.length || 0})
              </strong>
              <button
 type="button"
 onClick={() => setIsAddingContact(true)}
 style={{
 fontSize: 11,
 color: "var(--ip-primary)",
 fontWeight: 700,
 background: "none",
 border: "none",
 cursor: "pointer",
 padding: 0,
 }}
 >
 + Add Stakeholder
              </button>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
 {selectedConv?.lead_360?.contacts && selectedConv.lead_360.contacts.length > 0 ? (
 selectedConv.lead_360.contacts.map((c) => {
 const isFiltered = activeContactId === c.id;
 return (
                    <div
 key={c.id}
 style={{
 padding: "10px 12px",
 background: isFiltered ? "var(--ip-primary-soft)" : "var(--ip-surface)",
 border: isFiltered ? "1px solid var(--ip-primary)" : "1px solid var(--ip-line)",
 borderRadius: 8,
 fontSize: 12,
 boxShadow: "0 1px 2px rgba(15, 23, 42, 0.04)",
 }}
 >
                      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 8 }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                          <div style={{
 width: 32,
 height: 32,
 borderRadius: "50%",
 background: "var(--ip-ink)",
 color: "var(--ip-on-primary)",
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 fontWeight: 700,
 fontSize: 12,
 flexShrink: 0,
 }}>
 {c.name ? c.name.charAt(0) : "P"}
                          </div>
                          <div>
                            <strong style={{ color: "var(--ip-ink)", fontSize: 13, display: "block" }}>{c.name}</strong>
                            <span style={{ color: "var(--ip-muted)", fontSize: 11 }}>{c.title || c.department || "Stakeholder"}</span>
                          </div>
                        </div>

 {c.is_key_decision_maker ? (
                          <span style={{ fontSize: 9.5, fontWeight: 800, background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "1px 6px", borderRadius: 4, whiteSpace: "nowrap" }}>
 Decision Maker
                          </span>
 ) : (
                          <span style={{ fontSize: 9.5, fontWeight: 700, background: "var(--ip-surface-2)", color: "var(--ip-muted)", padding: "1px 6px", borderRadius: 4, whiteSpace: "nowrap" }}>
 Evaluator
                          </span>
 )}
                      </div>

 {/* Contact Channels & Direct Triggers */}
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 8, paddingTop: 6, borderTop: "1px solid var(--ip-surface-2)", fontSize: 11.5 }}>
                        <div style={{ color: "var(--ip-muted)" }}>
 {c.phone && <span> {c.phone}</span>}
 {c.email && <span style={{ marginLeft: 6 }}> {c.email}</span>}
                        </div>
                        <div style={{ display: "flex", gap: 4 }}>
                          <button
 type="button"
 title="Direct WhatsApp"
 onClick={() => {
 if (c.phone) injectComposerText(`Hi ${c.name?.split(" ")[0]}, `);
 }}
 style={{ background: "var(--ip-success-soft)", border: "1px solid var(--ip-success-soft)", color: "var(--ip-success)", borderRadius: 4, padding: "2px 6px", fontSize: 11, cursor: "pointer" }}
 >
                            
                          </button>
                          <Link
 href="/telephony"
 title="Direct Softphone Call"
 style={{ background: "var(--ip-secondary-soft)", border: "1px solid #bae6fd", color: "var(--ip-info)", borderRadius: 4, padding: "2px 6px", fontSize: 11, textDecoration: "none" }}
 ><UiIcon name="phone" size={16} /></Link>
 {c.linkedin_url && (
                            <a
 href={c.linkedin_url}
 target="_blank"
 rel="noreferrer"
 title="LinkedIn Profile"
 style={{ background: "var(--ip-primary-soft)", border: "1px solid var(--ip-line-strong)", color: "var(--ip-primary)", borderRadius: 4, padding: "2px 6px", fontSize: 11, textDecoration: "none" }}
 ><UiIcon name="briefcase" size={16} /></a>
 )}
                        </div>
                      </div>
                    </div>
 );
 })
 ) : (
                <div style={{ background: "var(--ip-paper)", padding: "12px", borderRadius: 8, border: "1px dashed var(--ip-line-strong)", textAlign: "center", fontSize: 12, color: "var(--ip-muted)" }}>
 No contacts linked yet.
                </div>
 )}
            </div>
          </div>

          <section>
            <h4>Pipeline deals</h4>
            {selectedConv.lead_360.opportunities.length ? (
              <ul>
                {selectedConv.lead_360.opportunities.map(deal => (
                  <li key={deal.id}>{deal.name} ? {deal.stage}</li>
                ))}
              </ul>
            ) : <p>No deals linked to this lead.</p>}
            <Link href="/deal-rooms">Open deal rooms</Link>
          </section>
          <section>
            <h4>Recent account activity</h4>
            {selectedConv.lead_360.recent_activities.length ? (
              <ul>
                {selectedConv.lead_360.recent_activities.map(activity => (
                  <li key={activity.id}>{activity.subject || activity.activity_type}</li>
                ))}
              </ul>
            ) : <p>No recent activity recorded.</p>}
          </section>
        </div>
        ) : (
          <aside className={workspace.inboxContextEmpty}>
            <strong>Account profile</strong>
            <p>{selectedConv ? "Lead details are unavailable for this conversation." : "Select a conversation to see its linked account."}</p>
          </aside>
        )}
      </div>

 {/* =========================================================================
 MODAL 1: SCHEDULE NEW FOLLOW-UP TASK
 ========================================================================= */}
 {isCreatingFollowup && (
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
 onSubmit={handleCreateFollowup}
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
                <strong style={{ fontSize: 17, color: "var(--ip-ink)" }}>Schedule Follow-up</strong>
              </div>
              <button
 type="button"
 onClick={() => setIsCreatingFollowup(false)}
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
 value={newFollowup.title}
 onChange={(e) => setNewFollowup({ ...newFollowup, title: e.target.value })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                />
              </div>

              <div>
                <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 4 }}>
 Assign to Stakeholder Lead
                </label>
                <select
 value={newFollowup.contact_id}
 onChange={(e) => setNewFollowup({ ...newFollowup, contact_id: e.target.value })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13, background: "var(--ip-surface)" }}
 >
                  <option value="">-- General Account Follow-up --</option>
 {selectedConv?.lead_360?.contacts?.map((c) => (
                    <option key={c.id} value={c.id}>
 {c.name} ({c.title || c.department || "Stakeholder"})
                    </option>
 ))}
                </select>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                <div>
                  <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 4 }}>
 Priority
                  </label>
                  <select
 value={newFollowup.priority}
 onChange={(e) => setNewFollowup({ ...newFollowup, priority: e.target.value as any })}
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
 value={newFollowup.due_at}
 onChange={(e) => setNewFollowup({ ...newFollowup, due_at: e.target.value })}
 style={{ width: "100%", padding: "7px 10px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 12 }}
                  />
                </div>
              </div>

              <div>
                <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 4 }}>
 Follow-up Notes / Context
                </label>
                <textarea
 rows={2}
 placeholder="Notes, required documents, or discussion agenda..."
 value={newFollowup.description}
 onChange={(e) => setNewFollowup({ ...newFollowup, description: e.target.value })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 12.5 }}
                />
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 10 }}>
                <button
 type="button"
 onClick={() => setIsCreatingFollowup(false)}
 style={{ padding: "8px 16px", borderRadius: 6, background: "var(--ip-surface-2)", border: "1px solid var(--ip-line-strong)", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
 >
 Cancel
                </button>
                <button
 type="submit"
 disabled={isSavingFollowup}
 style={{ padding: "8px 20px", borderRadius: 6, background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", fontSize: 13, fontWeight: 700, cursor: "pointer" }}
 >
 {isSavingFollowup ? "Scheduling..." : "Schedule Follow-up"}
                </button>
              </div>
            </div>
          </form>
        </div>
 )}

 {/* =========================================================================
 MODAL 2: ADD STAKEHOLDER PERSON LEAD
 ========================================================================= */}
 {isAddingContact && (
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
 onSubmit={handleAddContact}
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
                <span style={{ fontSize: 20 }}><UiIcon name="user" size={16} /></span>
                <strong style={{ fontSize: 17, color: "var(--ip-ink)" }}>Add Stakeholder Lead</strong>
              </div>
              <button
 type="button"
 onClick={() => setIsAddingContact(false)}
 style={{ background: "none", border: "none", fontSize: 18, color: "var(--ip-muted)", cursor: "pointer" }}
 >
 ✕
              </button>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div>
                <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 4 }}>
 Full Name *
                </label>
                <input
 required
 placeholder="e.g. Vikram Patil"
 value={newContact.name}
 onChange={(e) => setNewContact({ ...newContact, name: e.target.value })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                />
              </div>

              <div>
                <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 4 }}>
 Designation / Role *
                </label>
                <input
 required
 placeholder="e.g. Managing Director &amp; Chief Evaluator"
 value={newContact.title}
 onChange={(e) => setNewContact({ ...newContact, title: e.target.value })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                />
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                <div>
                  <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 4 }}>
 Email
                  </label>
                  <input
 type="email"
 placeholder="vikram@company.com"
 value={newContact.email}
 onChange={(e) => setNewContact({ ...newContact, email: e.target.value })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                  />
                </div>

                <div>
                  <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 4 }}>
 Direct Phone / WhatsApp
                  </label>
                  <input
 placeholder="+91 98201 54321"
 value={newContact.phone}
 onChange={(e) => setNewContact({ ...newContact, phone: e.target.value })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                  />
                </div>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                <div>
                  <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 4 }}>
 Department
                  </label>
                  <input
 placeholder="Engineering / Procurement"
 value={newContact.department}
 onChange={(e) => setNewContact({ ...newContact, department: e.target.value })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                  />
                </div>

                <div>
                  <label style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", display: "block", marginBottom: 4 }}>
 Seniority
                  </label>
                  <select
 value={newContact.seniority}
 onChange={(e) => setNewContact({ ...newContact, seniority: e.target.value })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 6, border: "1px solid var(--ip-line-strong)", fontSize: 13, background: "var(--ip-surface)" }}
 >
                    <option value="C-Level">C-Level / MD</option>
                    <option value="VP">VP / Executive</option>
                    <option value="Director">Director / Head</option>
                    <option value="Manager">Manager / Lead</option>
                  </select>
                </div>
              </div>

              <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 4 }}>
                <input
 type="checkbox"
 id="decision-maker-cb"
 checked={newContact.is_key_decision_maker}
 onChange={(e) => setNewContact({ ...newContact, is_key_decision_maker: e.target.checked })}
                />
                <label htmlFor="decision-maker-cb" style={{ fontSize: 12, color: "var(--ip-ink)", cursor: "pointer", margin: 0 }}>
 Key Decision Maker in Buying Committee
                </label>
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 12 }}>
                <button
 type="button"
 onClick={() => setIsAddingContact(false)}
 style={{ padding: "8px 16px", borderRadius: 6, background: "var(--ip-surface-2)", border: "1px solid var(--ip-line-strong)", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
 >
 Cancel
                </button>
                <button
 type="submit"
 disabled={isSavingContact}
 style={{ padding: "8px 20px", borderRadius: 6, background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", fontSize: 13, fontWeight: 700, cursor: "pointer" }}
 >
 {isSavingContact ? "Saving..." : "Add Stakeholder"}
                </button>
              </div>
            </div>
          </form>
        </div>
 )}

      {/* Channel Capabilities Boundary & SLA Summary */}
      <div style={{ marginTop: 18, padding: "14px 18px", borderRadius: 12, border: "1px solid var(--ip-line)", background: "var(--ip-surface)", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
        <div style={{ fontSize: 12.5, color: "var(--ip-muted)" }}>
          <strong>Omnichannel SLA &amp; Capability Guard:</strong>{" "}
          {slaSummary
            ? `Open: ${slaSummary.open_count ?? "unavailable"} · Breached: ${slaSummary.breached_count ?? "unavailable"} · Compliance: ${slaSummary.compliance_pct == null ? "unavailable" : `${slaSummary.compliance_pct}%`}`
            : "Click to load live SLA metrics and authorized channel capabilities."}
          {channelCaps.length > 0 && (
            <span style={{ marginLeft: 12, color: "var(--ip-muted)" }}>
              ({channelCaps.map((c) => `${c.channel}: ${c.capabilities.length > 0 ? c.capabilities.join("/") : "restricted"}`).join(" · ")})
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={async () => {
            const [sRes, cRes] = await Promise.all([
              fetchWithAuth(`${API_BASE}/inbox/sla-summary`),
              fetchWithAuth(`${API_BASE}/inbox/channels/capabilities`),
            ]);
            if (sRes.ok) setSlaSummary(await sRes.json());
            if (cRes.ok) setChannelCaps((await cRes.json()).channels || []);
          }}
          style={{ padding: "6px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", background: "var(--ip-paper)", fontSize: 12, fontWeight: 600, cursor: "pointer" }}
        >
          Check SLA &amp; Channels
        </button>
      </div>
    </div>
 );
}
