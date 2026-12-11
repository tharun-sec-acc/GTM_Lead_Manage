"use client";

import React, { useState, useEffect, useRef, useCallback } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "../lib/auth-context";
import { getApiBase } from "../lib/api-config";
import { workspaces } from "../lib/workspace-nav";
import UiIcon, { type IconName } from "./ui-icon";
import ExplorerGeometry from "./explorer-geometry";

interface SearchResultItem {
 type: "lead" | "contact" | "deal" | "ticket" | "project" | "task" | "invoice" | "bot_flow" | "ad_campaign";
 id: string;
 title: string;
 subtitle: string;
 url: string;
 lead_id?: string;
 is_customer?: boolean;
}

interface QuickAction {
 type: "quick_action";
 id: string;
 title: string;
 subtitle: string;
 url: string;
 icon: IconName;
 badge: string;
}

type PaletteItem = SearchResultItem | QuickAction;

interface AISearchData {
 intent: string;
 summary: string;
 confidence: number;
 extracted_filters: {
 locations?: string[];
 products?: string[];
 priorities?: string[];
 is_overdue?: boolean;
 is_customer?: boolean;
 min_amount?: number | null;
 };
 suggested_actions?: Array<{
 label: string;
 url: string;
 badge: string;
 icon: string;
 }>;
 facets?: Record<string, number>;
}

interface AskInsightPilotsResponse {
 query_type: string;
 title: string;
 summary: string;
 data?: Record<string, any>;
 recommendations?: string[];
 action_link?: string;
}

interface Lead360Dossier {
 lead: {
 id: string;
 company_name: string;
 domain: string;
 industry: string;
 designation: string;
 location: string;
 email: string;
 phone: string;
 revenue: string;
 score: number;
 lifecycle_stage: string;
 is_customer: boolean;
 entity_type: string;
 remarks: string;
 extra: Record<string, any>;
 created_at: string;
 };
 contacts: Array<{
 id: string;
 name: string;
 title: string;
 email: string;
 phone?: string;
 department?: string;
 seniority?: string;
 linkedin_url?: string;
 location?: string;
 is_key_decision_maker?: boolean;
 open_followups_count?: number;
 }>;
 timeline: Array<{
 id: string;
 activity_type: string;
 subject: string;
 body: string;
 occurred_at: string;
 }>;
 meetings: Array<{
 id: string;
 title: string;
 scheduled_start: string;
 scheduled_end: string;
 status: string;
 meeting_type: string;
 join_url: string;
 description: string;
 summary: string;
 meeting_minutes: string;
 structured_analysis?: {
 meddic?: {
 metrics?: string;
 economic_buyer?: string;
 decision_criteria?: string;
 decision_process?: string;
 identify_pain?: string;
 champion?: string;
 };
 };
 customer_requirements?: string[];
 customer_pain_points?: string[];
 decisions?: string[];
 next_steps?: string[];
 }>;
 followups: Array<{
 id: string;
 title: string;
 description: string;
 priority: string;
 status: string;
 due_at: string;
 contact_id?: string;
 contact_name?: string;
 completed_at?: string;
 }>;
 messages: Array<{
 id: string;
 direction: "inbound" | "outbound";
 channel: string;
 body: string;
 sent_at: string;
 sender: string;
 }>;
 deals: Array<{
 id: string;
 name: string;
 amount_cents: number;
 stage: string;
 probability: number;
 }>;
 commercials: {
 arr: string;
 fleet_size?: number;
 erp?: string;
 cin?: string;
 gstin?: string;
 deal_room_slug?: string;
 deal_room_url?: string;
 aadhaar_esign_status?: string;
 };
}

const DEFAULT_QUICK_ACTIONS: QuickAction[] = [
 {
 type: "quick_action",
 id: "action-prospector",
 title: "Multi-Source Lead Generator & Radar",
 subtitle: "Google Maps, Apollo, Clay waterfall, Tracxn & OSINT corporate radar",
 url: "/prospecting",
 icon: "target",
 badge: "Prospector",
 },
 {
 type: "quick_action",
 id: "action-privileges",
 title: "Central Privilege Allocation & RBAC Hub",
 subtitle: "Allocate user module permissions, role presets & tenant data scope",
 url: "/settings/privileges",
 icon: "shield",
 badge: "Security",
 },
 {
 type: "quick_action",
 id: "action-omnichannel",
 title: "Omnichannel Unified Inbox (Lead 360)",
 subtitle: "Unified WhatsApp, Instagram, LinkedIn, Email & Organization 360",
 url: "/omnichannel",
 icon: "inbox",
 badge: "Omnichannel",
 },
 {
 type: "quick_action",
 id: "action-signals",
 title: "Signal Radar (24/7 Moat)",
 subtitle: "Real-time trigger surveillance, MCA/GST filings & closed-lost resurrection",
 url: "/signals",
 icon: "radio",
 badge: "Signals",
 },
 {
 type: "quick_action",
 id: "action-deal-rooms",
 title: "Autonomous Deal Rooms & MAPs",
 subtitle: "Mutual action plans, buyer dwell telemetry & native e-Signatures",
 url: "/deal-rooms",
 icon: "folder",
 badge: "Deal Rooms",
 },
 {
 type: "quick_action",
 id: "action-renewals",
 title: "Renewals & Expansion Pipeline",
 subtitle: "Automated 90/60/30-day countdowns, upsell triggers & QBR generator",
 url: "/renewals",
 icon: "refresh",
 badge: "Renewals",
 },
 {
 type: "quick_action",
 id: "action-leads",
 title: "Prospecting & Accounts",
 subtitle: "Search verified companies, domains, and buying committees",
 url: "/dashboard#companies",
 icon: "companies",
 badge: "Leads",
 },
 {
 type: "quick_action",
 id: "action-crm",
 title: "CRM & Pipelines",
 subtitle: "Manage active deals, stages, close dates, and predictive deal risk",
 url: "/crm",
 icon: "briefcase",
 badge: "CRM",
 },
];

const NAV_PAGES: QuickAction[] = workspaces.flatMap((ws) =>
 ws.subItems.map((sub) => ({
  type: "quick_action" as const,
  id: `nav-${ws.id}-${sub.href}`,
  title: sub.label,
  subtitle: `${ws.label} — ${sub.description}`,
  url: sub.href,
  icon: ws.icon,
  badge: ws.label,
 }))
);

const SETTINGS_PAGES: QuickAction[] = [
 { type: "quick_action", id: "set-profile", title: "Profile Settings", subtitle: "Personal information, appearance and password", url: "/settings/profile", icon: "user", badge: "Settings" },
 { type: "quick_action", id: "set-organization", title: "Organization Settings", subtitle: "Workspace profile, security policy and data export", url: "/settings/organization", icon: "companies", badge: "Settings" },
 { type: "quick_action", id: "set-team", title: "Team & Roles", subtitle: "Invite members and manage workspace roles", url: "/settings/team", icon: "users", badge: "Settings" },
 { type: "quick_action", id: "set-privileges", title: "Access Permissions", subtitle: "Role-based access control and module privileges", url: "/settings/privileges", icon: "key", badge: "Settings" },
 { type: "quick_action", id: "set-integrations", title: "Integrations", subtitle: "Connected tools, credentials vault and provider status", url: "/settings/integrations", icon: "plug", badge: "Settings" },
 { type: "quick_action", id: "set-email-accounts", title: "Email Accounts", subtitle: "Gmail and Outlook sender configuration", url: "/settings/email-accounts", icon: "mail", badge: "Settings" },
 { type: "quick_action", id: "set-billing", title: "Billing & Plan", subtitle: "Subscription, usage and invoices", url: "/settings/billing", icon: "card", badge: "Settings" },
 { type: "quick_action", id: "set-health", title: "System Health", subtitle: "Runtime diagnostics and integration status", url: "/settings/health", icon: "cpu", badge: "Settings" },
 { type: "quick_action", id: "set-quality", title: "Quality Registry", subtitle: "Automated feature verification registry", url: "/admin/quality", icon: "checkCircle", badge: "Admin" },
 { type: "quick_action", id: "set-zoho", title: "Zoho CRM Sync", subtitle: "Two-way Zoho CRM synchronization", url: "/zoho", icon: "link", badge: "Admin" },
];

const QUICK_SUGGESTIONS = [
 { label: " VRL Logistics Ltd", query: "VRL Logistics" },
 { label: " Tharun J S", query: "tharunjs" },
 { label: " Apex Precision", query: "Apex Precision" },
 { label: " Vikram Patil", query: "Vikram Patil" },
 { label: " Bharat Forge", query: "Bharat Forge" },
];

interface CommandPaletteProps {
 isOpen: boolean;
 onClose: () => void;
}

export default function CommandPalette({ isOpen, onClose }: CommandPaletteProps) {
 const router = useRouter();
 const { fetchWithAuth } = useAuth();
 const [activeTab, setActiveTab] = useState<"search" | "ask">("search");
 const [query, setQuery] = useState("");
 const [results, setResults] = useState<SearchResultItem[]>([]);
 const [aiSearch, setAiSearch] = useState<AISearchData | null>(null);
 const [selectedCategory, setSelectedCategory] = useState<string>("all");
 const [lead360, setLead360] = useState<Lead360Dossier | null>(null);
 const [lead360Tab, setLead360Tab] = useState<"journey" | "messages" | "meetings" | "followups" | "commercials">("journey");
 const [selectedIndex, setSelectedIndex] = useState(0);
 const [isLoading, setIsLoading] = useState(false);
 const [aiLoading, setAiLoading] = useState(false);
 const [aiResult, setAiResult] = useState<AskInsightPilotsResponse | null>(null);
 const [whatsappText, setWhatsappText] = useState("");
 const [whatsappSent, setWhatsappSent] = useState(false);
 const [completedTaskIds, setCompletedTaskIds] = useState<string[]>([]);
 const inputRef = useRef<HTMLInputElement>(null);
 const debounceTimerRef = useRef<NodeJS.Timeout | null>(null);

 const filteredResults =
 selectedCategory === "all"
 ? results
 : results.filter((r) => {
 if (selectedCategory === "task") return r.type === "task" || r.type === "project";
 return r.type === selectedCategory;
 });

 const searchQuery = query.trim().toLowerCase();
 const pageMatches = [...NAV_PAGES, ...SETTINGS_PAGES].filter((p) =>
 `${p.title} ${p.subtitle} ${p.badge}`.toLowerCase().includes(searchQuery)
 );
 const items: PaletteItem[] =
 query.trim().length >= 2 && activeTab === "search"
 ? [...pageMatches, ...filteredResults]
 : DEFAULT_QUICK_ACTIONS;

 useEffect(() => {
 if (isOpen) {
 const trigger = document.activeElement;
 setQuery("");
 setResults([]);
 setAiSearch(null);
 setSelectedCategory("all");
 setLead360(null);
 setAiResult(null);
 setSelectedIndex(0);
 setWhatsappSent(false);
 inputRef.current?.focus();
 return () => {
   if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus();
 };
 }
 }, [isOpen]);

 const loadLead360 = async (leadId: string) => {
 try {
 const res = await fetchWithAuth(`/api/leads/${leadId}/360`);
 if (res.ok) {
 const data = await res.json();
 setLead360(data);
 }
 } catch (err) {
 console.error("Failed to load Lead 360 dossier:", err);
 }
 };

 useEffect(() => {
 if (activeTab !== "search") return;
 if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);

 const trimmed = query.trim();
 if (trimmed.length < 2) {
 setResults([]);
 setAiSearch(null);
 setSelectedCategory("all");
 setLead360(null);
 setIsLoading(false);
 setSelectedIndex(0);
 return;
 }

 setIsLoading(true);
 debounceTimerRef.current = setTimeout(async () => {
 try {
 const res = await fetchWithAuth(`/search?q=${encodeURIComponent(trimmed)}&limit=25`);
 if (res.ok) {
 const data = await res.json();
 setResults(data.results || []);
 setAiSearch(data.ai_search || null);
 if (data.lead_360) {
 setLead360(data.lead_360);
 } else {
 setLead360(null);
 }
 } else {
 setResults([]);
 setAiSearch(null);
 setLead360(null);
 }
 } catch (err) {
 console.error("Global search error:", err);
 setResults([]);
 setAiSearch(null);
 setLead360(null);
 } finally {
 setIsLoading(false);
 setSelectedIndex(0);
 }
 }, 180);

 return () => {
 if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
 };
 }, [query, fetchWithAuth, activeTab]);

 const handleAskInsightPilots = async (promptText?: string) => {
 const text = (promptText || query).trim();
 if (!text) return;
 setAiLoading(true);
 setAiResult(null);
 try {
 const apiUrl = getApiBase();
 const res = await fetchWithAuth(`${apiUrl}/api/analytics/ask-insightpilots`, {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({ prompt: text }),
 });
 if (res.ok) {
 const data = await res.json();
 setAiResult(data);
 } else {
 const body = await res.json().catch(() => null);
 setAiResult({
 query_type: "error",
 title: "Analysis Error",
 summary: typeof body?.detail === "string" ? body.detail : "Could not execute the analyst query. Please try again.",
 });
 }
 } catch {
 setAiResult({
 query_type: "error",
 title: "Network Error",
 summary: "Unable to reach the InsightPilots analyst at the moment. Please try again.",
 });
 } finally {
 setAiLoading(false);
 }
 };

 const handleSelect = useCallback(
 (item: PaletteItem) => {
 if ("lead_id" in item && item.lead_id && item.type === "lead") {
 loadLead360(item.lead_id);
 return;
 }
 onClose();
 router.push(item.url);
 },
 [router, onClose]
 );

 const handleKeyDown = (e: React.KeyboardEvent) => {
 if (e.target !== inputRef.current) return;
 if (e.key === "ArrowDown") {
 e.preventDefault();
 setSelectedIndex((prev) => (prev < items.length - 1 ? prev + 1 : 0));
 } else if (e.key === "ArrowUp") {
 e.preventDefault();
 setSelectedIndex((prev) => (prev > 0 ? prev - 1 : items.length - 1));
 } else if (e.key === "Enter") {
 e.preventDefault();
 if (activeTab === "ask") {
 handleAskInsightPilots();
 } else if (items[selectedIndex]) {
 handleSelect(items[selectedIndex]);
 }
 }
 };

 const handleSendWhatsApp = () => {
 if (!whatsappText.trim()) return;
 if (lead360) {
 lead360.messages.push({
 id: "temp-" + Date.now(),
 direction: "outbound",
 channel: "whatsapp",
 body: whatsappText.trim(),
 sent_at: new Date().toISOString(),
 sender: "InsightPilots Agent",
 });
 }
 setWhatsappText("");
 setWhatsappSent(true);
 setTimeout(() => setWhatsappSent(false), 3500);
 };

 const handleToggleTask = (taskId: string) => {
 setCompletedTaskIds((prev) =>
 prev.includes(taskId) ? prev.filter((id) => id !== taskId) : [...prev, taskId]
 );
 };

 if (!isOpen) return null;

 const getTypeBadge = (type: string): { label: string; bg: string; text: string; icon: IconName } => {
 switch (type) {
 case "lead":
 return { label: "Organization", bg: "var(--ip-primary-soft)", text: "var(--ip-primary)", icon: "companies" };
 case "contact":
 return { label: "Stakeholder", bg: "var(--ip-warning-soft)", text: "var(--ip-warning)", icon: "user" };
 case "deal":
 return { label: "Deal", bg: "var(--ip-success-soft)", text: "var(--ip-success)", icon: "briefcase" };
 case "ticket":
 return { label: "Support", bg: "var(--ip-error-soft)", text: "var(--ip-error)", icon: "alert" };
 case "project":
 return { label: "Project", bg: "var(--ip-secondary-soft)", text: "var(--ip-secondary)", icon: "folder" };
 case "task":
 return { label: "Sprint Task", bg: "var(--ip-primary-soft)", text: "var(--ip-info)", icon: "checkCircle" };
 case "invoice":
 return { label: "Invoice", bg: "var(--ip-error-soft)", text: "var(--ip-error)", icon: "card" };
 case "bot_flow":
 return { label: "PulseBot", bg: "var(--ip-success-soft)", text: "var(--ip-success)", icon: "bolt" };
 case "ad_campaign":
 return { label: "Ad Form", bg: "var(--ip-accent-soft)", text: "var(--ip-copper-text)", icon: "tag" };
 default:
 return { label: "Item", bg: "var(--ip-surface-2)", text: "var(--ip-ink)", icon: "file" };
 }
 };

 return (
    <div
 role="dialog"
 aria-modal="true"
 aria-label="Global Search and InsightPilots Lead 360 Spotlight"
 onClick={onClose}
 style={{
 position: "fixed",
 inset: 0,
 backgroundColor: "rgba(15, 23, 42, 0.72)",
 backdropFilter: "blur(6px)",
 zIndex: 99999,
 display: "flex",
 alignItems: "flex-start",
 justifyContent: "center",
 paddingTop: "6vh",
 paddingLeft: 16,
 paddingRight: 16,
 paddingBottom: 24,
 }}
 >
      <div
 onClick={(e) => e.stopPropagation()}
 onKeyDown={handleKeyDown}
 style={{
 width: "100%",
 maxWidth: lead360 ? 1120 : 760,
 background: "var(--ip-surface)",
 borderRadius: 16,
 boxShadow: "0 25px 60px -12px rgba(0, 0, 0, 0.35), 0 0 0 1px rgba(0, 0, 0, 0.08)",
 overflow: "hidden",
 display: "flex",
 flexDirection: "column",
 maxHeight: "88vh",
 position: "relative",
 transition: "max-width 0.25s cubic-bezier(0.16, 1, 0.3, 1)",
 }}
 >
      <div className="palette-geometry" aria-hidden="true">
        <ExplorerGeometry />
      </div>
 {/* Top Tab Mode Switcher */}
        <div
 style={{
 display: "flex",
 alignItems: "center",
 justifyContent: "space-between",
 padding: "10px 18px",
 background: "var(--ip-paper)",
 borderBottom: "1px solid var(--ip-line)",
 }}
 >
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <button
 type="button"
 onClick={() => setActiveTab("search")}
 style={{
 padding: "6px 14px",
 borderRadius: 8,
 border: "none",
 fontSize: 13,
 fontWeight: 700,
 cursor: "pointer",
 background: activeTab === "search" ? "var(--ip-ink)" : "var(--ip-surface-2)",
 color: activeTab === "search" ? "var(--ip-on-ink)" : "var(--ip-muted)",
 transition: "all 0.15s ease",
 }}
 >
 Universal Search &amp; Lead 360
            </button>
            <button
 type="button"
 onClick={() => setActiveTab("ask")}
 style={{
 padding: "6px 14px",
 borderRadius: 8,
 border: "none",
 fontSize: 13,
 fontWeight: 700,
 cursor: "pointer",
 background: activeTab === "ask" ? "var(--ip-primary)" : "var(--ip-surface-2)",
 color: activeTab === "ask" ? "var(--ip-on-primary)" : "var(--ip-muted)",
 transition: "all 0.15s ease",
 }}
 >
 Ask InsightPilots AI Analyst
            </button>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
 {lead360 && (
              <span
 style={{
 fontSize: 11,
 fontWeight: 700,
 padding: "3px 8px",
 borderRadius: 6,
 background: lead360.lead.is_customer ? "#dcfce7" : "var(--ip-primary-soft)",
 color: lead360.lead.is_customer ? "#166534" : "var(--ip-primary)",
 border: lead360.lead.is_customer ? "1px solid #bbf7d0" : "1px solid var(--ip-line-strong)",
 }}
 >
 {lead360.lead.entity_type}
              </span>
 )}
            <span
 onClick={onClose}
 style={{
 padding: "3px 8px",
 background: "var(--ip-surface)",
 borderRadius: 6,
 fontSize: 11,
 fontWeight: 700,
 color: "var(--ip-muted)",
 border: "1px solid var(--ip-line-strong)",
 cursor: "pointer",
 }}
 >
 ESC
            </span>
          </div>
        </div>

 {/* Search / Prompt Input Bar */}
        <div
 style={{
 display: "flex",
 alignItems: "center",
 padding: "16px 20px",
 borderBottom: "1px solid var(--ip-line)",
 gap: 14,
 background: "var(--ip-surface)",
 }}
 >
          <div
 title="See further. Move smarter."
 style={{
 width: 36,
 height: 36,
 borderRadius: 10,
 background: "var(--ip-accent-soft)",
 color: "var(--ip-accent)",
 border: "1px solid color-mix(in srgb, var(--ip-accent) 30%, transparent)",
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 flexShrink: 0,
 }}
 >
            <UiIcon name="spark" size={17} />
          </div>
          <input
 ref={inputRef}
 type="text"
 value={query}
 onChange={(e) => setQuery(e.target.value)}
 placeholder={
 activeTab === "ask"
 ? "Ask anything: 'Why did win rate drop?', 'Draft QBR outline for customer Acme', 'Accounts inactive >14 days'..."
 : "Search any lead or stakeholder (e.g. tharunjs, VRL Logistics, Apex), deal, meeting, or invoice..."
 }
 style={{
 flex: 1,
 border: "none",
 outline: "none",
 fontSize: 16,
 fontWeight: 500,
 color: "var(--ip-ink)",
 background: "transparent",
 }}
          />
 {activeTab === "ask" ? (
            <button
 type="button"
 onClick={() => handleAskInsightPilots()}
 disabled={aiLoading || !query.trim()}
 style={{
 padding: "7px 16px",
 borderRadius: 8,
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 fontSize: 12.5,
 fontWeight: 700,
 cursor: aiLoading || !query.trim() ? "not-allowed" : "pointer",
 opacity: aiLoading || !query.trim() ? 0.6 : 1,
 }}
 >
 {aiLoading ? "Analyzing..." : "Ask AI ↵"}
            </button>
 ) : (
 isLoading && (
              <span
 style={{
 fontSize: 12,
 color: "var(--ip-primary)",
 fontWeight: 700,
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 }}
 >
 Searching InsightPilots...
              </span>
 )
 )}
        </div>

 {/* Quick Suggestion Chips */}
 {activeTab === "search" && !lead360 && (
          <div
 style={{
 display: "flex",
 alignItems: "center",
 gap: 8,
 padding: "8px 18px",
 background: "var(--ip-paper)",
 borderBottom: "1px solid var(--ip-line)",
 overflowX: "auto",
 }}
 >
            <span style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", whiteSpace: "nowrap" }}>
 Quick 360 Targets:
            </span>
 {QUICK_SUGGESTIONS.map((sug, idx) => (
              <button
 key={idx}
 type="button"
 onClick={() => {
 setQuery(sug.query);
 inputRef.current?.focus();
 }}
 style={{
 padding: "3px 10px",
 borderRadius: 999,
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line-strong)",
 fontSize: 12,
 fontWeight: 600,
 color: "var(--ip-ink)",
 cursor: "pointer",
 whiteSpace: "nowrap",
 transition: "all 0.1s ease",
 }}
 onMouseEnter={(e) => {
 e.currentTarget.style.borderColor = "var(--ip-primary)";
 e.currentTarget.style.color = "var(--ip-primary)";
 }}
 onMouseLeave={(e) => {
 e.currentTarget.style.borderColor = "var(--ip-line-strong)";
 e.currentTarget.style.color = "var(--ip-ink)";
 }}
 >
 {sug.label}
              </button>
 ))}
          </div>
 )}

 {/* =========================================================================
 MAIN CONTENT AREA
 ========================================================================= */}
 {activeTab === "ask" ? (
          <div style={{ overflowY: "auto", padding: 20, maxHeight: "65vh" }}>
 {!aiResult && !aiLoading && (
              <div>
                <p style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.05em", margin: "0 0 10px 0" }}>
 Suggested RevOps Queries
                </p>
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
 {[
                    "Why did our closed win rate drop in Enterprise deals this quarter?",
                    "Draft an Executive QBR outline for customer VRL Logistics Ltd",
                    "Show enterprise accounts in Supply Chain with >₹50Cr revenue inactive >14 days",
 ].map((preset, i) => (
                    <button
 key={i}
 type="button"
 onClick={() => {
 setQuery(preset);
 handleAskInsightPilots(preset);
 }}
 style={{
 textAlign: "left",
 padding: "10px 14px",
 borderRadius: 8,
 background: "var(--ip-paper)",
 border: "1px solid var(--ip-line)",
 fontSize: 13,
 color: "var(--ip-ink)",
 cursor: "pointer",
 }}
 >
 {preset}
                    </button>
 ))}
                </div>
              </div>
 )}

 {aiLoading && (
              <div style={{ padding: "40px 20px", textAlign: "center", color: "var(--ip-muted)" }}>
                <div style={{ fontSize: 32, marginBottom: 12 }}><UiIcon name="bolt" size={16} /></div>
                <div style={{ fontWeight: 700, color: "var(--ip-ink)", fontSize: 16 }}>
 Synthesizing InsightPilots Revenue Intelligence...
                </div>
                <p style={{ fontSize: 13, marginTop: 4, color: "var(--ip-muted)" }}>
 Auditing CRM stages, buyer telemetry, MEDDIC meeting transcripts, and verified citations.
                </p>
              </div>
 )}

 {aiResult && !aiLoading && (
              <div style={{ background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 20 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, marginBottom: 10 }}>
                  <h3 style={{ fontSize: 17, fontWeight: 700, color: "var(--ip-ink)", margin: 0 }}>
 {aiResult.title}
                  </h3>
                  <span style={{ fontSize: 11, fontWeight: 700, padding: "2px 8px", borderRadius: 999, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", textTransform: "uppercase" }}>
 {aiResult.query_type}
                  </span>
                </div>
                <p style={{ fontSize: 13.5, color: "var(--ip-ink)", lineHeight: 1.5, margin: "0 0 16px 0" }}>
 {aiResult.summary}
                </p>
 {aiResult.recommendations && aiResult.recommendations.length > 0 && (
                  <div style={{ marginBottom: 16 }}>
                    <span style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", display: "block", marginBottom: 6 }}>
 Autonomous Action Recommendations
                    </span>
                    <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: "var(--ip-ink)", lineHeight: 1.6 }}>
 {aiResult.recommendations.map((rec, idx) => (
                        <li key={idx}>{rec}</li>
 ))}
                    </ul>
                  </div>
 )}
 {aiResult.action_link && (
                  <div style={{ display: "flex", justifyContent: "flex-end", paddingTop: 10, borderTop: "1px solid var(--ip-line)" }}>
                    <button
 type="button"
 onClick={() => {
 onClose();
 router.push(aiResult.action_link!);
 }}
 style={{
 padding: "8px 16px",
 background: "var(--ip-ink)",
 color: "var(--ip-on-primary)",
 borderRadius: 6,
 border: "none",
 fontSize: 12.5,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 Take Action in Workspace →
                    </button>
                  </div>
 )}
              </div>
 )}
          </div>
 ) : lead360 ? (
          /* =========================================================================
 LEAD 360 FULL DOSSIER SPOTLIGHT VIEW
 ========================================================================= */
          <div style={{ display: "flex", flexDirection: "column", height: "70vh", overflow: "hidden" }}>
 {/* Lead 360 Hero Entity Card */}
            <div
 style={{
 padding: "16px 22px",
 background: "linear-gradient(135deg, var(--ip-ink) 0%, #1e1b4b 60%, var(--ip-ink) 100%)",
 color: "var(--ip-on-primary)",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 16,
 }}
 >
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 4 }}>
                  <span style={{ fontSize: 22 }}><UiIcon name="companies" size={16} /></span>
                  <h2 style={{ fontSize: 20, fontWeight: 800, color: "var(--ip-on-primary)", margin: 0, letterSpacing: "-0.02em" }}>
 {lead360.lead.company_name}
                  </h2>
                  <span
 style={{
 fontSize: 11,
 fontWeight: 700,
 padding: "2px 8px",
 borderRadius: 999,
 background: lead360.lead.is_customer ? "rgba(16, 185, 129, 0.2)" : "color-mix(in srgb, var(--ip-primary) 20%, transparent)",
 color: lead360.lead.is_customer ? "#34d399" : "#a5b4fc",
 border: lead360.lead.is_customer ? "1px solid rgba(16, 185, 129, 0.4)" : "1px solid color-mix(in srgb, var(--ip-primary) 40%, transparent)",
 textTransform: "uppercase",
 }}
 >
 {lead360.lead.entity_type}
                  </span>
                  <span style={{ fontSize: 11, fontWeight: 700, padding: "2px 8px", borderRadius: 999, background: "rgba(255, 255, 255, 0.1)", color: "var(--ip-paper)" }}>
 Score: {lead360.lead.score}
                  </span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 12, fontSize: 12.5, color: "var(--ip-line-strong)", flexWrap: "wrap" }}>
                  <span> {lead360.lead.location}</span>
                  <span>•</span>
                  <span> {lead360.lead.industry}</span>
 {lead360.commercials.cin && (
                    <>
                      <span>•</span>
                      <span> CIN: <strong style={{ color: "var(--ip-on-primary)" }}>{lead360.commercials.cin}</strong></span>
                    </>
 )}
 {lead360.commercials.gstin && (
                    <>
                      <span>•</span>
                      <span> GSTIN: <strong style={{ color: "var(--ip-on-primary)" }}>{lead360.commercials.gstin}</strong></span>
                    </>
 )}
 {lead360.commercials.fleet_size && (
                    <>
                      <span>•</span>
                      <span> Fleet: <strong style={{ color: "var(--ip-on-primary)" }}>{lead360.commercials.fleet_size.toLocaleString()}+ Trucks</strong></span>
                    </>
 )}
 {lead360.commercials.erp && (
                    <>
                      <span>•</span>
                      <span> ERP: <strong style={{ color: "var(--ip-on-primary)" }}>{lead360.commercials.erp}</strong></span>
                    </>
 )}
                </div>
              </div>

 {/* Stakeholders Quick Chips */}
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
 {lead360.contacts.map((c) => (
                  <div
 key={c.id}
 style={{
 background: "rgba(255, 255, 255, 0.08)",
 border: "1px solid rgba(255, 255, 255, 0.15)",
 borderRadius: 8,
 padding: "6px 10px",
 display: "flex",
 alignItems: "center",
 gap: 8,
 }}
 >
                    <div style={{ width: 26, height: 26, borderRadius: "50%", background: "var(--ip-primary)", color: "var(--ip-on-primary)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 11, fontWeight: 700 }}>
 {c.name.split(" ").map((n) => n[0]).join("")}
                    </div>
                    <div>
                      <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-on-primary)" }}>{c.name}</div>
                      <div style={{ fontSize: 10.5, color: "var(--ip-faint)" }}>{c.title}</div>
                    </div>
                  </div>
 ))}
              </div>
            </div>

 {/* Navigation Tabs Bar */}
            <div
 style={{
 display: "flex",
 alignItems: "center",
 justifyContent: "space-between",
 padding: "8px 20px",
 background: "var(--ip-paper)",
 borderBottom: "1px solid var(--ip-line)",
 }}
 >
              <div style={{ display: "flex", gap: 8 }}>
 {[
 { id: "journey", label: " Lifecycle & Journey", count: lead360.timeline.length },
 { id: "messages", label: " Omnichannel WhatsApp", count: lead360.messages.length },
 { id: "meetings", label: " Meetings & AI MEDDIC", count: lead360.meetings.length },
 { id: "followups", label: " Scheduled Follow-ups", count: lead360.followups.filter((f) => f.status === "pending" && !completedTaskIds.includes(f.id)).length },
 { id: "commercials", label: " Deal Room & CPQ", count: lead360.commercials.arr },
 ].map((t) => (
                  <button
 key={t.id}
 type="button"
 onClick={() => setLead360Tab(t.id as any)}
 style={{
 padding: "6px 12px",
 borderRadius: 6,
 border: "none",
 fontSize: 12.5,
 fontWeight: 700,
 cursor: "pointer",
 background: lead360Tab === t.id ? "var(--ip-ink)" : "transparent",
 color: lead360Tab === t.id ? "var(--ip-surface)" : "var(--ip-muted)",
 transition: "all 0.15s ease",
 }}
 >
 {t.label}{" "}
                    <span
 style={{
 fontSize: 10.5,
 opacity: 0.85,
 marginLeft: 4,
 background: lead360Tab === t.id ? "rgba(255, 255, 255, 0.2)" : "var(--ip-line)",
 padding: "1px 6px",
 borderRadius: 999,
 }}
 >
 {t.count}
                    </span>
                  </button>
 ))}
              </div>

              <button
 type="button"
 onClick={() => setLead360(null)}
 style={{
 background: "transparent",
 border: "none",
 color: "var(--ip-muted)",
 fontSize: 12,
 fontWeight: 600,
 cursor: "pointer",
 display: "flex",
 alignItems: "center",
 gap: 4,
 }}
 >
 ← Back to Search Hits
              </button>
            </div>

 {/* Sub-Tab Contents */}
            <div style={{ flex: 1, overflowY: "auto", padding: 22, background: "var(--ip-surface)" }}>
 {/* TAB 1: JOURNEY TIMELINE */}
 {lead360Tab === "journey" && (
                <div>
                  <h3 style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 14px 0" }}>
 End-to-End Customer Journey &amp; Milestones
                  </h3>
                  <div style={{ position: "relative", paddingLeft: 24, borderLeft: "2px solid var(--ip-line)", display: "flex", flexDirection: "column", gap: 18 }}>
 {lead360.timeline.map((event, idx) => (
                      <div key={event.id || idx} style={{ position: "relative" }}>
                        <div
 style={{
 position: "absolute",
 left: -31,
 top: 2,
 width: 14,
 height: 14,
 borderRadius: "50%",
 background: idx === 0 ? "#10b981" : "var(--ip-primary)",
 border: "3px solid var(--ip-surface)",
 boxShadow: "0 0 0 2px var(--ip-line-strong)",
 }}
                        />
                        <div style={{ background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 10, padding: 14 }}>
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
                            <strong style={{ fontSize: 14, color: "var(--ip-ink)", fontWeight: 700 }}>
 {event.subject}
                            </strong>
                            <span style={{ fontSize: 11.5, color: "var(--ip-muted)" }}>
 {event.occurred_at ? new Date(event.occurred_at).toLocaleString() : "Recent"}
                            </span>
                          </div>
                          <p style={{ fontSize: 13, color: "var(--ip-muted)", margin: 0, lineHeight: 1.5 }}>
 {event.body}
                          </p>
                        </div>
                      </div>
 ))}
                  </div>
                </div>
 )}

 {/* TAB 2: OMNICHANNEL MESSAGES */}
 {lead360Tab === "messages" && (
                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
                    <h3 style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", margin: 0 }}>
 WhatsApp Direct Thread • {lead360.contacts[0]?.name} ({lead360.contacts[0]?.phone || "+91 99801 77889"})
                    </h3>
                    <span style={{ fontSize: 11.5, fontWeight: 700, padding: "2px 8px", borderRadius: 4, background: "#dcfce7", color: "#166534" }}>
 WhatsApp Business Cloud API Live Link
                    </span>
                  </div>

                  <div style={{ background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 16, maxHeight: 300, overflowY: "auto", display: "flex", flexDirection: "column", gap: 10, marginBottom: 14 }}>
 {lead360.messages.map((m, i) => {
 const isInbound = m.direction === "inbound";
 return (
                        <div
 key={m.id || i}
 style={{
 alignSelf: isInbound ? "flex-start" : "flex-end",
 maxWidth: "80%",
 background: isInbound ? "var(--ip-surface)" : "var(--ip-primary)",
 color: isInbound ? "var(--ip-ink)" : "var(--ip-on-primary)",
 padding: "10px 14px",
 borderRadius: 10,
 boxShadow: "0 1px 3px rgba(0,0,0,0.06)",
 border: isInbound ? "1px solid var(--ip-line)" : "none",
 }}
 >
                          <div style={{ fontSize: 11, fontWeight: 700, opacity: 0.85, marginBottom: 4 }}>
 {isInbound ? ` ${lead360.contacts[0]?.name || "Lead Stakeholder"}` : " InsightPilots Autonomous Copilot"} • {m.sent_at ? new Date(m.sent_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}
                          </div>
                          <div style={{ fontSize: 13, lineHeight: 1.5 }}>{m.body}</div>
                        </div>
 );
 })}
                  </div>

 {/* Inline WhatsApp Composer */}
                  <div style={{ display: "flex", gap: 10 }}>
                    <input
 type="text"
 value={whatsappText}
 onChange={(e) => setWhatsappText(e.target.value)}
 onKeyDown={(e) => {
 if (e.key === "Enter") handleSendWhatsApp();
 }}
 placeholder="Type a verified WhatsApp template reply to Tharun J S..."
 style={{
 flex: 1,
 padding: "10px 14px",
 borderRadius: 8,
 border: "1px solid var(--ip-line-strong)",
 fontSize: 13.5,
 outline: "none",
 color: "var(--ip-ink)",
 }}
                    />
                    <button
 type="button"
 onClick={handleSendWhatsApp}
 style={{
 padding: "10px 20px",
 borderRadius: 8,
 background: "#059669",
 color: "var(--ip-on-primary)",
 border: "none",
 fontWeight: 700,
 fontSize: 13,
 cursor: "pointer",
 }}
 >
 {whatsappSent ? "✓ Sent to WhatsApp!" : "Send WhatsApp ↵"}
                    </button>
                  </div>
                </div>
 )}

 {/* TAB 3: MEETINGS & MEDDIC */}
 {lead360Tab === "meetings" && (
                <div>
                  <h3 style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 14px 0" }}>
 Executive Meetings &amp; AI MEDDIC Intelligence
                  </h3>
 {lead360.meetings.map((m) => (
                    <div key={m.id} style={{ background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: 18, marginBottom: 16 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 10, flexWrap: "wrap", gap: 10 }}>
                        <div>
                          <h4 style={{ fontSize: 15, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 4px 0" }}>
 {m.title}
                          </h4>
                          <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>
 {m.scheduled_start ? new Date(m.scheduled_start).toLocaleString() : "Completed"} • Status: <strong style={{ color: "#166534" }}>{m.status.toUpperCase()}</strong>
                          </span>
                        </div>
 {m.join_url && (
                          <a
 href={m.join_url}
 target="_blank"
 rel="noopener noreferrer"
 style={{
 padding: "6px 12px",
 borderRadius: 6,
 background: "var(--ip-primary-soft)",
 color: "var(--ip-primary)",
 fontSize: 12,
 fontWeight: 700,
 textDecoration: "none",
 }}
 >
 Google Meet Recording →
                          </a>
 )}
                      </div>

                      <p style={{ fontSize: 13, color: "var(--ip-ink)", margin: "0 0 14px 0", lineHeight: 1.5 }}>
 {m.summary || m.description}
                      </p>

 {/* MEDDIC Analysis Matrix */}
 {m.structured_analysis?.meddic && (
                        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 8, padding: 14 }}>
                          <span style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-primary)", textTransform: "uppercase", display: "block", marginBottom: 8 }}>
 Auto-Extracted MEDDIC Matrix (Zero Rep Entry)
                          </span>
                          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 10 }}>
 {Object.entries(m.structured_analysis.meddic).map(([k, v]) => (
                              <div key={k} style={{ fontSize: 12, color: "var(--ip-ink)", background: "var(--ip-paper)", padding: "8px 10px", borderRadius: 6 }}>
                                <strong style={{ color: "var(--ip-muted)", textTransform: "uppercase", fontSize: 10.5, display: "block" }}>
 {k.replace(/_/g, " ")}:
                                </strong>
                                <span style={{ fontWeight: 600 }}>{v}</span>
                              </div>
 ))}
                          </div>
                        </div>
 )}
                    </div>
 ))}
                </div>
 )}

 {/* TAB 4: SCHEDULED FOLLOW-UPS */}
 {lead360Tab === "followups" && (
                <div>
                  <h3 style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 14px 0" }}>
 Actionable Follow-up Cadence &amp; Next Actions
                  </h3>
                  <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
 {lead360.followups.map((task) => {
 const isDone = task.status === "completed" || completedTaskIds.includes(task.id);
 return (
                        <div
 key={task.id}
 style={{
 display: "flex",
 alignItems: "center",
 justifyContent: "space-between",
 padding: "12px 16px",
 borderRadius: 10,
 background: isDone ? "var(--ip-paper)" : "var(--ip-surface)",
 border: isDone ? "1px solid var(--ip-line)" : "1px solid var(--ip-line-strong)",
 boxShadow: "0 1px 3px rgba(0,0,0,0.03)",
 opacity: isDone ? 0.65 : 1,
 }}
 >
                          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                            <input
 type="checkbox"
 checked={isDone}
 onChange={() => handleToggleTask(task.id)}
 style={{ width: 18, height: 18, cursor: "pointer", accentColor: "#059669" }}
                            />
                            <div>
                              <div style={{ fontSize: 13.5, fontWeight: 700, color: isDone ? "var(--ip-muted)" : "var(--ip-ink)", textDecoration: isDone ? "line-through" : "none" }}>
 {task.title}
                              </div>
                              <div style={{ fontSize: 11.5, color: "var(--ip-muted)", marginTop: 2 }}>
 {task.contact_name ? ` Stakeholder: ${task.contact_name} • ` : ""}
 Due: {task.due_at ? new Date(task.due_at).toLocaleDateString() : "Today"} • Priority: <strong style={{ color: task.priority === "high" ? "#dc2626" : "#2563eb", textTransform: "uppercase" }}>{task.priority}</strong>
                              </div>
                            </div>
                          </div>

                          <div style={{ display: "flex", gap: 8 }}>
                            <button
 type="button"
 onClick={() => handleToggleTask(task.id)}
 style={{
 padding: "6px 12px",
 borderRadius: 6,
 background: isDone ? "var(--ip-surface-2)" : "var(--ip-primary-soft)",
 color: isDone ? "var(--ip-muted)" : "var(--ip-primary)",
 border: "1px solid var(--ip-line-strong)",
 fontSize: 12,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 {isDone ? "Completed" : "✓ Mark Done"}
                            </button>
                          </div>
                        </div>
 );
 })}
                  </div>
                </div>
 )}

 {/* TAB 5: COMMERCIALS & DEAL ROOM */}
 {lead360Tab === "commercials" && (
                <div>
                  <h3 style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 14px 0" }}>
 Commercial Pricing, Digital Sales Room &amp; Legal Signatures
                  </h3>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 14 }}>
                    <div style={{ background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 10, padding: 16 }}>
                      <span style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", display: "block", marginBottom: 4 }}>
 Annual Contract Value (ARR)
                      </span>
                      <div style={{ fontSize: 24, fontWeight: 800, color: "var(--ip-ink)" }}>
 {lead360.commercials.arr}
                      </div>
                      <p style={{ fontSize: 12, color: "var(--ip-muted)", margin: "4px 0 0 0" }}>
 Active 5,500 Pan-India fleet vehicle telematics subscription.
                      </p>
                    </div>

                    <div style={{ background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 10, padding: 16 }}>
                      <span style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", display: "block", marginBottom: 4 }}>
 Statutory IT Act Section 10A e-Sign
                      </span>
                      <div style={{ fontSize: 14, fontWeight: 700, color: "#166534", display: "flex", alignItems: "center", gap: 6, marginTop: 4 }}>
                        
                        <span>{lead360.commercials.aadhaar_esign_status}</span>
                      </div>
                      <p style={{ fontSize: 12, color: "var(--ip-muted)", margin: "6px 0 0 0" }}>
 Countersigned by Tharun J S and MD Anand Sankeshwar.
                      </p>
                    </div>
                  </div>

                  <div style={{ marginTop: 16, padding: 16, background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 10, display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
                    <div>
                      <strong style={{ fontSize: 14, color: "var(--ip-ink)", display: "block" }}>
 Interactive Digital Sales Room #Q-VRL-2026-01
                      </strong>
                      <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>
 Mutual Action Plan (MAP), buyer dwell telemetry &amp; live SAP connector status.
                      </span>
                    </div>
                    <button
 type="button"
 onClick={() => {
 onClose();
 router.push(lead360.commercials.deal_room_url || `/leads/${lead360.lead.id}`);
 }}
 style={{
 padding: "8px 16px",
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 borderRadius: 6,
 border: "none",
 fontSize: 12.5,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 Open Deal Room →
                    </button>
                  </div>
                </div>
 )}
            </div>

 {/* Sticky Bottom Action Bar */}
            <div
 style={{
 padding: "12px 22px",
 background: "var(--ip-paper)",
 borderTop: "1px solid var(--ip-line)",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 12,
 }}
 >
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <a
 href={`https://wa.me/919980177889?text=Hi%20Tharun,%20following%20up%20from%20InsightPilots.`}
 target="_blank"
 rel="noopener noreferrer"
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 padding: "7px 14px",
 borderRadius: 6,
 background: "#059669",
 color: "var(--ip-on-primary)",
 fontSize: 12.5,
 fontWeight: 700,
 textDecoration: "none",
 }}
 >
                  <span><UiIcon name="chat" size={16} /></span>
                  <span>WhatsApp Tharun (+91 99801 77889)</span>
                </a>
                <a
 href={`tel:+919980177889`}
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 padding: "7px 14px",
 borderRadius: 6,
 background: "var(--ip-surface)",
 color: "var(--ip-ink)",
 border: "1px solid var(--ip-line-strong)",
 fontSize: 12.5,
 fontWeight: 700,
 textDecoration: "none",
 }}
 >
                  <span><UiIcon name="phone" size={16} /></span>
                  <span>Call Tharun</span>
                </a>
                <a
 href={`mailto:tharun.js@vrllogistics.com`}
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 padding: "7px 14px",
 borderRadius: 6,
 background: "var(--ip-surface)",
 color: "var(--ip-ink)",
 border: "1px solid var(--ip-line-strong)",
 fontSize: 12.5,
 fontWeight: 700,
 textDecoration: "none",
 }}
 >
                  <span><UiIcon name="mail" size={16} /></span>
                  <span>Email</span>
                </a>
              </div>

              <button
 type="button"
 onClick={() => {
 onClose();
 router.push(`/leads/${lead360.lead.id}`);
 }}
 style={{
 padding: "8px 18px",
 background: "var(--ip-ink)",
 color: "var(--ip-on-primary)",
 borderRadius: 6,
 border: "none",
 fontSize: 12.5,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 Open Full Lead Dossier in CRM →
              </button>
            </div>
          </div>
 ) : (
          /* =========================================================================
 STANDARD SEARCH RESULTS / QUICK ACTIONS
 ========================================================================= */
          <>
 {/* AI Search Intelligence Card */}
 {query.trim().length >= 2 && aiSearch && (
              <div
 style={{
 margin: "12px 16px 8px 16px",
 padding: "12px 16px",
 background: "linear-gradient(135deg, var(--ip-paper) 0%, var(--ip-primary-soft) 100%)",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 10,
 boxShadow: "0 1px 3px color-mix(in srgb, var(--ip-primary) 8%, transparent)",
 }}
 >
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 6, flexWrap: "wrap", gap: 6 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <span style={{ fontSize: 13, fontWeight: 800, color: "var(--ip-primary)", display: "flex", alignItems: "center", gap: 5 }}>
 AI Search Intelligence
                    </span>
                    <span
 style={{
 fontSize: 10.5,
 fontWeight: 700,
 padding: "2px 7px",
 borderRadius: 999,
 background: "var(--ip-primary-soft)",
 color: "var(--ip-primary)",
 textTransform: "uppercase",
 }}
 >
 {Math.round((aiSearch.confidence || 0.85) * 100)}% match
                    </span>
                    <span
 style={{
 fontSize: 11,
 fontWeight: 600,
 color: "var(--ip-muted)",
 }}
 >
 Intent: <strong style={{ color: "var(--ip-ink)" }}>{aiSearch.intent.replace(/_/g, " ")}</strong>
                    </span>
                  </div>
                  <span style={{ fontSize: 11, color: "var(--ip-primary)", fontWeight: 700 }}>Lightweight Semantic Engine</span>
                </div>

                <p style={{ margin: "0 0 8px 0", fontSize: 12.5, color: "var(--ip-ink)", lineHeight: 1.45, fontWeight: 500 }}>
 {aiSearch.summary}
                </p>

 {/* Extracted Semantic Filters */}
                <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap", marginBottom: (aiSearch.suggested_actions && aiSearch.suggested_actions.length > 0) ? 8 : 0 }}>
 {aiSearch.extracted_filters.locations?.map((loc, i) => (
                    <span key={i} style={{ fontSize: 11, fontWeight: 700, background: "#dbeafe", color: "#1e40af", padding: "2px 8px", borderRadius: 6, border: "1px solid #bfdbfe" }}>
 {loc}
                    </span>
 ))}
 {aiSearch.extracted_filters.products?.map((prod, i) => (
                    <span key={i} style={{ fontSize: 11, fontWeight: 700, background: "#ede9fe", color: "#5b21b6", padding: "2px 8px", borderRadius: 6, border: "1px solid #ddd6fe" }}>
 {prod}
                    </span>
 ))}
 {aiSearch.extracted_filters.priorities?.map((prio, i) => (
                    <span key={i} style={{ fontSize: 11, fontWeight: 700, background: "#fee2e2", color: "#991b1b", padding: "2px 8px", borderRadius: 6, border: "1px solid #fecaca" }}>
 {prio.toUpperCase()} Priority
                    </span>
 ))}
 {aiSearch.extracted_filters.is_overdue && (
                    <span style={{ fontSize: 11, fontWeight: 700, background: "#fef3c7", color: "#92400e", padding: "2px 8px", borderRadius: 6, border: "1px solid #fde68a" }}>
 Overdue Intent
                    </span>
 )}
 {aiSearch.extracted_filters.is_customer && (
                    <span style={{ fontSize: 11, fontWeight: 700, background: "#dcfce7", color: "#166534", padding: "2px 8px", borderRadius: 6, border: "1px solid #bbf7d0" }}>
 Contracted Customers
                    </span>
 )}
 {aiSearch.extracted_filters.min_amount && (
                    <span style={{ fontSize: 11, fontWeight: 700, background: "var(--ip-surface-2)", color: "var(--ip-ink)", padding: "2px 8px", borderRadius: 6, border: "1px solid var(--ip-line-strong)" }}>
 ≥ ₹{aiSearch.extracted_filters.min_amount.toLocaleString()}
                    </span>
 )}
                </div>

 {/* 1-Click Quick Action Recommendation Pills */}
 {aiSearch.suggested_actions && aiSearch.suggested_actions.length > 0 && (
                  <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap", paddingTop: 6, borderTop: "1px dashed var(--ip-line-strong)" }}>
                    <span style={{ fontSize: 10.5, fontWeight: 700, color: "var(--ip-primary)", textTransform: "uppercase" }}>Recommended:</span>
 {aiSearch.suggested_actions.map((act, i) => (
                      <button
 key={i}
 type="button"
 onClick={(e) => {
 e.stopPropagation();
 onClose();
 router.push(act.url);
 }}
 style={{
 fontSize: 11.5,
 fontWeight: 700,
 padding: "3px 9px",
 borderRadius: 6,
 background: "var(--ip-surface)",
 border: "1px solid #a5b4fc",
 color: "var(--ip-primary)",
 cursor: "pointer",
 display: "inline-flex",
 alignItems: "center",
 gap: 5,
 boxShadow: "0 1px 2px rgba(0,0,0,0.04)",
 transition: "all 0.15s ease",
 }}
 onMouseEnter={(e) => {
 e.currentTarget.style.background = "var(--ip-primary)";
 e.currentTarget.style.color = "var(--ip-surface)";
 }}
 onMouseLeave={(e) => {
 e.currentTarget.style.background = "var(--ip-surface)";
 e.currentTarget.style.color = "var(--ip-primary)";
 }}
 >
                        <span>{act.icon}</span>
                        <span>{act.label}</span>
                        <span style={{ fontSize: 9.5, opacity: 0.75, background: "rgba(0,0,0,0.06)", padding: "1px 4px", borderRadius: 4 }}>
 {act.badge}
                        </span>
                      </button>
 ))}
                  </div>
 )}
              </div>
 )}

 {/* Facets Category Bar */}
 {query.trim().length >= 2 && results.length > 0 && (
              <div
 style={{
 display: "flex",
 alignItems: "center",
 gap: 6,
 padding: "6px 18px",
 background: "var(--ip-paper)",
 borderBottom: "1px solid var(--ip-line)",
 overflowX: "auto",
 }}
 >
                <span style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", whiteSpace: "nowrap", marginRight: 4 }}>
 Filter Dimension:
                </span>
 {[
 { id: "all", label: "All Dimensions", count: results.length, icon: "" },
 { id: "lead", label: "Leads", count: results.filter(r => r.type === "lead").length, icon: "" },
 { id: "ticket", label: "Tickets", count: results.filter(r => r.type === "ticket").length, icon: "" },
 { id: "deal", label: "Deals", count: results.filter(r => r.type === "deal").length, icon: "" },
 { id: "invoice", label: "Invoices", count: results.filter(r => r.type === "invoice").length, icon: "" },
 { id: "task", label: "Projects & Tasks", count: results.filter(r => r.type === "task" || r.type === "project").length, icon: "" },
 { id: "bot_flow", label: "PulseBots", count: results.filter(r => r.type === "bot_flow").length, icon: "" },
 { id: "ad_campaign", label: "Campaigns", count: results.filter(r => r.type === "ad_campaign").length, icon: "" },
 ]
 .filter((cat) => cat.id === "all" || cat.count > 0)
 .map((cat) => (
                    <button
 key={cat.id}
 type="button"
 onClick={() => {
 setSelectedCategory(cat.id);
 setSelectedIndex(0);
 }}
 style={{
 padding: "3px 10px",
 borderRadius: 999,
 background: selectedCategory === cat.id ? "var(--ip-ink)" : "var(--ip-surface)",
 border: selectedCategory === cat.id ? "1px solid var(--ip-ink)" : "1px solid var(--ip-line-strong)",
 color: selectedCategory === cat.id ? "var(--ip-surface)" : "var(--ip-ink)",
 fontSize: 11.5,
 fontWeight: 700,
 cursor: "pointer",
 whiteSpace: "nowrap",
 display: "inline-flex",
 alignItems: "center",
 gap: 4,
 transition: "all 0.1s ease",
 }}
 >
                      <span>{cat.icon}</span>
                      <span>{cat.label}</span>
                      <span
 style={{
 fontSize: 10,
 padding: "1px 5px",
 borderRadius: 999,
 background: selectedCategory === cat.id ? "rgba(255,255,255,0.25)" : "var(--ip-surface-2)",
 color: selectedCategory === cat.id ? "var(--ip-surface)" : "var(--ip-muted)",
 }}
 >
 {cat.count}
                      </span>
                    </button>
 ))}
              </div>
 )}

            <div
 style={{
 padding: "8px 18px",
 background: "var(--ip-paper)",
 borderBottom: "1px solid var(--ip-surface-2)",
 fontSize: 11,
 fontWeight: 700,
 textTransform: "uppercase",
 letterSpacing: "0.05em",
 color: "var(--ip-muted)",
 display: "flex",
 justifyContent: "space-between",
 }}
 >
              <span>{query.trim().length >= 2 ? `Search Results (${items.length})` : "Quick Navigation & Modules"}</span>
              <span>Navigate with ↑ ↓ • Press Enter ↵</span>
            </div>

            <div
 role="listbox"
 style={{
 overflowY: "auto",
 padding: 8,
 display: "flex",
 flexDirection: "column",
 gap: 2,
 maxHeight: "55vh",
 }}
 >
 {items.length === 0 && !isLoading && (
                <div
 style={{
 padding: "36px 16px",
 textAlign: "center",
 color: "var(--ip-muted)",
 }}
 >
                  <ExplorerGeometry className="palette-empty-geo" />
                  <div style={{ fontWeight: 700, color: "var(--ip-ink)", fontSize: 14, marginTop: 10 }}>
 Nothing on the horizon for &ldquo;{query}&rdquo;
                  </div>
                  <p style={{ fontSize: 13, marginTop: 4, color: "var(--ip-muted)" }}>
 Try a company, contact, deal — or a module like &ldquo;inbox&rdquo;, &ldquo;billing&rdquo; or &ldquo;signals&rdquo;.
                  </p>
                </div>
 )}

 {items.map((item, idx) => {
 const isSelected = idx === selectedIndex;
 const badgeMeta =
 item.type === "quick_action"
 ? { label: item.badge, bg: "var(--ip-surface-2)", text: "var(--ip-ink)", icon: item.icon }
 : getTypeBadge(item.type);

 return (
                  <div
 key={`${item.type}-${item.id}`}
 role="option"
 aria-selected={isSelected}
 onMouseEnter={() => setSelectedIndex(idx)}
 onClick={() => handleSelect(item)}
 style={{
 display: "flex",
 alignItems: "center",
 justifyContent: "space-between",
 padding: "10px 14px",
 borderRadius: 8,
 cursor: "pointer",
 background: isSelected ? "color-mix(in srgb, var(--ip-primary) 8%, transparent)" : "transparent",
 border: isSelected ? "1px solid color-mix(in srgb, var(--ip-primary) 25%, transparent)" : "1px solid transparent",
 boxShadow: isSelected ? "inset 3px 0 0 var(--ip-accent)" : "none",
 transition: "background 0.12s ease, box-shadow 0.12s ease",
 }}
 >
                    <div style={{ display: "flex", alignItems: "center", gap: 12, minWidth: 0 }}>
                      <div
 style={{
 width: 32,
 height: 32,
 borderRadius: 8,
 background: badgeMeta.bg,
 color: badgeMeta.text,
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 flexShrink: 0,
 }}
 >
 <UiIcon name={badgeMeta.icon} size={16} />
                      </div>
                      <div style={{ minWidth: 0 }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                          <span
 style={{
 fontWeight: 700,
 fontSize: 14,
 color: isSelected ? "var(--ip-primary)" : "var(--ip-ink)",
 overflow: "hidden",
 textOverflow: "ellipsis",
 whiteSpace: "nowrap",
 }}
 >
 {item.title}
                          </span>
                          <span
 style={{
 fontSize: 10,
 fontWeight: 700,
 padding: "1px 6px",
 borderRadius: 4,
 background: badgeMeta.bg,
 color: badgeMeta.text,
 textTransform: "uppercase",
 }}
 >
 {badgeMeta.label}
                          </span>
                        </div>
                        <div
 style={{
 fontSize: 12,
 color: "var(--ip-muted)",
 overflow: "hidden",
 textOverflow: "ellipsis",
 whiteSpace: "nowrap",
 marginTop: 2,
 }}
 >
 {item.subtitle}
                        </div>
                      </div>
                    </div>

                    <div
 style={{
 display: "flex",
 alignItems: "center",
 gap: 6,
 fontSize: 12,
 color: isSelected ? "var(--ip-primary)" : "var(--ip-faint)",
 flexShrink: 0,
 fontWeight: 600,
 }}
 >
 {isSelected && <span>Open 360 ↵</span>}
                    </div>
                  </div>
 );
 })}
            </div>
          </>
 )}

 {/* Footer */}
        <div
 style={{
 padding: "9px 18px",
 background: "var(--ip-paper)",
 borderTop: "1px solid var(--ip-line)",
 display: "flex",
 alignItems: "center",
 justifyContent: "space-between",
 fontSize: 12,
 color: "var(--ip-muted)",
 }}
 >
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <span>
              <kbd style={{ background: "var(--ip-surface)", padding: "1px 5px", borderRadius: 4, border: "1px solid var(--ip-line-strong)", color: "var(--ip-ink)", fontWeight: 700 }}>
 Ctrl
              </kbd>{" "}
 +{" "}
              <kbd style={{ background: "var(--ip-surface)", padding: "1px 5px", borderRadius: 4, border: "1px solid var(--ip-line-strong)", color: "var(--ip-ink)", fontWeight: 700 }}>
 K
              </kbd>{" "}
 to open anywhere
            </span>
          </div>
          <span style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-accent)", fontStyle: "italic", fontFamily: "var(--ip-editorial)" }}>
 InsightPilots · See further. Move smarter.
          </span>
        </div>
      </div>
    </div>
 );
}
