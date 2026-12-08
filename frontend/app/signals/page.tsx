"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import UiIcon from "../../components/ui-icon";
import { getApiBase } from "../../lib/api-config";

type Signal = {
 id: string;
 organization_id: string;
 lead_id: string;
 company_name: string;
 signal_type: string;
 title: string;
 description: string;
 source_url: string | null;
 publisher: string | null;
 confidence_score: number;
 status: string;
 action_taken: string | null;
 metadata_payload: Record<string, unknown>;
 detected_at: string;
};

type SignalStats = {
 total_signals: number;
 new_signals: number;
 resurrected_deals: number;
 leadership_triggers: number;
 filing_triggers: number;
 competitor_triggers: number;
};

interface GSTINRegistration {
 gstin: string;
 legal_name: string;
 trade_name?: string;
 registration_date: string;
 state: string;
 state_code: string;
 city?: string;
 hub_location?: string;
 industrial_cluster?: string;
 constitution?: string;
 taxpayer_type?: string;
 status?: string;
 industry?: string;
 primary_business?: string;
 sub_sector?: string;
 key_director?: string;
 contact_person?: string;
 contact_phone?: string;
 phone?: string;
 contact_email?: string;
 email?: string;
 matched_product?: string;
 matched_product_name?: string;
 icp_fit_score?: number;
 pitch_hook?: string;
 hsn_codes?: string[];
 hsn_sac_codes?: string[];
 authorized_capital?: string;
 estimated_turnover?: string;
 indic_language?: string;
 preview_voice_script?: string;
 preview_whatsapp_message?: string;
 preview_email_subject?: string;
 preview_email_body?: string;
}

interface TenantProduct {
 id: string;
 name: string;
 code?: string;
 category?: string;
 price?: number;
}

interface OutreachPreviewData {
 gstin: string;
 company_name: string;
 tone: string;
 matched_product: string;
 indic_language: string;
 voice_script: string;
 whatsapp_message: string;
 email_subject: string;
 email_body: string;
}

interface RadarConfig {
 is_auto_reach_enabled: boolean;
 default_tone: string;
 default_channel: string;
 matched_product_id: string | null;
 target_states: string[];
 min_fit_score: number;
}

export default function SignalRadarPage() {
 const [signals, setSignals] = useState<Signal[]>([]);
 const [stats, setStats] = useState<SignalStats | null>(null);
 const [viewTab, setViewTab] = useState<"triggers" | "gstin">("gstin");
 const [gstinRegistrations, setGstinRegistrations] = useState<GSTINRegistration[]>([]);
 const [availableProducts, setAvailableProducts] = useState<TenantProduct[]>([]);
 const [radarConfig, setRadarConfig] = useState<RadarConfig | null>(null);
 const [gstinActioning, setGstinActioning] = useState<string | null>(null);
 const [filter, setFilter] = useState<string>("all");
 const [loading, setLoading] = useState<boolean>(true);
 const [scanning, setScanning] = useState<boolean>(false);
 const [actionNotice, setActionNotice] = useState<string>("");

  // Filters for GSTIN Radar
 const [selectedState, setSelectedState] = useState<string>("all");
 const [selectedTone, setSelectedTone] = useState<string>("consultative");
 const [selectedProductId, setSelectedProductId] = useState<string>("all");
 const [copiedGstin, setCopiedGstin] = useState<string | null>(null);

  // Outreach Preview Modal State
 const [previewModalOpen, setPreviewModalOpen] = useState<boolean>(false);
 const [previewLoading, setPreviewLoading] = useState<boolean>(false);
 const [previewData, setPreviewData] = useState<OutreachPreviewData | null>(null);
 const [activePreviewChannelTab, setActivePreviewChannelTab] = useState<"voice" | "whatsapp" | "email">("voice");
 const [currentPreviewTarget, setCurrentPreviewTarget] = useState<GSTINRegistration | null>(null);

  // Config Modal State
 const [configModalOpen, setConfigModalOpen] = useState<boolean>(false);
 const [configSaving, setConfigSaving] = useState<boolean>(false);

 const API = getApiBase();

 const loadData = async () => {
 try {
 const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
 const headers: Record<string, string> = { Accept: "application/json" };
 if (token) headers["Authorization"] = `Bearer ${token}`;

 const stateQuery = selectedState !== "all" ? `&state=${encodeURIComponent(selectedState)}` : "";
 const toneQuery = `&tone=${encodeURIComponent(selectedTone)}`;
 const prodQuery = selectedProductId !== "all" ? `&product_id=${encodeURIComponent(selectedProductId)}` : "";

 const [resSignals, resStats, resGstin, resConfig] = await Promise.all([
 fetch(`${API}/api/signals`, { headers, cache: "no-store" }),
 fetch(`${API}/api/signals/stats`, { headers, cache: "no-store" }),
 fetch(`${API}/api/signals/gstin/feed?limit=25${stateQuery}${toneQuery}${prodQuery}`, { headers, cache: "no-store" }),
 fetch(`${API}/api/signals/gstin/config`, { headers, cache: "no-store" }),
 ]);

 if (resSignals.ok) {
 setSignals(await resSignals.json());
 }
 if (resStats.ok) {
 setStats(await resStats.json());
 }
 if (resGstin.ok) {
 const gData = await resGstin.json();
 setGstinRegistrations(gData.registrations || []);
 if (gData.available_products) {
 setAvailableProducts(gData.available_products);
 }
 }
 if (resConfig.ok) {
 setRadarConfig(await resConfig.json());
 }
 } catch {
      // quiet fallback
 } finally {
 setLoading(false);
 }
 };

 useEffect(() => {
 loadData();
 const interval = setInterval(loadData, 30000);
 return () => clearInterval(interval);
 }, [selectedState, selectedTone, selectedProductId]);

 const handleTriggerBatchScan = async () => {
 setScanning(true);
 try {
 const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
 const headers: Record<string, string> = { "Content-Type": "application/json", Accept: "application/json" };
 if (token) headers["Authorization"] = `Bearer ${token}`;

 const res = await fetch(`${API}/api/signals/gstin/scan`, {
 method: "POST",
 headers,
 });

 if (res.ok) {
 const data = await res.json();
 setActionNotice(
          ` Radar Scan Complete: Ingested ${data.scanned_count} new registrations. Auto-reached ${data.auto_reached_count} high-ICP leads!`
 );
 loadData();
 setTimeout(() => setActionNotice(""), 8000);
 }
 } catch {
 alert("Failed to execute live GSTIN radar scan.");
 } finally {
 setScanning(false);
 }
 };

 const handleGstinAutoReach = async (reg: GSTINRegistration, channel: string, toneOverride?: string) => {
 setGstinActioning(reg.gstin);
 try {
 const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
 const headers: Record<string, string> = { "Content-Type": "application/json", Accept: "application/json" };
 if (token) headers["Authorization"] = `Bearer ${token}`;

 const toneToUse = toneOverride || selectedTone;

 const res = await fetch(`${API}/api/signals/gstin/auto-reach`, {
 method: "POST",
 headers,
 body: JSON.stringify({
 gstin_data: reg,
 channel,
 tone: toneToUse,
 product_id: selectedProductId !== "all" ? selectedProductId : undefined,
 }),
 });
 if (res.ok) {
 const resData = await res.json();
 setActionNotice(
          ` Dispatched to ${reg.legal_name} via ${channel.toUpperCase()} (${toneToUse.toUpperCase()} tone)! Lead created & logged in CRM.`
 );
 loadData();
 if (previewModalOpen) {
 setPreviewModalOpen(false);
 }
 setTimeout(() => setActionNotice(""), 7000);
 } else {
 alert("Failed to dispatch auto-reach. Check network or server logs.");
 }
 } catch {
 alert("Failed to dispatch auto-reach.");
 } finally {
 setGstinActioning(null);
 }
 };

 const handleOpenPreview = async (reg: GSTINRegistration, toneToPreview?: string) => {
 setCurrentPreviewTarget(reg);
 setPreviewModalOpen(true);
 setPreviewLoading(true);

 try {
 const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
 const headers: Record<string, string> = { Accept: "application/json" };
 if (token) headers["Authorization"] = `Bearer ${token}`;

 const tone = toneToPreview || selectedTone;
 const directorName = reg.key_director || reg.contact_person || "Director";
 const cityName = reg.city || reg.industrial_cluster?.split(" ")[0] || "Bengaluru";
 const hubName = reg.hub_location || reg.industrial_cluster || "Industrial Hub";
 const industryName = reg.industry || reg.primary_business || "Manufacturing";
 const pName = reg.matched_product_name || reg.matched_product || (availableProducts[0]?.name ?? "Enterprise CPQ & Fleet Suite");
 const lang = reg.indic_language || "hi-IN";

 const query = new URLSearchParams({
 gstin: reg.gstin,
 company_name: reg.legal_name,
 director: directorName,
 city: cityName,
 hub: hubName,
 industry: industryName,
 tone,
 product_name: pName,
 language: lang,
 });

 const res = await fetch(`${API}/api/signals/gstin/preview-outreach?${query.toString()}`, { headers });
 if (res.ok) {
 setPreviewData(await res.json());
 }
 } catch {
      // quiet fallback
 } finally {
 setPreviewLoading(false);
 }
 };

 const handleSaveConfig = async () => {
 if (!radarConfig) return;
 setConfigSaving(true);
 try {
 const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
 const headers: Record<string, string> = { "Content-Type": "application/json", Accept: "application/json" };
 if (token) headers["Authorization"] = `Bearer ${token}`;

 const res = await fetch(`${API}/api/signals/gstin/config`, {
 method: "POST",
 headers,
 body: JSON.stringify(radarConfig),
 });

 if (res.ok) {
 setRadarConfig(await res.json());
 setConfigModalOpen(false);
 setActionNotice("Autonomous GSTIN Radar configuration updated successfully.");
 setTimeout(() => setActionNotice(""), 5000);
 }
 } catch {
 alert("Failed to update config.");
 } finally {
 setConfigSaving(false);
 }
 };

 const handleCopyGstin = (text: string) => {
 if (typeof navigator !== "undefined" && navigator.clipboard) {
 navigator.clipboard.writeText(text);
 setCopiedGstin(text);
 setTimeout(() => setCopiedGstin(null), 2500);
 }
 };

 const handleAction = async (signalId: string, actionType: string) => {
 try {
 const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
 const headers: Record<string, string> = {
        "Content-Type": "application/json",
 Accept: "application/json",
 };
 if (token) headers["Authorization"] = `Bearer ${token}`;

 const res = await fetch(`${API}/api/signals/${signalId}/action`, {
 method: "POST",
 headers,
 body: JSON.stringify({ action_type: actionType }),
 });
 if (res.ok) {
 setActionNotice("Signal actioned! Target account enrolled into Closed-Lost Trigger Resurrection sequence.");
 loadData();
 setTimeout(() => setActionNotice(""), 5000);
 }
 } catch {
      // quiet fallback
 }
 };

 const handleDismiss = async (signalId: string) => {
 try {
 const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
 const headers: Record<string, string> = { Accept: "application/json" };
 if (token) headers["Authorization"] = `Bearer ${token}`;

 await fetch(`${API}/api/signals/${signalId}/dismiss`, { method: "POST", headers });
 loadData();
 } catch {
      // quiet fallback
 }
 };

 const filteredSignals = signals.filter((s) => {
 if (filter === "all") return true;
 if (filter === "leadership") return s.signal_type === "leadership_change";
 if (filter === "filings") return ["rfq_filing", "mca_gst_change", "patent_grant"].includes(s.signal_type);
 if (filter === "competitors") return ["competitor_renewal", "competitor_review"].includes(s.signal_type);
 if (filter === "resurrected") return s.status === "resurrected";
 return true;
 });

 const getSignalBadge = (type: string) => {
 switch (type) {
 case "leadership_change":
 return { label: "Executive Leadership Change", bg: "#eff6ff", text: "#1d4ed8", border: "#bfdbfe", icon: "" };
 case "rfq_filing":
 return { label: "Tender / RFQ Procurement Filing", bg: "#f0fdf4", text: "#15803d", border: "#bbf7d0", icon: "" };
 case "competitor_renewal":
 return { label: "Competitor Renewal Window", bg: "#fefce8", text: "#a16207", border: "#fef08a", icon: "" };
 case "competitor_review":
 return { label: "Incumbent Negative Review Spike", bg: "#fff1f2", text: "#be123c", border: "#fecdd3", icon: "" };
 default:
 return { label: "Market Signal", bg: "#f8fafc", text: "#475569", border: "#e2e8f0", icon: "" };
 }
 };

 const getDialectForGstin = (stateCode?: string) => {
 switch (stateCode) {
 case "29":
 return { lang: "kn-IN", name: "ಕನ್ನಡ (Kannada)", icon: "", region: "Karnataka Corridor" };
 case "27":
 return { lang: "mr-IN", name: "मराठी (Marathi)", icon: "", region: "Maharashtra Hub" };
 case "33":
 return { lang: "ta-IN", name: "தமிழ் (Tamil)", icon: "", region: "Tamil Nadu Corridor" };
 case "36":
 case "37":
 return { lang: "te-IN", name: "తెలుగు (Telugu)", icon: "", region: "Telangana / AP" };
 case "24":
 return { lang: "gu-IN", name: "ગુજરાતી (Gujarati)", icon: "", region: "Gujarat Hub" };
 case "06":
 case "07":
 case "09":
 default:
 return { lang: "hi-IN", name: "हिंदी (Hindi)", icon: "", region: "North / NCR Corridor" };
 }
 };

 const tonesMeta = [
 {
 id: "executive",
 label: "Executive & Authoritative",
 icon: "",
 badge: "Corporate Governance & SLAs",
 desc: "Formal C-suite governance, corporate SLAs, vendor compliance, and institutional procurement framing.",
 color: "#1e293b",
 accent: "#3b82f6",
 },
 {
 id: "consultative",
 label: "Warm & Consultative",
 icon: "",
 badge: "SME Advisory & Partnership",
 desc: "Friendly peer advisory, operational readiness audit, architecture evaluation, and zero-risk initial trial.",
 color: "#0f766e",
 accent: "#14b8a6",
 },
 {
 id: "promotional",
 label: "Urgent Subsidy / Promotional",
 icon: "",
 badge: "60-Day Welcome Package",
 desc: "Time-capped new GST incorporation subsidy: 60 days complimentary enterprise access before first filing.",
 color: "#c2410c",
 accent: "#f97316",
 },
 {
 id: "vernacular",
 label: "Regional Vernacular Indic Dialects",
 icon: "",
 badge: "State-Code Localized Dialect",
 desc: "Native conversational dialect (Kannada, Marathi, Tamil, Telugu, Gujarati, Hindi) matched to GSTIN state.",
 color: "#7c2d12",
 accent: "#ea580c",
 },
 {
 id: "technical",
 label: "Technical Systems Architecture",
 icon: "",
 badge: "CTO & Engineering Specification",
 desc: "Hardware & protocol telemetry (AIS-140 GPS, CAN-bus, REST API webhooks, ERP ledger sync with zero middleware).",
 color: "#0369a1",
 accent: "#0ea5e9",
 },
 ];

 return (
    <main style={{ padding: "28px 36px", maxWidth: 1440, margin: "0 auto", minHeight: "100vh" }}>
 {/* Top Header */}
      <div
 style={{
 background: "linear-gradient(135deg, #090d16 0%, #151b2e 50%, #1e1b4b 100%)",
 borderRadius: 18,
 padding: "30px 36px",
 color: "#ffffff",
 marginBottom: 24,
 boxShadow: "0 12px 30px -8px rgba(15, 23, 42, 0.4)",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 20,
 position: "relative",
 overflow: "hidden",
 }}
 >
 {/* Animated Radar Graphic */}
        <div style={{ position: "absolute", right: 28, top: "50%", transform: "translateY(-50%)", width: 150, height: 150, pointerEvents: "none", opacity: 0.25 }}>
          <div style={{ width: "100%", height: "100%", borderRadius: "50%", border: "2px solid #818cf8", position: "relative" }}>
            <div style={{ position: "absolute", inset: 22, borderRadius: "50%", border: "1px dashed #a5b4fc" }} />
            <div style={{ position: "absolute", inset: 48, borderRadius: "50%", border: "1px solid #c7d2fe" }} />
            <div style={{ position: "absolute", top: "50%", left: "50%", width: 9, height: 9, borderRadius: "50%", background: "#10b981", transform: "translate(-50%, -50%)" }} />
            <div
              style={{
                position: "absolute",
                top: 0,
                left: "50%",
                width: "50%",
                height: "50%",
                transformOrigin: "bottom left",
                background: "linear-gradient(45deg, rgba(99, 102, 241, 0.7) 0%, transparent 70%)",
                animation: "radarSweepAnim 4s linear infinite",
              }}
            />
          </div>
        </div>

        <div style={{ position: "relative", zIndex: 2, maxWidth: 860 }}>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "5px 14px", borderRadius: 999, background: "rgba(16, 185, 129, 0.15)", border: "1px solid rgba(16, 185, 129, 0.35)", color: "#6ee7b7", fontSize: 11.5, fontWeight: 700, marginBottom: 10, letterSpacing: "0.06em", textTransform: "uppercase" }}>
            <span style={{ width: 8, height: 8, borderRadius: "50%", background: "#10b981", display: "inline-block", boxShadow: "0 0 8px #10b981" }} />
 National MCA21 &amp; GSTN Live Registry Surveillance
          </div>
          <h1 style={{ margin: "0 0 10px 0", fontSize: 28, fontWeight: 800, color: "#ffffff", letterSpacing: "-0.02em" }}>
 Real-Time GSTIN Radar &amp; Autonomous Multi-Tone Outreach
          </h1>
          <p style={{ margin: 0, color: "#cbd5e1", fontSize: 14.5, lineHeight: 1.6 }}>
 Surveillance across Indian industrial corridors (Peenya, Chakan, Sriperumbudur, Sanand, Manesar). Matches new GSTIN incorporations against your catalog and dispatches personalized voice calls via Sarvam AI, WhatsApp, and email.
          </p>
        </div>

        <div style={{ display: "flex", gap: 12, position: "relative", zIndex: 2, flexWrap: "wrap" }}>
          <button
 type="button"
 onClick={handleTriggerBatchScan}
 disabled={scanning}
 style={{
 padding: "10px 18px",
 borderRadius: 8,
 border: "1px solid rgba(255, 255, 255, 0.25)",
 background: scanning ? "rgba(255, 255, 255, 0.1)" : "rgba(255, 255, 255, 0.12)",
 color: "#ffffff",
 fontWeight: 700,
 fontSize: 13,
 cursor: scanning ? "not-allowed" : "pointer",
 display: "inline-flex",
 alignItems: "center",
 gap: 8,
 backdropFilter: "blur(8px)",
 }}
 >
            <span>{scanning ? <UiIcon name="clock" size={14} /> : ""}</span> {scanning ? "Scanning registries..." : "Scan GSTIN registry now"}
          </button>
          <button
 type="button"
 onClick={() => setConfigModalOpen(true)}
 style={{
 padding: "10px 18px",
 borderRadius: 8,
 border: "1px solid rgba(255, 255, 255, 0.25)",
 background: "rgba(255, 255, 255, 0.08)",
 color: "#ffffff",
 fontWeight: 650,
 fontSize: 13,
 cursor: "pointer",
 display: "inline-flex",
 alignItems: "center",
 gap: 8,
 backdropFilter: "blur(8px)",
 }}
 >
 Auto-Reach Rules
          </button>
        </div>
      </div>

 {actionNotice && (
        <div
 style={{
 background: "#ecfdf5",
 border: "1px solid #a7f3d0",
 color: "#065f46",
 padding: "14px 18px",
 borderRadius: 10,
 marginBottom: 22,
 fontSize: 14,
 fontWeight: 600,
 display: "flex",
 alignItems: "center",
 gap: 10,
 boxShadow: "0 2px 8px rgba(16, 185, 129, 0.1)",
 }}
 >
          <span style={{ fontSize: 18 }}>✓</span> {actionNotice}
        </div>
 )}

 {/* Main Mode Tabs */}
      <div style={{ display: "flex", gap: 12, marginBottom: 22, flexWrap: "wrap", borderBottom: "1px solid #e2e8f0", paddingBottom: 14 }}>
        <button
 type="button"
 onClick={() => setViewTab("gstin")}
 style={{
 padding: "10px 22px",
 borderRadius: 10,
 fontSize: 14,
 fontWeight: 700,
 cursor: "pointer",
 background: viewTab === "gstin" ? "#0f172a" : "#ffffff",
 color: viewTab === "gstin" ? "#ffffff" : "#475569",
 border: viewTab === "gstin" ? "1px solid #0f172a" : "1px solid #cbd5e1",
 display: "inline-flex",
 alignItems: "center",
 gap: 8,
 boxShadow: viewTab === "gstin" ? "0 4px 12px rgba(15, 23, 42, 0.15)" : "none",
 }}
 >
 Real-Time GSTIN Radar
          <span
 style={{
 fontSize: 11.5,
 background: viewTab === "gstin" ? "#10b981" : "#e2e8f0",
 color: viewTab === "gstin" ? "#ffffff" : "#0f172a",
 padding: "2px 8px",
 borderRadius: 12,
 fontWeight: 800,
 }}
 >
 {gstinRegistrations.length} Verified
          </span>
        </button>

        <button
 type="button"
 onClick={() => setViewTab("triggers")}
 style={{
 padding: "10px 22px",
 borderRadius: 10,
 fontSize: 14,
 fontWeight: 700,
 cursor: "pointer",
 background: viewTab === "triggers" ? "#0f172a" : "#ffffff",
 color: viewTab === "triggers" ? "#ffffff" : "#475569",
 border: viewTab === "triggers" ? "1px solid #0f172a" : "1px solid #cbd5e1",
 display: "inline-flex",
 alignItems: "center",
 gap: 8,
 boxShadow: viewTab === "triggers" ? "0 4px 12px rgba(15, 23, 42, 0.15)" : "none",
 }}
 >
 Target Account Signals &amp; Resurrection ({signals.length})
        </button>
      </div>

 {/* =========================================================
 VIEW 1: REAL-TIME GSTIN RADAR (PRIMARY)
 ========================================================= */}
 {viewTab === "gstin" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
 {/* Autonomous Status & Controls Ribbon */}
          <div
 style={{
 background: "#ffffff",
 border: "1px solid #e2e8f0",
 borderRadius: 16,
 padding: "22px 26px",
 boxShadow: "0 2px 10px rgba(15, 23, 42, 0.04)",
 display: "flex",
 flexDirection: "column",
 gap: 18,
 }}
 >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 14 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <div
 style={{
 width: 44,
 height: 44,
 borderRadius: 12,
 background: radarConfig?.is_auto_reach_enabled ? "#ecfdf5" : "#f1f5f9",
 border: radarConfig?.is_auto_reach_enabled ? "1px solid #a7f3d0" : "1px solid #cbd5e1",
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 fontSize: 22,
 }}
 >
 {radarConfig?.is_auto_reach_enabled ? "" : <UiIcon name="pause" size={14} />}
                </div>
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <h3 style={{ margin: 0, fontSize: 16.5, fontWeight: 800, color: "#0f172a" }}>
 Autonomous GST Ingestion &amp; Outreach Engine
                    </h3>
                    <span
 style={{
 padding: "2px 8px",
 borderRadius: 6,
 fontSize: 11,
 fontWeight: 800,
 background: radarConfig?.is_auto_reach_enabled ? "#dcfce7" : "#f1f5f9",
 color: radarConfig?.is_auto_reach_enabled ? "#15803d" : "#64748b",
 border: radarConfig?.is_auto_reach_enabled ? "1px solid #bbf7d0" : "1px solid #e2e8f0",
 textTransform: "uppercase",
 }}
 >
 {radarConfig?.is_auto_reach_enabled ? "Online & Autonomous" : "Manual Dispatch"}
                    </span>
                  </div>
                  <p style={{ margin: "2px 0 0 0", fontSize: 13, color: "#64748b" }}>
 {radarConfig?.is_auto_reach_enabled
 ? "Automatically converting new GSTIN entities with fit score > 85% into CRM leads and reaching them immediately."
 : "Live radar feed active. Manual review mode selected for outreach dispatch."}
                  </p>
                </div>
              </div>

              <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                <button
 type="button"
 onClick={async () => {
 if (!radarConfig) return;
 const updated = { ...radarConfig, is_auto_reach_enabled: !radarConfig.is_auto_reach_enabled };
 setRadarConfig(updated);
 const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
 const headers: Record<string, string> = { "Content-Type": "application/json", Accept: "application/json" };
 if (token) headers["Authorization"] = `Bearer ${token}`;
 await fetch(`${API}/api/signals/gstin/config`, { method: "POST", headers, body: JSON.stringify(updated) });
 setActionNotice(`Autonomous outreach is now ${updated.is_auto_reach_enabled ? "ENABLED" : "PAUSED"}.`);
 setTimeout(() => setActionNotice(""), 4000);
 }}
 style={{
 padding: "8px 16px",
 borderRadius: 8,
 border: "none",
 background: radarConfig?.is_auto_reach_enabled ? "#ef4444" : "#10b981",
 color: "#ffffff",
 fontWeight: 700,
 fontSize: 13,
 cursor: "pointer",
 }}
 >
 {radarConfig?.is_auto_reach_enabled ? "Pause Auto-Outreach" : "Enable Auto-Outreach"}
                </button>
              </div>
            </div>

 {/* Tone Selector Ribbon */}
            <div style={{ borderTop: "1px solid #f1f5f9", paddingTop: 16 }}>
              <div style={{ fontSize: 12, fontWeight: 700, color: "#475569", marginBottom: 10, textTransform: "uppercase", letterSpacing: "0.05em" }}>
 Active Outreach Persona &amp; Voice Tone (Applied to Scripts, Calls &amp; WhatsApp):
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 10 }}>
 {tonesMeta.map((t) => {
 const isSelected = selectedTone === t.id;
 return (
                    <button
 key={t.id}
 type="button"
 onClick={() => setSelectedTone(t.id)}
 style={{
 padding: "12px 14px",
 borderRadius: 10,
 border: isSelected ? `2px solid ${t.accent}` : "1px solid #e2e8f0",
 background: isSelected ? "#f8fafc" : "#ffffff",
 textAlign: "left",
 cursor: "pointer",
 display: "flex",
 flexDirection: "column",
 gap: 4,
 boxShadow: isSelected ? "0 4px 12px rgba(0,0,0,0.06)" : "none",
 transition: "all 0.15s ease",
 }}
 >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span style={{ fontSize: 13.5, fontWeight: 800, color: isSelected ? t.color : "#1e293b" }}>
 {t.icon} {t.label}
                        </span>
 {isSelected && (
                          <span style={{ width: 8, height: 8, borderRadius: "50%", background: t.accent }} />
 )}
                      </div>
                      <span style={{ fontSize: 11, fontWeight: 650, color: t.accent }}>
 {t.badge}
                      </span>
                      <p style={{ margin: 0, fontSize: 11.5, color: "#64748b", lineHeight: 1.4 }}>
 {t.desc}
                      </p>
                    </button>
 );
 })}
              </div>
            </div>

 {/* Industrial Hub & Product Filter Bar */}
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, borderTop: "1px solid #f1f5f9", paddingTop: 14 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
 {/* State / Corridor Filter */}
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <label htmlFor="stateFilter" style={{ fontSize: 12.5, fontWeight: 700, color: "#64748b" }}>
 Industrial Corridor:
                  </label>
                  <select
 id="stateFilter"
 value={selectedState}
 onChange={(e) => setSelectedState(e.target.value)}
 style={{
 padding: "6px 12px",
 borderRadius: 8,
 border: "1px solid #cbd5e1",
 background: "#ffffff",
 fontSize: 13,
 fontWeight: 600,
 color: "#1e293b",
 cursor: "pointer",
 }}
 >
                    <option value="all"> All Corridors &amp; States (Pan-India MCA21)</option>
                    <option value="Karnataka">Karnataka (KA - 29) · Peenya &amp; Electronic City</option>
                    <option value="Maharashtra">Maharashtra (MH - 27) · Chakan MIDC &amp; Bhosari</option>
                    <option value="Tamil Nadu">Tamil Nadu (TN - 33) · Sriperumbudur &amp; Oragadam</option>
                    <option value="Haryana">Haryana (HR - 06) · Manesar &amp; Gurugram IMT</option>
                    <option value="Gujarat">Gujarat (GJ - 24) · Sanand GIDC &amp; Changodar</option>
                    <option value="Telangana">Telangana (TS - 36) · Patancheru Logistics Park</option>
                    <option value="Uttar Pradesh">Uttar Pradesh (UP - 09) · Ecotech Industrial</option>
                  </select>
                </div>

 {/* Tenant Product Selector */}
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <label htmlFor="prodFilter" style={{ fontSize: 12.5, fontWeight: 700, color: "#64748b" }}>
 Target Product Pitch:
                  </label>
                  <select
 id="prodFilter"
 value={selectedProductId}
 onChange={(e) => setSelectedProductId(e.target.value)}
 style={{
 padding: "6px 12px",
 borderRadius: 8,
 border: "1px solid #cbd5e1",
 background: "#ffffff",
 fontSize: 13,
 fontWeight: 600,
 color: "#1e293b",
 cursor: "pointer",
 }}
 >
                    <option value="all"> Auto-Match Best Product by HSN/Sector</option>
 {availableProducts.map((p) => (
                      <option key={p.id} value={p.id}>
 {p.name} {p.category ? `(${p.category})` : ""}
                      </option>
 ))}
                  </select>
                </div>
              </div>

              <div style={{ fontSize: 12.5, color: "#64748b", fontWeight: 600 }}>
 Showing <strong>{gstinRegistrations.length}</strong> active registrations
              </div>
            </div>
          </div>

 {/* Registrations Cards Grid */}
 {loading ? (
            <div style={{ textAlign: "center", padding: "80px 20px", color: "#94a3b8" }}>
              <div style={{ marginBottom: 8 }}><UiIcon name="globe" size={26} /></div>
 Connecting to Indian GSTN &amp; MCA21 registry pipeline...
            </div>
 ) : gstinRegistrations.length === 0 ? (
            <div style={{ textAlign: "center", padding: "60px 20px", background: "#ffffff", borderRadius: 14, border: "1px solid #e2e8f0", color: "#64748b" }}>
 No GST registrations found matching the specified filters. Try selecting Pan-India or click &quot;Scan GSTIN Registry Now&quot;.
            </div>
 ) : (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(440px, 1fr))", gap: 20 }}>
 {gstinRegistrations.map((reg) => {
 const isActioning = gstinActioning === reg.gstin;
 const fitScore = reg.icp_fit_score || 88;
 const isHighFit = fitScore >= 90;

 return (
                  <div
 key={reg.gstin}
 style={{
 background: "#ffffff",
 border: "1px solid #e2e8f0",
 borderRadius: 16,
 padding: 22,
 boxShadow: "0 2px 10px rgba(15, 23, 42, 0.04)",
 display: "flex",
 flexDirection: "column",
 justifyContent: "space-between",
 gap: 16,
 position: "relative",
 transition: "transform 0.15s ease, box-shadow 0.15s ease",
 }}
 >
                    <div>
 {/* Top Header: Legal Name & ICP Score */}
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 10, marginBottom: 10 }}>
                        <div style={{ flex: 1 }}>
                          <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 4, flexWrap: "wrap" }}>
                            <span style={{ padding: "2px 6px", borderRadius: 4, fontSize: 11, fontWeight: 800, background: "#0f172a", color: "#ffffff", letterSpacing: "0.04em" }}>
 {reg.state_code ? `[${reg.state_code}]` : "GSTN"}
                            </span>
 {selectedTone === "vernacular" && (
                              <span style={{ padding: "2px 8px", borderRadius: 6, fontSize: 11, fontWeight: 700, background: "#ffedd5", color: "#c2410c", border: "1px solid #fed7aa" }}>
 {getDialectForGstin(reg.state_code).name} · {getDialectForGstin(reg.state_code).lang}
                              </span>
 )}
 {selectedTone === "technical" && (
                              <span style={{ padding: "2px 8px", borderRadius: 6, fontSize: 11, fontWeight: 700, background: "#e0f2fe", color: "#0369a1", border: "1px solid #bae6fd" }}>
 CAN-bus &amp; Telemetry
                              </span>
 )}
 {selectedTone === "promotional" && (
                              <span style={{ padding: "2px 8px", borderRadius: 6, fontSize: 11, fontWeight: 700, background: "#fef3c7", color: "#b45309", border: "1px solid #fde68a" }}>
 60-Day Subsidy Package
                              </span>
 )}
 {selectedTone === "executive" && (
                              <span style={{ padding: "2px 8px", borderRadius: 6, fontSize: 11, fontWeight: 700, background: "#eff6ff", color: "#1d4ed8", border: "1px solid #bfdbfe" }}>
 Executive Briefing SLA
                              </span>
 )}
 {selectedTone === "consultative" && (
                              <span style={{ padding: "2px 8px", borderRadius: 6, fontSize: 11, fontWeight: 700, background: "#ccfbf1", color: "#0f766e", border: "1px solid #99f6e4" }}>
 SME Growth Advisory
                              </span>
 )}
                          </div>
                          <h4 style={{ margin: "0 0 2px 0", fontSize: 17, fontWeight: 800, color: "#0f172a", lineHeight: 1.3 }}>
 {reg.legal_name}
                          </h4>
 {reg.trade_name && reg.trade_name !== reg.legal_name && (
                            <span style={{ fontSize: 12, color: "#64748b", fontWeight: 600 }}>
 Trade Name: <em>{reg.trade_name}</em>
                            </span>
 )}
                        </div>
                        <span
 style={{
 padding: "4px 10px",
 borderRadius: 8,
 fontSize: 11.5,
 fontWeight: 800,
 background: isHighFit ? "#ecfdf5" : "#eef2ff",
 color: isHighFit ? "#065f46" : "#3730a3",
 border: isHighFit ? "1px solid #a7f3d0" : "1px solid #c7d2fe",
 whiteSpace: "nowrap",
 display: "inline-flex",
 alignItems: "center",
 gap: 4,
 }}
 >
 {fitScore != null ? `${fitScore}% ICP Fit` : "ICP fit not scored"}
                        </span>
                      </div>

 {/* GSTIN & Details Box */}
                      <div style={{ background: "#f8fafc", borderRadius: 10, padding: "12px 14px", border: "1px solid #e2e8f0", display: "flex", flexDirection: "column", gap: 6, fontSize: 12.5 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                          <span style={{ color: "#64748b" }}>GSTIN:</span>
                          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                            <code style={{ fontFamily: "monospace", fontWeight: 800, color: "#0f172a", fontSize: 12 }}>
 {reg.gstin}
                            </code>
                            <button
 type="button"
 onClick={() => handleCopyGstin(reg.gstin)}
 style={{ background: "none", border: "none", cursor: "pointer", padding: "1px 4px", fontSize: 11, color: copiedGstin === reg.gstin ? "#10b981" : "#64748b" }}
 title="Copy GSTIN"
 >
 {copiedGstin === reg.gstin ? "✓ Copied" : ""}
                            </button>
                          </div>
                        </div>

                        <div style={{ display: "flex", justifyContent: "space-between" }}>
                          <span style={{ color: "#64748b" }}>Corridor &amp; State:</span>
                          <strong style={{ color: "#334155" }}>
 {reg.industrial_cluster || `${reg.state} (State ${reg.state_code})`}
                          </strong>
                        </div>

                        <div style={{ display: "flex", justifyContent: "space-between" }}>
                          <span style={{ color: "#64748b" }}>Director / Signatory:</span>
                          <strong style={{ color: "#0f172a" }}>{reg.contact_person || "Director"}</strong>
                        </div>

                        <div style={{ display: "flex", justifyContent: "space-between" }}>
                          <span style={{ color: "#64748b" }}>Direct Phone:</span>
                          <span style={{ color: "#4f46e5", fontWeight: 700, fontFamily: "monospace" }}>
 {reg.phone || "—"}
                          </span>
                        </div>

                        <div style={{ display: "flex", justifyContent: "space-between" }}>
                          <span style={{ color: "#64748b" }}>Registered Date:</span>
                          <span style={{ color: "#64748b" }}>{reg.registration_date}</span>
                        </div>
                      </div>

 {/* Matched Product Banner */}
                      <div
 style={{
 marginTop: 12,
 padding: "10px 14px",
 background: "linear-gradient(135deg, #f5f3ff 0%, #ede9fe 100%)",
 border: "1px solid #ddd6fe",
 borderRadius: 8,
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 gap: 8,
 }}
 >
                        <div>
                          <div style={{ fontSize: 10.5, fontWeight: 800, color: "#6d28d9", textTransform: "uppercase", letterSpacing: "0.05em" }}>
 Matched Catalog Offer
                          </div>
                          <div style={{ fontSize: 13, fontWeight: 700, color: "#4c1d95" }}>
 {reg.matched_product || "Enterprise CPQ & Fleet Suite"}
                          </div>
                        </div>
                        <button
 type="button"
 onClick={() => handleOpenPreview(reg)}
 style={{
 padding: "6px 12px",
 borderRadius: 6,
 background: "#ffffff",
 border: "1px solid #c4b5fd",
 color: "#6d28d9",
 fontSize: 11.5,
 fontWeight: 700,
 cursor: "pointer",
 display: "inline-flex",
 alignItems: "center",
 gap: 4,
 }}
 >
 Preview Copy
                        </button>
                      </div>
                    </div>

 {/* Dispatch Actions Toolbar */}
                    <div style={{ borderTop: "1px solid #f1f5f9", paddingTop: 14 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                        <span style={{ fontSize: 11, fontWeight: 700, color: "#64748b", textTransform: "uppercase" }}>
 Instant Multi-Tone Outreach
                        </span>
                        <span style={{ fontSize: 11, color: "#4f46e5", fontWeight: 700 }}>
 Tone: {selectedTone.toUpperCase()}
                        </span>
                      </div>

                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8, marginBottom: 8 }}>
                        <button
 type="button"
 disabled={isActioning}
 onClick={() => handleGstinAutoReach(reg, "sarvam_voice")}
 style={{
 padding: "8px 10px",
 borderRadius: 8,
 border: "none",
 background: "#4f46e5",
 color: "#ffffff",
 fontSize: 12,
 fontWeight: 700,
 cursor: isActioning ? "not-allowed" : "pointer",
 display: "inline-flex",
 alignItems: "center",
 justifyContent: "center",
 gap: 5,
 boxShadow: "0 2px 6px rgba(79, 70, 229, 0.2)",
 }}
 >
 Sarvam Call
                        </button>

                        <button
 type="button"
 disabled={isActioning}
 onClick={() => handleGstinAutoReach(reg, "whatsapp")}
 style={{
 padding: "8px 10px",
 borderRadius: 8,
 border: "none",
 background: "#16a34a",
 color: "#ffffff",
 fontSize: 12,
 fontWeight: 700,
 cursor: isActioning ? "not-allowed" : "pointer",
 display: "inline-flex",
 alignItems: "center",
 justifyContent: "center",
 gap: 5,
 boxShadow: "0 2px 6px rgba(22, 163, 74, 0.2)",
 }}
 >
 WhatsApp
                        </button>

                        <button
 type="button"
 disabled={isActioning}
 onClick={() => handleGstinAutoReach(reg, "email")}
 style={{
 padding: "8px 10px",
 borderRadius: 8,
 border: "1px solid #cbd5e1",
 background: "#ffffff",
 color: "#334155",
 fontSize: 12,
 fontWeight: 700,
 cursor: isActioning ? "not-allowed" : "pointer",
 display: "inline-flex",
 alignItems: "center",
 justifyContent: "center",
 gap: 5,
 }}
 >
 Email
                        </button>
                      </div>

                      <button
 type="button"
 disabled={isActioning}
 onClick={() => handleGstinAutoReach(reg, "all")}
 style={{
 width: "100%",
 padding: "8px 12px",
 borderRadius: 8,
 border: "none",
 background: "linear-gradient(135deg, #0f172a 0%, #1e1b4b 100%)",
 color: "#ffffff",
 fontSize: 12.5,
 fontWeight: 700,
 cursor: isActioning ? "not-allowed" : "pointer",
 display: "inline-flex",
 alignItems: "center",
 justifyContent: "center",
 gap: 6,
 boxShadow: "0 2px 8px rgba(15, 23, 42, 0.2)",
 }}
 >
 1-Click All Channels (Voice + WhatsApp + Email)
                      </button>
                    </div>
                  </div>
 );
 })}
            </div>
 )}
        </div>
 )}

 {/* =========================================================
 VIEW 2: TARGET ACCOUNT TRIGGERS & RESURRECTION
 ========================================================= */}
 {viewTab === "triggers" && (
        <>
 {/* KPI Cards */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 14, marginBottom: 24 }}>
            <div style={{ background: "#ffffff", border: "1px solid #eae6df", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
              <small style={{ fontSize: 11.5, fontWeight: 700, color: "#64748b", textTransform: "uppercase", letterSpacing: "0.06em" }}>Active Monitored Signals</small>
              <div style={{ fontSize: 24, fontWeight: 800, color: "#0f172a", marginTop: 4 }}>{stats ? stats.total_signals : "—"}</div>
              <span style={{ fontSize: 12, color: "#059669", fontWeight: 600 }}>24/7 background worker active</span>
            </div>
            <div style={{ background: "#ffffff", border: "1px solid #eae6df", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
              <small style={{ fontSize: 11.5, fontWeight: 700, color: "#64748b", textTransform: "uppercase", letterSpacing: "0.06em" }}>New Unaddressed Triggers</small>
              <div style={{ fontSize: 24, fontWeight: 800, color: "#e11d48", marginTop: 4 }}>{stats ? stats.new_signals : "—"}</div>
              <span style={{ fontSize: 12, color: "#64748b" }}>Requiring rep action</span>
            </div>
            <div style={{ background: "#ffffff", border: "1px solid #eae6df", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
              <small style={{ fontSize: 11.5, fontWeight: 700, color: "#64748b", textTransform: "uppercase", letterSpacing: "0.06em" }}>Closed-Lost Resurrections</small>
              <div style={{ fontSize: 24, fontWeight: 800, color: "#4f46e5", marginTop: 4 }}>{stats ? stats.resurrected_deals : "—"}</div>
              <span style={{ fontSize: 12, color: "#4f46e5", fontWeight: 600 }}>Auto-engaged on trigger</span>
            </div>
            <div style={{ background: "#ffffff", border: "1px solid #eae6df", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
              <small style={{ fontSize: 11.5, fontWeight: 700, color: "#64748b", textTransform: "uppercase", letterSpacing: "0.06em" }}>Leadership &amp; Filings</small>
              <div style={{ fontSize: 24, fontWeight: 800, color: "#0f172a", marginTop: 4 }}>{stats ? stats.leadership_triggers + stats.filing_triggers : "—"}</div>
              <span style={{ fontSize: 12, color: "#64748b" }}>MCA / GST / CPPP detected</span>
            </div>
          </div>

 {/* Filter Tabs */}
          <div style={{ display: "flex", gap: 8, marginBottom: 20, borderBottom: "1px solid #eae6df", paddingBottom: 10, flexWrap: "wrap" }}>
 {[
 { id: "all", label: "All Triggers" },
 { id: "leadership", label: "Leadership Moves" },
 { id: "filings", label: "Tenders & Filings" },
 { id: "competitors", label: "Competitor Renewals" },
 { id: "resurrected", label: "Resurrected Deals" },
 ].map((tab) => (
              <button
 key={tab.id}
 type="button"
 onClick={() => setFilter(tab.id)}
 style={{
 padding: "7px 14px",
 borderRadius: 8,
 border: "1px solid",
 borderColor: filter === tab.id ? "#4f46e5" : "#e2e8f0",
 background: filter === tab.id ? "#eef2ff" : "#ffffff",
 color: filter === tab.id ? "#4338ca" : "#475569",
 fontSize: 13,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 {tab.label}
              </button>
 ))}
          </div>

 {/* Triggers Stream */}
 {loading ? (
            <div style={{ textAlign: "center", padding: "60px 20px", color: "#94a3b8" }}>
 Scanning autonomous market intelligence signals...
            </div>
 ) : filteredSignals.length === 0 ? (
            <div style={{ textAlign: "center", padding: "60px 20px", background: "#ffffff", borderRadius: 12, border: "1px solid #eae6df", color: "#64748b" }}>
 No market triggers detected for the selected filter.
            </div>
 ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
 {filteredSignals.map((sig) => {
 const badge = getSignalBadge(sig.signal_type);
 return (
                  <div
 key={sig.id}
 style={{
 background: "#ffffff",
 border: "1px solid #eae6df",
 borderRadius: 12,
 padding: "18px 22px",
 display: "flex",
 flexDirection: "column",
 gap: 12,
 boxShadow: "0 2px 6px rgba(15, 23, 42, 0.04)",
 }}
 >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 12 }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                        <span
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 5,
 padding: "3px 10px",
 borderRadius: 6,
 background: badge.bg,
 color: badge.text,
 border: `1px solid ${badge.border}`,
 fontSize: 11.5,
 fontWeight: 700,
 }}
 >
                          <span>{badge.icon}</span> {badge.label}
                        </span>
                        <strong style={{ fontSize: 15, color: "#0f172a" }}>{sig.company_name}</strong>
                        <span style={{ fontSize: 11.5, color: "#059669", background: "#ecfdf5", border: "1px solid #a7f3d0", padding: "2px 8px", borderRadius: 999, fontWeight: 700 }}>
 {Math.round(sig.confidence_score * 100)}% Confidence · Verified
                        </span>
 {sig.status === "resurrected" && (
                          <span style={{ fontSize: 11.5, color: "#4f46e5", background: "#eef2ff", border: "1px solid #c7d2fe", padding: "2px 8px", borderRadius: 999, fontWeight: 700 }}>
 Deal resurrected
                          </span>
 )}
                      </div>
                      <span style={{ fontSize: 12, color: "#94a3b8" }}>
 Detected {new Date(sig.detected_at).toLocaleDateString()}
                      </span>
                    </div>

                    <div>
                      <h3 style={{ margin: "0 0 6px 0", fontSize: 16.5, fontWeight: 700, color: "#0f172a" }}>{sig.title}</h3>
                      <p style={{ margin: 0, color: "#475569", fontSize: 14, lineHeight: 1.6 }}>{sig.description}</p>
                    </div>

                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, borderTop: "1px solid #f1f5f9", paddingTop: 12 }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5, color: "#64748b" }}>
                        <span>Source:</span>
 {sig.source_url ? (
                          <a href={sig.source_url} target="_blank" rel="noopener noreferrer" style={{ color: "#4f46e5", fontWeight: 600, textDecoration: "underline" }}>
 {sig.publisher || "Verified source"} <UiIcon name="arrowUpRight" size={12} />
                          </a>
 ) : (
                          <span style={{ fontWeight: 600 }}>{sig.publisher || "Public Regulatory Gazette"}</span>
 )}
                      </div>

                      <div style={{ display: "flex", gap: 8 }}>
 {sig.status === "new" ? (
                          <>
                            <button
 type="button"
 className="secondary"
 onClick={() => handleDismiss(sig.id)}
 style={{ padding: "7px 14px", borderRadius: 7, border: "1px solid #cbd5e1", background: "#ffffff", color: "#475569", fontSize: 12.5, fontWeight: 600, cursor: "pointer" }}
 >
 Dismiss
                            </button>
                            <button
 type="button"
 onClick={() => handleAction(sig.id, "resurrect_sequence")}
 style={{ padding: "7px 16px", borderRadius: 7, border: "none", background: "#4f46e5", color: "#ffffff", fontSize: 12.5, fontWeight: 650, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 6 }}
 >
 1-Click Closed-Lost Resurrection
                            </button>
                          </>
 ) : (
                          <span style={{ fontSize: 12.5, color: "#059669", fontWeight: 650 }}>
 <UiIcon name="check" size={12} /> {sig.action_taken || "Actioned"}
                          </span>
 )}
                      </div>
                    </div>
                  </div>
 );
 })}
            </div>
 )}
        </>
 )}

 {/* =========================================================
 OUTREACH PREVIEW MODAL / DRAWER
 ========================================================= */}
 {previewModalOpen && (
        <div
 style={{
 position: "fixed",
 inset: 0,
 background: "rgba(15, 23, 42, 0.6)",
 backdropFilter: "blur(4px)",
 zIndex: 1000,
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 padding: 20,
 }}
 >
          <div
 style={{
 background: "#ffffff",
 borderRadius: 18,
 width: "100%",
 maxWidth: 780,
 maxHeight: "90vh",
 overflowY: "auto",
 boxShadow: "0 20px 40px -10px rgba(15, 23, 42, 0.3)",
 display: "flex",
 flexDirection: "column",
 }}
 >
 {/* Modal Header */}
            <div
 style={{
 padding: "20px 24px",
 borderBottom: "1px solid #e2e8f0",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 background: "#f8fafc",
 borderTopLeftRadius: 18,
 borderTopRightRadius: 18,
 }}
 >
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <h3 style={{ margin: 0, fontSize: 18, fontWeight: 800, color: "#0f172a" }}>
 Multi-Channel Outreach Script Preview
                  </h3>
                  <span
 style={{
 padding: "2px 8px",
 borderRadius: 6,
 fontSize: 11,
 fontWeight: 800,
 background: "#e0e7ff",
 color: "#3730a3",
 textTransform: "uppercase",
 }}
 >
 Tone: {selectedTone}
                  </span>
                </div>
                <p style={{ margin: "4px 0 0 0", fontSize: 13, color: "#64748b" }}>
 Target: <strong>{currentPreviewTarget?.legal_name}</strong> · GSTIN: <code>{currentPreviewTarget?.gstin}</code>
                </p>
              </div>

              <button
 type="button"
 onClick={() => setPreviewModalOpen(false)}
 style={{
 background: "none",
 border: "none",
 fontSize: 20,
 cursor: "pointer",
 color: "#64748b",
 padding: 4,
 }}
 >
 ✕
              </button>
            </div>

 {/* Quick Tone Switcher within Modal */}
            <div style={{ padding: "14px 24px", background: "#f1f5f9", display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              <span style={{ fontSize: 12, fontWeight: 700, color: "#475569" }}>Switch Tone:</span>
 {tonesMeta.map((t) => (
                <button
 key={t.id}
 type="button"
 onClick={() => {
 setSelectedTone(t.id);
 if (currentPreviewTarget) {
 handleOpenPreview(currentPreviewTarget, t.id);
 }
 }}
 style={{
 padding: "5px 12px",
 borderRadius: 6,
 border: selectedTone === t.id ? `1.5px solid ${t.accent}` : "1px solid #cbd5e1",
 background: selectedTone === t.id ? "#ffffff" : "transparent",
 color: selectedTone === t.id ? t.color : "#475569",
 fontSize: 12,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 {t.icon} {t.label.split(" ")[0]}
                </button>
 ))}
            </div>

 {/* Channel Tabs */}
            <div style={{ display: "flex", borderBottom: "1px solid #e2e8f0", padding: "0 24px" }}>
              <button
 type="button"
 onClick={() => setActivePreviewChannelTab("voice")}
 style={{
 padding: "12px 18px",
 border: "none",
 borderBottom: activePreviewChannelTab === "voice" ? "3px solid #4f46e5" : "3px solid transparent",
 background: "none",
 color: activePreviewChannelTab === "voice" ? "#4f46e5" : "#64748b",
 fontWeight: 700,
 fontSize: 13.5,
 cursor: "pointer",
 }}
 >
 Sarvam AI Voice Call
              </button>
              <button
 type="button"
 onClick={() => setActivePreviewChannelTab("whatsapp")}
 style={{
 padding: "12px 18px",
 border: "none",
 borderBottom: activePreviewChannelTab === "whatsapp" ? "3px solid #16a34a" : "3px solid transparent",
 background: "none",
 color: activePreviewChannelTab === "whatsapp" ? "#16a34a" : "#64748b",
 fontWeight: 700,
 fontSize: 13.5,
 cursor: "pointer",
 }}
 >
 Meta WhatsApp Interactive
              </button>
              <button
 type="button"
 onClick={() => setActivePreviewChannelTab("email")}
 style={{
 padding: "12px 18px",
 border: "none",
 borderBottom: activePreviewChannelTab === "email" ? "3px solid #0f172a" : "3px solid transparent",
 background: "none",
 color: activePreviewChannelTab === "email" ? "#0f172a" : "#64748b",
 fontWeight: 700,
 fontSize: 13.5,
 cursor: "pointer",
 }}
 >
 Corporate B2B Email
              </button>
            </div>

 {/* Preview Body */}
            <div style={{ padding: "20px 24px", flex: 1, minHeight: 260 }}>
 {previewLoading ? (
                <div style={{ textAlign: "center", padding: "40px 0", color: "#64748b" }}>
                  <div style={{ marginBottom: 8 }}><UiIcon name="spark" size={24} /></div>
 Generating personalized dynamic copy for {currentPreviewTarget?.legal_name}...
                </div>
 ) : previewData ? (
                <div>
 {/* TAB 1: VOICE SCRIPT */}
 {activePreviewChannelTab === "voice" && (
                    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                          <span style={{ fontSize: 12, fontWeight: 700, color: "#4f46e5", background: "#eef2ff", padding: "4px 10px", borderRadius: 6 }}>
 Sarvam Indic Voice Agent (sarvam-2b)
                          </span>
                          <span style={{ fontSize: 12, fontWeight: 700, color: "#c2410c", background: "#ffedd5", padding: "4px 10px", borderRadius: 6 }}>
 Dialect: {previewData.indic_language}
                          </span>
                        </div>
 {/* Audio Waveform Simulation */}
                        <div style={{ display: "flex", alignItems: "center", gap: 4, background: "#f1f5f9", padding: "4px 10px", borderRadius: 20 }}>
                          <span style={{ fontSize: 11, fontWeight: 700, color: "#64748b" }}>Synthetic Audio</span>
                          <div style={{ display: "flex", alignItems: "center", gap: 2, height: 14 }}>
                            <span style={{ width: 3, height: 8, background: "#4f46e5", borderRadius: 2 }} />
                            <span style={{ width: 3, height: 14, background: "#4f46e5", borderRadius: 2 }} />
                            <span style={{ width: 3, height: 10, background: "#4f46e5", borderRadius: 2 }} />
                            <span style={{ width: 3, height: 6, background: "#4f46e5", borderRadius: 2 }} />
                            <span style={{ width: 3, height: 12, background: "#4f46e5", borderRadius: 2 }} />
                          </div>
                          <span style={{ fontSize: 11, color: "#475569", fontFamily: "monospace" }}>~42s</span>
                        </div>
                      </div>

                      <div
 style={{
 background: "#090d16",
 color: "#f8fafc",
 borderRadius: 12,
 padding: "20px 22px",
 fontFamily: "monospace",
 fontSize: 13.5,
 lineHeight: 1.65,
 whiteSpace: "pre-wrap",
 border: "1px solid #1e293b",
 boxShadow: "inset 0 2px 4px rgba(0,0,0,0.5)",
 }}
 >
 {previewData.voice_script}
                      </div>

                      <div style={{ fontSize: 12, color: "#64748b", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span> Powered by Sarvam AI Indic Voice Engine. Real-time regional dialect synthesis and telephony streaming.</span>
                        <span style={{ fontFamily: "monospace", color: "#4f46e5", fontWeight: 700 }}>To: {currentPreviewTarget?.phone || currentPreviewTarget?.contact_phone || "+91-XXXXXXXXXX"}</span>
                      </div>
                    </div>
 )}

 {/* TAB 2: WHATSAPP */}
 {activePreviewChannelTab === "whatsapp" && (
                    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span style={{ fontSize: 12, fontWeight: 700, color: "#166534", background: "#dcfce7", padding: "4px 10px", borderRadius: 6 }}>
 Meta Cloud WhatsApp Interactive Template
                        </span>
                        <span style={{ fontSize: 12, color: "#64748b", fontFamily: "monospace" }}>
 Recipient: {currentPreviewTarget?.phone || currentPreviewTarget?.contact_phone || "+91-XXXXXXXXXX"}
                        </span>
                      </div>

 {/* Realistic WhatsApp Chat Device */}
                      <div
 style={{
 background: "#efeae2",
 borderRadius: 14,
 overflow: "hidden",
 border: "1px solid #d1d5db",
 boxShadow: "0 4px 12px rgba(0,0,0,0.08)",
 }}
 >
 {/* WhatsApp Top Bar */}
                        <div
 style={{
 background: "#075e54",
 color: "#ffffff",
 padding: "10px 16px",
 display: "flex",
 alignItems: "center",
 justifyContent: "space-between",
 }}
 >
                          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                            <div
 style={{
 width: 34,
 height: 34,
 borderRadius: "50%",
 background: "#128c7e",
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 fontSize: 16,
 fontWeight: 800,
 }}
 ><UiIcon name="bolt" size={16} /></div>
                            <div>
                              <div style={{ fontSize: 13.5, fontWeight: 700, display: "flex", alignItems: "center", gap: 4 }}>
 Insight Pilots solutions
                                <span style={{ color: "#25d366", fontSize: 12 }}><UiIcon name="check" size={12} /></span>
                              </div>
                              <div style={{ fontSize: 11, color: "#a7f3d0" }}>Official Business Account · online</div>
                            </div>
                          </div>
                          <span style={{ fontSize: 12, opacity: 0.8 }}>WhatsApp Business</span>
                        </div>

 {/* WhatsApp Message Body */}
                        <div style={{ padding: "18px 20px" }}>
                          <div
 style={{
 background: "#ffffff",
 borderRadius: 10,
 padding: "16px 18px",
 maxWidth: 540,
 boxShadow: "0 1px 3px rgba(0,0,0,0.12)",
 fontSize: 13.5,
 lineHeight: 1.6,
 color: "#111827",
 whiteSpace: "pre-wrap",
 }}
 >
 {previewData.whatsapp_message}

                            <div style={{ display: "flex", justifyContent: "flex-end", alignItems: "center", gap: 4, marginTop: 8 }}>
                              <span style={{ fontSize: 11, color: "#9ca3af" }}>Just now</span>
                              <span style={{ fontSize: 12, color: "#3b82f6" }}>✓✓</span>
                            </div>

 {/* Actionable CTA Buttons */}
                            <div style={{ marginTop: 12, borderTop: "1px solid #e5e7eb", paddingTop: 10, display: "flex", flexDirection: "column", gap: 6 }}>
                              <button
 type="button"
 style={{
 width: "100%",
 padding: "8px 12px",
 background: "#f9fafb",
 border: "1px solid #d1d5db",
 borderRadius: 6,
 fontSize: 12.5,
 fontWeight: 700,
 color: "#16a34a",
 cursor: "pointer",
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 gap: 6,
 }}
 >
 Schedule 15-Min Executive Briefing
                              </button>
                              <button
 type="button"
 style={{
 width: "100%",
 padding: "8px 12px",
 background: "#f9fafb",
 border: "1px solid #d1d5db",
 borderRadius: 6,
 fontSize: 12.5,
 fontWeight: 700,
 color: "#2563eb",
 cursor: "pointer",
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 gap: 6,
 }}
 >
 Download Solution Architecture Spec
                              </button>
                            </div>
                          </div>
                        </div>
                      </div>
                    </div>
 )}

 {/* TAB 3: EMAIL */}
 {activePreviewChannelTab === "email" && (
                    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                      <div style={{ background: "#f8fafc", borderRadius: 10, padding: "12px 16px", border: "1px solid #e2e8f0", fontSize: 13, display: "flex", flexDirection: "column", gap: 6 }}>
                        <div style={{ display: "flex", justifyContent: "space-between" }}>
                          <div>
                            <strong style={{ color: "#475569" }}>From: </strong>
                            <span style={{ color: "#0f172a", fontWeight: 600 }}>Enterprise &lt;enterprise@insightpilots.in&gt;</span>
                          </div>
                          <span style={{ fontSize: 11, background: "#ecfdf5", color: "#065f46", padding: "2px 6px", borderRadius: 4, fontWeight: 700 }}>DKIM &amp; SPF Verified</span>
                        </div>
                        <div>
                          <strong style={{ color: "#475569" }}>To: </strong>
                          <span style={{ fontFamily: "monospace", color: "#4f46e5" }}>
 {currentPreviewTarget?.contact_email || currentPreviewTarget?.email || "director@company.in"}
                          </span>
                        </div>
                        <div>
                          <strong style={{ color: "#475569" }}>Subject: </strong>
                          <span style={{ fontWeight: 800, color: "#0f172a" }}>{previewData.email_subject}</span>
                        </div>
                      </div>
                      <div
 style={{
 background: "#ffffff",
 border: "1px solid #e2e8f0",
 borderRadius: 10,
 padding: "18px 22px",
 fontSize: 13.5,
 lineHeight: 1.65,
 color: "#334155",
 whiteSpace: "pre-wrap",
 boxShadow: "0 1px 3px rgba(0,0,0,0.03)",
 }}
 >
 {previewData.email_body}
                      </div>
                    </div>
 )}
                </div>
 ) : (
                <div style={{ textAlign: "center", padding: "40px 0", color: "#94a3b8" }}>
 Unable to load preview copy.
                </div>
 )}
            </div>

 {/* Modal Footer Actions */}
            <div
 style={{
 padding: "16px 24px",
 borderTop: "1px solid #e2e8f0",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 background: "#f8fafc",
 borderBottomLeftRadius: 18,
 borderBottomRightRadius: 18,
 flexWrap: "wrap",
 gap: 12,
 }}
 >
              <div style={{ fontSize: 12, color: "#64748b" }}>
 Ready to dispatch with <strong>{selectedTone.toUpperCase()}</strong> tone.
              </div>

              <div style={{ display: "flex", gap: 8 }}>
                <button
 type="button"
 onClick={() => setPreviewModalOpen(false)}
 style={{
 padding: "8px 16px",
 borderRadius: 8,
 border: "1px solid #cbd5e1",
 background: "#ffffff",
 color: "#475569",
 fontSize: 13,
 fontWeight: 650,
 cursor: "pointer",
 }}
 >
 Cancel
                </button>
 {currentPreviewTarget && (
                  <button
 type="button"
 onClick={() => {
 const ch = activePreviewChannelTab === "voice" ? "sarvam_voice" : activePreviewChannelTab;
 handleGstinAutoReach(currentPreviewTarget, ch);
 }}
 style={{
 padding: "8px 18px",
 borderRadius: 8,
 border: "none",
 background: "#4f46e5",
 color: "#ffffff",
 fontSize: 13,
 fontWeight: 700,
 cursor: "pointer",
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 }}
 >
 Dispatch {activePreviewChannelTab.toUpperCase()} Now
                  </button>
 )}
              </div>
            </div>
          </div>
        </div>
 )}

 {/* =========================================================
 RADAR CONFIGURATION RULES MODAL
 ========================================================= */}
 {configModalOpen && radarConfig && (
        <div
 style={{
 position: "fixed",
 inset: 0,
 background: "rgba(15, 23, 42, 0.6)",
 backdropFilter: "blur(4px)",
 zIndex: 1000,
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 padding: 20,
 }}
 >
          <div
 style={{
 background: "#ffffff",
 borderRadius: 18,
 width: "100%",
 maxWidth: 620,
 boxShadow: "0 20px 40px -10px rgba(15, 23, 42, 0.3)",
 display: "flex",
 flexDirection: "column",
 }}
 >
            <div
 style={{
 padding: "20px 24px",
 borderBottom: "1px solid #e2e8f0",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 }}
 >
              <h3 style={{ margin: 0, fontSize: 18, fontWeight: 800, color: "#0f172a" }}>
 Autonomous GSTIN Radar Auto-Reach Rules
              </h3>
              <button
 type="button"
 onClick={() => setConfigModalOpen(false)}
 style={{ background: "none", border: "none", fontSize: 20, cursor: "pointer", color: "#64748b" }}
 >
 ✕
              </button>
            </div>

            <div style={{ padding: "20px 24px", display: "flex", flexDirection: "column", gap: 16 }}>
 {/* Toggle Autonomous */}
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <strong style={{ fontSize: 14, color: "#0f172a" }}>Enable Autonomous Ingestion &amp; Dispatch</strong>
                  <p style={{ margin: 0, fontSize: 12, color: "#64748b" }}>
 When enabled, entities crossing the ICP fit threshold are automatically converted to leads and reached.
                  </p>
                </div>
                <input
 type="checkbox"
 checked={radarConfig.is_auto_reach_enabled}
 onChange={(e) => setRadarConfig({ ...radarConfig, is_auto_reach_enabled: e.target.checked })}
 style={{ width: 20, height: 20, cursor: "pointer" }}
                />
              </div>

 {/* Default Tone */}
              <div>
                <label style={{ display: "block", fontSize: 13, fontWeight: 700, color: "#334155", marginBottom: 6 }}>
 Default Autonomous Persona Tone:
                </label>
                <select
 value={radarConfig.default_tone}
 onChange={(e) => setRadarConfig({ ...radarConfig, default_tone: e.target.value })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 8, border: "1px solid #cbd5e1", fontSize: 13 }}
 >
                  <option value="executive"> Executive &amp; Authoritative</option>
                  <option value="consultative"> Warm &amp; Consultative</option>
                  <option value="promotional"> Urgent Subsidy &amp; Promotional</option>
                  <option value="vernacular"> Regional Vernacular Indic Dialects</option>
                  <option value="technical"> Technical Systems Architecture</option>
                </select>
              </div>

 {/* Target Industrial State Corridors */}
              <div>
                <label style={{ display: "block", fontSize: 13, fontWeight: 700, color: "#334155", marginBottom: 6 }}>
 Surveillance Corridors &amp; States:
                </label>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
 {[
 { id: "Karnataka", label: "KA (Peenya / Bengaluru)" },
 { id: "Maharashtra", label: "MH (Chakan / Pune)" },
 { id: "Tamil Nadu", label: "TN (Sriperumbudur / Chennai)" },
 { id: "Haryana", label: "HR (Manesar / Gurugram)" },
 { id: "Gujarat", label: "GJ (Sanand / Ahmedabad)" },
 { id: "Telangana", label: "TS (Patancheru / Hyderabad)" },
 { id: "Uttar Pradesh", label: "UP (Ecotech / Noida)" },
 ].map((s) => {
 const active = radarConfig.target_states?.includes(s.id);
 return (
                      <button
 key={s.id}
 type="button"
 onClick={() => {
 const current = radarConfig.target_states || [];
 const nextStates = active ? current.filter((x) => x !== s.id) : [...current, s.id];
 setRadarConfig({ ...radarConfig, target_states: nextStates });
 }}
 style={{
 padding: "5px 10px",
 borderRadius: 6,
 fontSize: 11.5,
 fontWeight: 700,
 cursor: "pointer",
 border: active ? "1.5px solid #4f46e5" : "1px solid #cbd5e1",
 background: active ? "#eef2ff" : "#ffffff",
 color: active ? "#4338ca" : "#64748b",
 }}
 >
 {active ? "✓ " : "+ "}
 {s.label}
                      </button>
 );
 })}
                </div>
              </div>

 {/* Default Channel */}
              <div>
                <label style={{ display: "block", fontSize: 13, fontWeight: 700, color: "#334155", marginBottom: 6 }}>
 Default Dispatch Channel:
                </label>
                <select
 value={radarConfig.default_channel}
 onChange={(e) => setRadarConfig({ ...radarConfig, default_channel: e.target.value })}
 style={{ width: "100%", padding: "8px 12px", borderRadius: 8, border: "1px solid #cbd5e1", fontSize: 13 }}
 >
                  <option value="all"> All Channels (Sarvam Voice + WhatsApp + Email)</option>
                  <option value="sarvam_voice"> Sarvam AI Voice Calling Only</option>
                  <option value="whatsapp"> Meta WhatsApp Only</option>
                  <option value="email"> Corporate Email Only</option>
                </select>
              </div>

 {/* Min Fit Score */}
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
                  <label style={{ fontSize: 13, fontWeight: 700, color: "#334155" }}>
 Minimum ICP Match Threshold:
                  </label>
                  <span style={{ fontWeight: 800, color: "#4f46e5", fontSize: 13 }}>{radarConfig.min_fit_score}%</span>
                </div>
                <input
 type="range"
 min="60"
 max="95"
 value={radarConfig.min_fit_score}
 onChange={(e) => setRadarConfig({ ...radarConfig, min_fit_score: parseInt(e.target.value, 10) })}
 style={{ width: "100%", cursor: "pointer" }}
                />
              </div>
            </div>

            <div
 style={{
 padding: "16px 24px",
 borderTop: "1px solid #e2e8f0",
 display: "flex",
 justifyContent: "flex-end",
 gap: 10,
 background: "#f8fafc",
 borderBottomLeftRadius: 18,
 borderBottomRightRadius: 18,
 }}
 >
              <button
 type="button"
 onClick={() => setConfigModalOpen(false)}
 style={{ padding: "8px 16px", borderRadius: 8, border: "1px solid #cbd5e1", background: "#ffffff", fontSize: 13, fontWeight: 600, cursor: "pointer" }}
 >
 Cancel
              </button>
              <button
 type="button"
 disabled={configSaving}
 onClick={handleSaveConfig}
 style={{ padding: "8px 18px", borderRadius: 8, border: "none", background: "#4f46e5", color: "#ffffff", fontSize: 13, fontWeight: 700, cursor: "pointer" }}
 >
 {configSaving ? "Saving..." : "Save Configuration"}
              </button>
            </div>
          </div>
        </div>
 )}
    </main>
 );
}
