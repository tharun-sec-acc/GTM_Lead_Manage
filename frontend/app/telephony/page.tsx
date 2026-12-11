"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";
import UiIcon from "../../components/ui-icon";

const API_BASE = getApiBase();

interface CallRecord {
 id: string;
 from_number: string;
 to_number: string;
 status: string;
 duration_seconds: number;
 recording_url: string | null;
 transcript: string | null;
 ai_summary: string | null;
 sentiment: string | null;
 disposition_code: string | null;
 notes?: string | null;
 created_at: string;
}

interface SarvamLanguage {
 code: string;
 name: string;
 default_voice?: string;
 script_sample?: string;
}

interface SarvamPersona {
 id: string;
 name: string;
 tone: string;
 use_case: string;
}

interface SarvamDisposition {
 code: string;
 label: string;
 sentiment: string;
 description: string;
}

interface LeadContext {
 lead_id: string;
 company_name: string;
 contact_name: string;
 contact_phone: string;
 contact_email: string;
 contact_title: string;
 location: string;
 industry: string;
 lifecycle_stage: string;
 score?: number;
 recommended_language: string;
 language_name: string;
 agent_voice?: string;
 recommended_persona: string;
 recommended_objective: string;
 opening_greeting: string;
 has_overdue_invoice: boolean;
 overdue_invoice_number?: string | null;
 has_active_deal: boolean;
 deal_name?: string | null;
}

interface CrmLead {
 id: string;
 company_name: string;
 phone?: string | null;
 email?: string | null;
 location?: string | null;
 industry?: string | null;
 lifecycle_stage?: string | null;
}

interface SimTurn {
 speaker: "agent" | "user";
 text: string;
 intent?: string;
 confidence?: number;
 time?: string;
 audio_base64?: string | null;
}

interface WebCallLinkItem {
 call_id: string;
 webcall_url: string;
 recipient_name: string;
 purpose: string;
 webrtc_session_id: string;
 created_at: string;
}

function TelephonyContent() {
 const searchParams = useSearchParams();
 const { token } = useAuth();
 const [activeTab, setActiveTab] = useState<"webcalling" | "sarvam_agent" | "carrier_voice" | "recordings_vault">("webcalling");
 const [calls, setCalls] = useState<CallRecord[]>([]);
 const [phoneNumber, setPhoneNumber] = useState("+91-98450-88123");
 const [activeCall, setActiveCall] = useState<CallRecord | null>(null);
 const [callTimer, setCallTimer] = useState<number>(0);
 const [selectedCall, setSelectedCall] = useState<CallRecord | null>(null);
 const [callDisposition, setCallDisposition] = useState("connected_interested");
 const [callNotes, setCallNotes] = useState("");
 const [carrierProvider, setCarrierProvider] = useState<"twilio" | "exotel" | "plivo" | "mock">("exotel");

  // In-Browser Softphone Controls

  // WebCalling Links State
 const [webCallRecipient, setWebCallRecipient] = useState("Ramesh Narayanan");
 const [webCallPurpose, setWebCallPurpose] = useState("AIS-140 GPS Compliance Architecture Review");
 const [webCallLeadId, setWebCallLeadId] = useState("");
 const [webCallGenerating, setWebCallGenerating] = useState(false);
   const [webCallLinks, setWebCallLinks] = useState<WebCallLinkItem[]>([]);
 const [copiedLink, setCopiedLink] = useState<string | null>(null);

  // CRM Leads List & Lead 360 Intelligence State
 const [crmLeads, setCrmLeads] = useState<CrmLead[]>([]);
 const [selectedLeadId, setSelectedLeadId] = useState<string>("");
 const [leadContext, setLeadContext] = useState<LeadContext | null>(null);
 const [loadingContext, setLoadingContext] = useState<boolean>(false);

  // Sarvam Voice Agents State
 const [sarvamLanguages, setSarvamLanguages] = useState<SarvamLanguage[]>([
 { code: "hi-IN", name: "Hindi (हिंदी)", default_voice: "meera" },
 { code: "en-IN", name: "Indian English", default_voice: "arvind" },
 { code: "ta-IN", name: "Tamil (தமிழ்)", default_voice: "kavitha" },
 { code: "te-IN", name: "Telugu (తెలుగు)", default_voice: "lakshmi" },
 { code: "kn-IN", name: "Kannada (ಕನ್ನಡ)", default_voice: "chandra" },
 { code: "mr-IN", name: "Marathi (मराठी)", default_voice: "aarohi" },
 { code: "gu-IN", name: "Gujarati (ગુજરાતી)", default_voice: "diya" },
 { code: "bn-IN", name: "Bengali (বাংলা)", default_voice: "tanusree" },
 { code: "ml-IN", name: "Malayalam (മലയാളം)", default_voice: "ananya" },
 { code: "pa-IN", name: "Punjabi (ਪੰਜਾਬੀ)", default_voice: "harpreet" },
 { code: "od-IN", name: "Odia (ଓଡ଼ିଆ)", default_voice: "itishree" },
 ]);
 const [sarvamPersonas, setSarvamPersonas] = useState<SarvamPersona[]>([]);
 const [sarvamDispositions, setSarvamDispositions] = useState<SarvamDisposition[]>([]);
 const [selectedLang, setSelectedLang] = useState("hi-IN");
 const [selectedPersona, setSelectedPersona] = useState("Priya (Senior Fleet Solutions Specialist)");
 const [rateCard, setRateCard] = useState<{ webrtc_browser?: any; pstn_carrier_rates?: any[] } | null>(null);
 const [ccStatus, setCcStatus] = useState<{ business_hours_ist?: string; within_business_hours?: boolean; missed_count?: number; positive_quality_pct?: number } | null>(null);
 const [agentPhone, setAgentPhone] = useState("+91-98450-88123");
 const [agentObjective, setAgentObjective] = useState("AIS-140 Fleet Compliance & Commercial Telematics Pilot");
 const [agentLeadName, setAgentLeadName] = useState("");
 const [agentCompanyName, setAgentCompanyName] = useState("");
 const [agentLaunching, setAgentLaunching] = useState(false);
 const [agentResult, setAgentResult] = useState<any | null>(null);
 const [activeSarvamCallId, setActiveSarvamCallId] = useState<string | null>(null);
 const [voiceSpeed, setVoiceSpeed] = useState("1.0");

  // Post-Call Central OS Auto-Sync State
 const [syncDisposition, setSyncDisposition] = useState("connected_interested");
 const [syncDuration, setSyncDuration] = useState(65);
 const [syncAutoWhatsapp, setSyncAutoWhatsapp] = useState(true);
 const [syncAutoCrm, setSyncAutoCrm] = useState(true);
 const [syncingCall, setSyncingCall] = useState(false);
 const [syncSuccessResult, setSyncSuccessResult] = useState<any | null>(null);

  // Sarvam Interactive Voice Simulator
 const [simTurns, setSimTurns] = useState<SimTurn[]>([
 {
 speaker: "agent",
 text: "नमस्ते विजय जी! मैं InsightPilots AI से प्रिया बात कर रही हूँ। क्या मेरी बात VRL Logistics के फ्लीट ऑपरेशन्स टीम से हो रही है?",
 intent: "initial_greeting",
 confidence: 0.98,
 time: "Just now",
 },
 ]);
 const [simInput, setSimInput] = useState("");
 const [simLoading, setSimLoading] = useState(false);

  // Batch Campaign State
 const [batchLaunching, setBatchLaunching] = useState(false);
 const [batchResult, setBatchResult] = useState<any | null>(null);

  // Audio Player State for Recordings Vault
 const [playingCallId, setPlayingCallId] = useState<string | null>(null);
 const [playbackSpeed, setPlaybackSpeed] = useState<number>(1);
 const [searchVault, setSearchVault] = useState("");
 const [vaultFilter, setVaultFilter] = useState<"all" | "pstn" | "webcall" | "sarvam">("all");

 const headers = {
    "Content-Type": "application/json",
 ...(token ? { Authorization: `Bearer ${token}` } : {}),
 };

 const loadCalls = async () => {
 try {
 const res = await fetch(`${API_BASE}/telephony/calls`, { headers, credentials: "include" });
 if (res.ok) {
 const data = await res.json();
 setCalls(data);
 if (data.length > 0 && !selectedCall) {
 setSelectedCall(data[0]);
 }
 }
 } catch {
      // quiet fail
 }
 };

 const loadSarvamMetadata = async () => {
 try {
 const res = await fetch(`${API_BASE}/telephony/sarvam/languages`, { headers });
 if (res.ok) {
 const data = await res.json();
 if (data.languages && Array.isArray(data.languages)) setSarvamLanguages(data.languages);
 if (data.personas && Array.isArray(data.personas)) setSarvamPersonas(data.personas);
 if (data.dispositions && Array.isArray(data.dispositions)) setSarvamDispositions(data.dispositions);
 }
 } catch {
      // quiet fail
 }
 };

 const loadCrmLeads = async () => {
 try {
 const res = await fetch(`${API_BASE}/leads`, { headers, credentials: "include" });
 if (res.ok) {
 const data = await res.json();
 if (Array.isArray(data)) {
 setCrmLeads(data);
 }
 }
 } catch {
      // quiet fail
 }
 };

 const loadLeadContext = async (leadId: string) => {
 if (!leadId) {
 setLeadContext(null);
 return;
 }
 setLoadingContext(true);
 setSyncSuccessResult(null);
 try {
 const res = await fetch(`${API_BASE}/telephony/sarvam/lead-context/${encodeURIComponent(leadId)}`, { headers });
 if (res.ok) {
 const data: LeadContext = await res.json();
 setLeadContext(data);
 if (data.contact_name) setAgentLeadName(data.contact_name);
 if (data.company_name) {
 setAgentCompanyName(data.company_name);
 setWebCallRecipient(`${data.contact_name || "Lead Executive"} (${data.company_name})`);
 }
 if (data.contact_phone) {
 setAgentPhone(data.contact_phone);
 setPhoneNumber(data.contact_phone);
 }
 if (data.recommended_language) setSelectedLang(data.recommended_language);
 if (data.recommended_persona) setSelectedPersona(data.recommended_persona);
 if (data.recommended_objective) setAgentObjective(data.recommended_objective);
 if (data.opening_greeting) {
 setSimTurns([
 {
 speaker: "agent",
 text: data.opening_greeting,
 intent: data.has_overdue_invoice
 ? "overdue_reminder"
 : data.has_active_deal
 ? "active_deal_briefing"
 : "contextual_greeting",
 confidence: 0.99,
 time: "Just now",
 },
 ]);
 }
 }
 } catch {
      // quiet fail
 } finally {
 setLoadingContext(false);
 }
 };

 const handleSelectLead = (leadId: string) => {
 setSelectedLeadId(leadId);
 setWebCallLeadId(leadId);
 loadLeadContext(leadId);
 };

 useEffect(() => {
 loadCalls();
 loadSarvamMetadata();
 loadCrmLeads();
 }, []);

  // Parse URL Search Parameters (e.g. ?lead=xxx&tab=sarvam_agent)
 useEffect(() => {
 const leadParam = searchParams.get("lead");
 const tabParam = searchParams.get("tab");
 const phoneParam = searchParams.get("phone");
 const recipientParam = searchParams.get("recipient");

 if (tabParam === "sarvam_agent" || tabParam === "carrier_voice" || tabParam === "webcalling" || tabParam === "recordings_vault") {
 setActiveTab(tabParam as any);
 } else if (leadParam) {
 setActiveTab("sarvam_agent");
 }

 if (phoneParam) {
 setPhoneNumber(phoneParam);
 setAgentPhone(phoneParam);
 }
 if (recipientParam) {
 setWebCallRecipient(recipientParam);
 setAgentCompanyName(recipientParam);
 }
 if (leadParam) {
 setSelectedLeadId(leadParam);
 setWebCallLeadId(leadParam);
 loadLeadContext(leadParam);
 }
 }, [searchParams]);

 useEffect(() => {
 let interval: any;
 if (activeCall) {
 interval = setInterval(() => setCallTimer((prev) => prev + 1), 1000);
 } else {
 setCallTimer(0);
 }
 return () => clearInterval(interval);
 }, [activeCall]);

 const playSpeechAudio = (text: string, base64Audio?: string | null) => {
 if (base64Audio) {
 try {
 const audio = new Audio("data:audio/wav;base64," + base64Audio);
 audio.play().catch(() => {});
 return;
 } catch {
        // quiet fallback
 }
 }
 if (typeof window !== "undefined" && "speechSynthesis" in window) {
 window.speechSynthesis.cancel();
 const utter = new SpeechSynthesisUtterance(text);
 utter.rate = parseFloat(voiceSpeed) || 1.0;
 utter.lang = selectedLang;
 window.speechSynthesis.speak(utter);
 }
 };

 const handleDial = async (numberToDial?: string, leadId?: string) => {
 const target = numberToDial || phoneNumber;
 if (!target || target.length < 5) {
 alert("Please enter a valid phone number");
 return;
 }
 try {
 const res = await fetch(`${API_BASE}/telephony/calls/dial`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({ to_number: target, lead_id: leadId || selectedLeadId || undefined }),
 });
 if (res.ok) {
 const call = await res.json();
 setActiveCall(call);
 loadCalls();
 }
 } catch {
 alert("Could not start the call log");
 }
 };

 const handleHangup = async () => {
 if (!activeCall) return;
 try {
 const res = await fetch(`${API_BASE}/telephony/calls/${activeCall.id}/hangup`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 status: "completed",
 duration_seconds: callTimer,
 disposition_code: callDisposition,
 notes: callNotes || "Call recorded manually.",
 }),
 });
 if (res.ok) {
 const ended = await res.json();
 setActiveCall(null);
 setSelectedCall(ended);
 setCallNotes("");
 loadCalls();
 }
 } catch {
 alert("Could not finish the call log");
 }
 };

 const handleCreateWebCallLink = async (e: React.FormEvent) => {
 e.preventDefault();
 setWebCallGenerating(true);
 try {
 const res = await fetch(`${API_BASE}/telephony/webcall/create-link`, {
 method: "POST",
 headers,
 body: JSON.stringify({
 recipient_name: webCallRecipient,
 purpose: webCallPurpose,
 lead_id: webCallLeadId || selectedLeadId || undefined,
 }),
 });
 if (res.ok) {
 const data = await res.json();
 setWebCallLinks((prev) => [data, ...prev]);
 loadCalls();
 } else {
 alert("Failed to create WebCalling link.");
 }
 } catch {
 alert("Error generating WebCalling link.");
 } finally {
 setWebCallGenerating(false);
 }
 };

 const handleCopyLink = (url: string) => {
 const fullUrl = `${window.location.origin}${url}`;
 navigator.clipboard.writeText(fullUrl);
 setCopiedLink(url);
 setTimeout(() => setCopiedLink(null), 3000);
 };

 const handleLaunchSarvamAgent = async (e: React.FormEvent) => {
 e.preventDefault();
 setAgentLaunching(true);
 setAgentResult(null);
 setSyncSuccessResult(null);
 try {
 const res = await fetch(`${API_BASE}/telephony/sarvam/outbound-agent`, {
 method: "POST",
 headers,
 body: JSON.stringify({
 to_number: agentPhone,
 lead_name: agentLeadName,
 company_name: agentCompanyName,
 language: selectedLang,
 agent_persona: selectedPersona,
 objective: agentObjective,
 }),
 });
 if (res.ok) {
 const data = await res.json();
 setAgentResult(data);
 setActiveSarvamCallId(data.call_id);
 if (data.initial_greeting) {
 setSimTurns((prev) => [
 ...prev,
 {
 speaker: "agent",
 text: data.initial_greeting,
 intent: "outbound_initial_greeting",
 confidence: 0.99,
 time: "Just now",
 audio_base64: data.audio_base64,
 },
 ]);
 if (data.audio_base64) {
 playSpeechAudio(data.initial_greeting, data.audio_base64);
 }
 }
 loadCalls();
 } else {
 const err = await res.json().catch(() => ({}));
 alert(err.detail || "Failed to launch voice agent.");
 }
 } catch {
 alert("Failed to connect to Sarvam AI voice service.");
 } finally {
 setAgentLaunching(false);
 }
 };

 const handleSimulateTurn = async (e: React.FormEvent) => {
 e.preventDefault();
 if (!simInput.trim()) return;

 const userText = simInput.trim();
 setSimTurns((prev) => [...prev, { speaker: "user", text: userText, time: "Just now" }]);
 setSimInput("");
 setSimLoading(true);

 try {
 const res = await fetch(`${API_BASE}/telephony/sarvam/simulate-turn`, {
 method: "POST",
 headers,
 body: JSON.stringify({
 call_id: activeSarvamCallId || "sim_" + Date.now(),
 user_speech_transcript: userText,
 lead_name: agentLeadName,
 company_name: agentCompanyName,
 language: selectedLang,
 }),
 });
 if (res.ok) {
 const data = await res.json();
 const newTurn: SimTurn = {
 speaker: "agent",
 text: data.agent_response_text || "Ji bilkul, main samajh gayi.",
 intent: data.detected_intent || "general_inquiry",
 confidence: data.confidence_score || 0.96,
 time: "Just now",
 audio_base64: data.audio_base64,
 };
 setSimTurns((prev) => [...prev, newTurn]);
 if (data.audio_base64) {
 playSpeechAudio(newTurn.text, data.audio_base64);
 }
 }
 } catch {
      // quiet fallback
 } finally {
 setSimLoading(false);
 }
 };

 const handleCompleteSarvamCall = async () => {
 const callId = activeSarvamCallId || agentResult?.call_id || ("call_sarvam_" + Date.now());
 setSyncingCall(true);
 setSyncSuccessResult(null);

 try {
 const res = await fetch(`${API_BASE}/telephony/sarvam/calls/${encodeURIComponent(callId)}/complete`, {
 method: "POST",
 headers,
 body: JSON.stringify({
 lead_id: selectedLeadId || undefined,
 disposition_code: syncDisposition,
 duration_seconds: syncDuration,
 transcript_turns: simTurns,
 auto_send_whatsapp: syncAutoWhatsapp,
 auto_schedule_crm: syncAutoCrm,
 }),
 });

 if (res.ok) {
 const result = await res.json();
 setSyncSuccessResult(result);
 loadCalls();
 } else {
 const err = await res.json().catch(() => ({}));
 alert(err.detail || "Failed to complete call and sync with Central OS.");
 }
 } catch {
 alert("Error synchronizing call with Central OS.");
 } finally {
 setSyncingCall(false);
 }
 };

 const handleBatchCampaign = async () => {
 setBatchLaunching(true);
 setBatchResult(null);
 try {
 const leadIds = crmLeads.length > 0 ? crmLeads.slice(0, 10).map((l) => l.id) : ["lead_mock_1", "lead_mock_2"];
 const res = await fetch(`${API_BASE}/telephony/agent/batch-campaign`, {
 method: "POST",
 headers,
 body: JSON.stringify({
 lead_ids: leadIds,
 language: selectedLang,
 agent_persona: selectedPersona,
 objective: agentObjective,
 }),
 });
 if (res.ok) {
 const data = await res.json();
 setBatchResult(data);
 loadCalls();
 } else {
 alert("Batch campaign failed to launch.");
 }
 } catch {
 alert("Error dispatching batch campaign.");
 } finally {
 setBatchLaunching(false);
 }
 };

 const formatTimer = (sec: number) => {
 const m = Math.floor(sec / 60).toString().padStart(2, "0");
 const s = (sec % 60).toString().padStart(2, "0");
 return `${m}:${s}`;
 };

 const filteredCalls = calls.filter((c) => {
 if (vaultFilter === "pstn" && (c.from_number.includes("Web") || c.from_number.includes("AI"))) return false;
 if (vaultFilter === "webcall" && !c.from_number.includes("Web")) return false;
 if (vaultFilter === "sarvam" && !c.from_number.includes("AI")) return false;
 if (!searchVault) return true;
 const term = searchVault.toLowerCase();
 return (
 c.to_number.toLowerCase().includes(term) ||
 (c.notes && c.notes.toLowerCase().includes(term)) ||
 (c.transcript && c.transcript.toLowerCase().includes(term)) ||
 (c.disposition_code && c.disposition_code.toLowerCase().includes(term))
 );
 });

 return (
    <div style={{ padding: "28px 32px", maxWidth: 1440, margin: "0 auto" }}>
 {/* Header Banner */}
      <div style={{
 background: "#183C49",
 borderRadius: 20,
 padding: "26px 32px",
 color: "#ffffff",
 marginBottom: 24,
 boxShadow: "0 10px 25px -5px rgba(15, 23, 42, 0.3)",
 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 16 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 6 }}>
              <span style={{ fontSize: 11, background: "rgba(56, 189, 248, 0.2)", color: "#38bdf8", padding: "4px 12px", borderRadius: 999, fontWeight: 700, border: "1px solid rgba(56, 189, 248, 0.3)" }}>
 ALL-IN-ONE VOICE OS
              </span>
              <span style={{ fontSize: 11, background: "rgba(34, 197, 94, 0.2)", color: "#4ade80", padding: "4px 12px", borderRadius: 999, fontWeight: 700, border: "1px solid rgba(34, 197, 94, 0.3)" }}>
 SARVAM AI INDIC AGENTS • WEBRTC • PSTN
              </span>
 {selectedLeadId && leadContext && (
                <span style={{ fontSize: 11, background: "rgba(129, 140, 248, 0.25)", color: "#c7d2fe", padding: "4px 12px", borderRadius: 999, fontWeight: 700, border: "1px solid rgba(129, 140, 248, 0.4)" }}>
 Active Lead: {leadContext.company_name}
                </span>
 )}
            </div>
            <h1 style={{ fontSize: 26, fontWeight: 800, margin: 0, letterSpacing: "-0.02em" }}>
 Voice Calling, WebCalling &amp; Sarvam AI Agent Studio
            </h1>
            <p style={{ margin: "6px 0 0", color: "#cbd5e1", fontSize: 14, maxWidth: 880 }}>
 Review call history, log calls made outside the app, and open the browser conversation demo. A live call to a phone number requires a carrier.
            </p>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
 {selectedLeadId && (
              <Link
 href={`/leads/${selectedLeadId}`}
 style={{
 background: "rgba(255, 255, 255, 0.15)",
 color: "#ffffff",
 border: "1px solid rgba(255, 255, 255, 0.25)",
 padding: "10px 16px",
 borderRadius: 10,
 fontSize: 13,
 fontWeight: 600,
 textDecoration: "none",
 display: "flex",
 alignItems: "center",
 gap: 6,
 }}
 >
 View Lead 360
              </Link>
 )}
            <Link
 href="/settings/integrations"
 style={{
 background: "rgba(255, 255, 255, 0.1)",
 color: "#f8fafc",
 border: "1px solid rgba(255, 255, 255, 0.2)",
 padding: "10px 16px",
 borderRadius: 10,
 fontSize: 13,
 fontWeight: 600,
 textDecoration: "none",
 display: "flex",
 alignItems: "center",
 gap: 6,
 }}
 >
 Integrations Vault
            </Link>
          </div>
        </div>

 {/* Integration Status Strip */}
        <div style={{ marginTop: 20, paddingTop: 16, borderTop: "1px solid rgba(255, 255, 255, 0.1)", display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 12 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "#e2e8f0" }}>
            <span style={{ width: 8, height: 8, borderRadius: "50%", background: "#22c55e" }} />
            <span><strong>Sarvam AI:</strong> 11 Indic Dialects &amp; Bulbul TTS</span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "#e2e8f0" }}>
            <span style={{ width: 8, height: 8, borderRadius: "50%", background: "#22c55e" }} />
            <span><strong>Central OS Sync:</strong> Meetings + Tasks + WhatsApp</span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "#e2e8f0" }}>
            <span style={{ width: 8, height: 8, borderRadius: "50%", background: "#38bdf8" }} />
            <span><strong>Browser demo:</strong> Text only</span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "#e2e8f0" }}>
            <span style={{ width: 8, height: 8, borderRadius: "50%", background: "#f59e0b" }} />
            <span><strong>Exotel / Twilio:</strong> Outbound SIP Virtual CID</span>
          </div>
        </div>
      </div>

 {/* Navigation Tabs */}
      <div style={{ display: "flex", gap: 8, borderBottom: "2px solid var(--ip-line)", marginBottom: 24 }}>
        <button
 onClick={() => setActiveTab("sarvam_agent")}
 style={{
 padding: "12px 20px",
 fontSize: 14,
 fontWeight: 700,
 border: "none",
 background: "none",
 cursor: "pointer",
 borderBottom: activeTab === "sarvam_agent" ? "3px solid #6366f1" : "3px solid transparent",
 color: activeTab === "sarvam_agent" ? "#6366f1" : "#64748b",
 display: "flex",
 alignItems: "center",
 gap: 8,
 }}
 >
          <span><UiIcon name="cpu" size={16} /></span> Sarvam AI Autonomous Voice Agents
        </button>

        <button
 onClick={() => setActiveTab("webcalling")}
 style={{
 padding: "12px 20px",
 fontSize: 14,
 fontWeight: 700,
 border: "none",
 background: "none",
 cursor: "pointer",
 borderBottom: activeTab === "webcalling" ? "3px solid #0284c7" : "3px solid transparent",
 color: activeTab === "webcalling" ? "#0284c7" : "#64748b",
 display: "flex",
 alignItems: "center",
 gap: 8,
 }}
 >
          <span><UiIcon name="globe" size={16} /></span> In-Browser WebCalling &amp; Links
        </button>

        <button
 onClick={() => setActiveTab("carrier_voice")}
 style={{
 padding: "12px 20px",
 fontSize: 14,
 fontWeight: 700,
 border: "none",
 background: "none",
 cursor: "pointer",
 borderBottom: activeTab === "carrier_voice" ? "3px solid #059669" : "3px solid transparent",
 color: activeTab === "carrier_voice" ? "#059669" : "#64748b",
 display: "flex",
 alignItems: "center",
 gap: 8,
 }}
 >
          <span><UiIcon name="phone" size={16} /></span> Carrier settings and call logs
        </button>

        <button
 onClick={() => setActiveTab("recordings_vault")}
 style={{
 padding: "12px 20px",
 fontSize: 14,
 fontWeight: 700,
 border: "none",
 background: "none",
 cursor: "pointer",
 borderBottom: activeTab === "recordings_vault" ? "3px solid #d97706" : "3px solid transparent",
 color: activeTab === "recordings_vault" ? "#d97706" : "#64748b",
 display: "flex",
 alignItems: "center",
 gap: 8,
 }}
 >
          <span><UiIcon name="clipboard" size={16} /></span> Call Analytics &amp; Recordings Vault ({calls.length})
        </button>
      </div>

 {/* TAB 1: Sarvam AI Voice Agent Calling */}
 {activeTab === "sarvam_agent" && (
        <div>
 {/* Top Lead 360 Selector Bar */}
          <div style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 16,
 padding: "16px 20px",
 marginBottom: 20,
 boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
 display: "flex",
 alignItems: "center",
 justifyContent: "space-between",
 flexWrap: "wrap",
 gap: 12,
 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12, flex: 1, minWidth: 280 }}>
              <span style={{ fontSize: 20 }}><UiIcon name="target" size={16} /></span>
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.05em" }}>
 Contextual Calling Target — Select CRM Lead
                </div>
                <select
 value={selectedLeadId}
 onChange={(e) => handleSelectLead(e.target.value)}
 style={{
 width: "100%",
 padding: "8px 12px",
 borderRadius: 8,
 border: "1px solid var(--ip-line-strong)",
 fontSize: 13,
 fontWeight: 700,
 color: "var(--ip-ink)",
 background: "var(--ip-paper)",
 marginTop: 4,
 }}
 >
                  <option value="">-- Choose a Lead from CRM (Auto-Calibrate Language &amp; Context) --</option>
 {crmLeads.map((lead) => (
                    <option key={lead.id} value={lead.id}>
 {lead.company_name} {lead.location ? `(${lead.location})` : ""} {lead.industry ? `• ${lead.industry}` : ""}
                    </option>
 ))}
                </select>
              </div>
            </div>

 {loadingContext && (
              <span style={{ fontSize: 12, color: "var(--ip-primary)", fontWeight: 600 }}>
 <UiIcon name="clock" size={12} /> Resolving Lead 360 intelligence &amp; dialect...
              </span>
 )}

 {crmLeads.length > 0 && (
              <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                <span style={{ fontSize: 11, color: "var(--ip-faint)", fontWeight: 600 }}>Quick Pick:</span>
 {crmLeads.slice(0, 3).map((l) => (
                  <button
 key={l.id}
 onClick={() => handleSelectLead(l.id)}
 style={{
 border: selectedLeadId === l.id ? "1px solid #6366f1" : "1px solid #e2e8f0",
 background: selectedLeadId === l.id ? "#eef2ff" : "#f1f5f9",
 color: selectedLeadId === l.id ? "#4f46e5" : "#334155",
 borderRadius: 6,
 padding: "4px 10px",
 fontSize: 11,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 {l.company_name.split(" ")[0]}
                  </button>
 ))}
              </div>
 )}
          </div>

 {/* Lead 360 AI Intelligence Dossier Card */}
 {leadContext && (
            <div style={{
 background: "linear-gradient(135deg, var(--ip-paper) 0%, var(--ip-primary-soft) 100%)",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 16,
 padding: "16px 20px",
 marginBottom: 20,
 boxShadow: "0 2px 4px rgba(99, 102, 241, 0.08)",
 }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 10, marginBottom: 10 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span style={{ fontSize: 18 }}><UiIcon name="spark" size={16} /></span>
                  <span style={{ fontWeight: 800, fontSize: 14, color: "#1e1b4b" }}>
 Lead 360 Intelligence Dossier — {leadContext.company_name}
                  </span>
                  <span style={{ fontSize: 11, background: "var(--ip-primary)", color: "var(--ip-on-primary)", padding: "2px 8px", borderRadius: 999, fontWeight: 700 }}>
 Calibrated: {leadContext.language_name}
                  </span>
                </div>
                <Link
 href={`/leads/${leadContext.lead_id}`}
 style={{ fontSize: 12, color: "var(--ip-primary)", fontWeight: 700, textDecoration: "none" }}
 >
 Open Full Lead Profile →
                </Link>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 12, fontSize: 12 }}>
                <div style={{ background: "var(--ip-surface)", padding: "8px 12px", borderRadius: 8, border: "1px solid #e0e7ff" }}>
                  <div style={{ color: "var(--ip-muted)", fontWeight: 600 }}>Decision Maker</div>
                  <div style={{ fontWeight: 700, color: "var(--ip-ink)", marginTop: 2 }}>
 {leadContext.contact_name} ({leadContext.contact_title})
                  </div>
                </div>

                <div style={{ background: "var(--ip-surface)", padding: "8px 12px", borderRadius: 8, border: "1px solid #e0e7ff" }}>
                  <div style={{ color: "var(--ip-muted)", fontWeight: 600 }}>Location &amp; Indic Mapping</div>
                  <div style={{ fontWeight: 700, color: "var(--ip-ink)", marginTop: 2 }}>
 {leadContext.location} <UiIcon name="arrowRight" size={12} /> <strong>{leadContext.language_name}</strong>
                  </div>
                </div>

 {leadContext.has_overdue_invoice && (
                  <div style={{ background: "var(--ip-error-soft)", padding: "8px 12px", borderRadius: 8, border: "1px solid var(--ip-error-soft)" }}>
                    <div style={{ color: "var(--ip-error)", fontWeight: 700 }}> Overdue Invoice Detected</div>
                    <div style={{ color: "#7f1d1d", fontWeight: 600, marginTop: 2 }}>
 Invoice #{leadContext.overdue_invoice_number} • Accounts Settlement Persona Active
                    </div>
                  </div>
 )}

 {leadContext.has_active_deal && (
                  <div style={{ background: "var(--ip-success-soft)", padding: "8px 12px", borderRadius: 8, border: "1px solid var(--ip-success-soft)" }}>
                    <div style={{ color: "var(--ip-success)", fontWeight: 700 }}> Active Deal in Pipeline</div>
                    <div style={{ color: "#14532d", fontWeight: 600, marginTop: 2 }}>
 {leadContext.deal_name} • Enterprise Briefing Persona Active
                    </div>
                  </div>
 )}
              </div>
            </div>
 )}

 {/* Central OS Auto-Sync Success Report Banner */}
 {syncSuccessResult && (
            <div style={{
 background: "var(--ip-success-soft)",
 border: "2px solid #10b981",
 borderRadius: 16,
 padding: "20px 24px",
 marginBottom: 24,
 boxShadow: "0 4px 12px rgba(16, 185, 129, 0.15)",
 }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <span style={{ fontSize: 24 }}><UiIcon name="bolt" size={16} /></span>
                  <div>
                    <h3 style={{ margin: 0, fontSize: 16, fontWeight: 800, color: "var(--ip-success)" }}>
 Central OS Auto-Sync Completed Successfully!
                    </h3>
                    <p style={{ margin: "2px 0 0", fontSize: 12, color: "var(--ip-success)" }}>
 Outcome: <strong>{syncSuccessResult.disposition_label}</strong> • Sentiment: <strong>{syncSuccessResult.sentiment.toUpperCase()}</strong> • Duration: {formatTimer(syncSuccessResult.duration_seconds)}
                    </p>
                  </div>
                </div>
                <button
 onClick={() => setSyncSuccessResult(null)}
 style={{ background: "none", border: "none", cursor: "pointer", fontSize: 18, color: "var(--ip-success)" }}
 >
 ✕
                </button>
              </div>

              <div style={{ background: "var(--ip-surface)", padding: 12, borderRadius: 10, border: "1px solid var(--ip-success-soft)", marginBottom: 12, fontSize: 13, color: "#064e3b" }}>
                <strong> AI Executive Summary:</strong> {syncSuccessResult.ai_summary}
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                <div style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-success)", textTransform: "uppercase" }}>
 Automations Executed Across Central OS:
                </div>
 {syncSuccessResult.actions_triggered?.map((act: string, idx: number) => (
                  <div key={idx} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "var(--ip-success)" }}>
                    <span style={{ color: "#10b981", fontWeight: 800 }}>✓</span>
                    <span>{act}</span>
                  </div>
 ))}
              </div>
            </div>
 )}

          <div style={{ display: "grid", gridTemplateColumns: "1.2fr 0.8fr", gap: 24 }}>
 {/* Left Column: Outbound AI Dispatcher & Interactive Simulator */}
            <div>
 {/* Dispatch Form Card */}
              <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 24, marginBottom: 24, boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
                  <div>
                    <h2 style={{ fontSize: 18, fontWeight: 800, margin: 0, color: "var(--ip-ink)" }}>
 Sarvam AI Autonomous Voice Agent
                    </h2>
                    <p style={{ margin: "4px 0 0", color: "var(--ip-muted)", fontSize: 13 }}>
 Outbound conversational AI calling with native Indian accents, regional dialects, and real-time Central OS qualification.
                    </p>
                  </div>
                  <span style={{ fontSize: 11, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", padding: "4px 10px", borderRadius: 999, fontWeight: 700, border: "1px solid var(--ip-line-strong)" }}>
 11 Indic Languages
                  </span>
                </div>

                <form onSubmit={handleLaunchSarvamAgent}>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14, marginBottom: 14 }}>
                    <div>
                      <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>
 INDIAN LANGUAGE &amp; DIALECT
                      </label>
                      <select
 value={selectedLang}
 onChange={(e) => setSelectedLang(e.target.value)}
 style={{ width: "100%", padding: "10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13, fontWeight: 600 }}
 >
 {sarvamLanguages.map((l) => (
                          <option key={l.code} value={l.code}>{l.name}</option>
 ))}
                      </select>
                    </div>

                    <div>
                      <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>
 B2B AGENT PERSONA
                      </label>
                      <select
 value={selectedPersona}
 onChange={(e) => setSelectedPersona(e.target.value)}
 style={{ width: "100%", padding: "10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13, fontWeight: 600 }}
 >
 {sarvamPersonas.length > 0 ? (
 sarvamPersonas.map((p) => (
                            <option key={p.id} value={p.name}>
 {p.name} ({p.tone})
                            </option>
 ))
 ) : (
                          <>
                            <option value="Priya (Senior Fleet Solutions Specialist)">Priya (Warm &amp; Consultative - SME Advisory)</option>
                            <option value="Arjun (Enterprise Fleet Telematics Specialist)">Arjun (Executive Director - Enterprise Briefing)</option>
                            <option value="Vikram (Urgent AIS-140 Compliance Officer)">Vikram (Urgent Compliance &amp; Subsidy Specialist)</option>
                            <option value="Kavita (Accounts & Commercial Settlement)">Kavita (Accounts &amp; Commercial Settlement)</option>
                            <option value="Ananya (Customer Retention & CPQ Specialist)">Ananya (Renewal &amp; Support Specialist)</option>
                          </>
 )}
                      </select>
                    </div>
                  </div>

                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14, marginBottom: 14 }}>
                    <div>
                      <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>
 DESTINATION PHONE NUMBER
                      </label>
                      <input
 type="text"
 value={agentPhone}
 onChange={(e) => setAgentPhone(e.target.value)}
 placeholder="+91-98450-XXXXX"
 required
 style={{ width: "100%", padding: "10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13, fontFamily: "monospace", fontWeight: 600 }}
                      />
                    </div>

                    <div>
                      <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>
 LEAD &amp; COMPANY NAME
                      </label>
                      <div style={{ display: "flex", gap: 6 }}>
                        <input
 type="text"
 value={agentLeadName}
 onChange={(e) => setAgentLeadName(e.target.value)}
 placeholder="Contact Name"
 style={{ width: "50%", padding: "10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                        />
                        <input
 type="text"
 value={agentCompanyName}
 onChange={(e) => setAgentCompanyName(e.target.value)}
 placeholder="Company Name"
 style={{ width: "50%", padding: "10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                        />
                      </div>
                    </div>
                  </div>

                  <div style={{ marginBottom: 16 }}>
                    <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>
 AUTONOMOUS CALL OBJECTIVE &amp; PROMPT
                    </label>
                    <textarea
 rows={2}
 value={agentObjective}
 onChange={(e) => setAgentObjective(e.target.value)}
 style={{ width: "100%", padding: "10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                    />
                  </div>

                  <div style={{ display: "flex", gap: 12 }}>
                    <button
 type="submit"
 disabled={agentLaunching}
 style={{
 flex: 1,
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 borderRadius: 10,
 padding: "12px 20px",
 fontWeight: 700,
 fontSize: 14,
 cursor: "pointer",
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 gap: 8,
 }}
 >
 {agentLaunching ? "Dispatching AI Call..." : " Launch Autonomous AI Voice Call"}
                    </button>

                    <button
 type="button"
 onClick={handleBatchCampaign}
 disabled={batchLaunching}
 style={{
 background: "var(--ip-surface-2)",
 color: "var(--ip-ink)",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 10,
 padding: "12px 18px",
 fontWeight: 700,
 fontSize: 13,
 cursor: "pointer",
 }}
 >
 {batchLaunching ? "Calling Leads..." : " 1-Click Batch Campaign"}
                    </button>
                  </div>
                </form>

 {/* Agent Launch Result Banner */}
 {agentResult && (
                  <div style={{ marginTop: 16, padding: 14, background: "var(--ip-success-soft)", border: "1px solid #6ee7b7", borderRadius: 10, color: "var(--ip-success)", fontSize: 13 }}>
                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                      <div style={{ fontWeight: 700 }}>✓ Voice Agent Call Dispatched Successfully!</div>
 {agentResult.audio_base64 && (
                        <button
 onClick={() => playSpeechAudio(agentResult.initial_greeting, agentResult.audio_base64)}
 style={{
 background: "#059669",
 color: "#fff",
 border: "none",
 borderRadius: 6,
 padding: "4px 8px",
 fontSize: 11,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 Hear Audio
                        </button>
 )}
                    </div>
                    <div style={{ marginTop: 2 }}>Call ID: <code>{agentResult.call_id}</code> • Language: <strong>{agentResult.language_name}</strong></div>
                    <div style={{ marginTop: 4, fontStyle: "italic", color: "var(--ip-success)" }}>
 &ldquo;{agentResult.initial_greeting}&rdquo;
                    </div>
                  </div>
 )}

 {batchResult && (
                  <div style={{ marginTop: 16, padding: 14, background: "var(--ip-success-soft)", border: "1px solid #86efac", borderRadius: 10, color: "var(--ip-success)", fontSize: 13 }}>
                    <div style={{ fontWeight: 700, marginBottom: 2 }}> Batch Campaign Completed!</div>
                    <div>Dispatched: <strong>{batchResult.dispatched_count}</strong> calls • Success: <strong>{batchResult.success_count}</strong> • Persona: {batchResult.agent_persona}</div>
                  </div>
 )}
              </div>

 {/* Interactive Voice Simulator Card */}
              <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 24, marginBottom: 24, boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
                  <div>
                    <h3 style={{ fontSize: 16, fontWeight: 800, margin: 0, color: "var(--ip-ink)" }}>
 Multi-Turn AI Speech Simulator
                    </h3>
                    <p style={{ margin: "4px 0 0", color: "var(--ip-muted)", fontSize: 12 }}>
 Test simulated voice conversations with Sarvam AI natural turn-taking before dispatching live calls.
                    </p>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <select
 value={voiceSpeed}
 onChange={(e) => setVoiceSpeed(e.target.value)}
 style={{ fontSize: 11, padding: "3px 6px", borderRadius: 6, border: "1px solid var(--ip-line-strong)" }}
 >
                      <option value="0.9">0.9x Speed</option>
                      <option value="1.0">1.0x Speed</option>
                      <option value="1.15">1.15x Speed</option>
                    </select>
                    <span style={{ fontSize: 11, background: "var(--ip-paper)", color: "var(--ip-muted)", padding: "4px 8px", borderRadius: 6, border: "1px solid var(--ip-line)" }}>
 {selectedPersona.split(" ")[0]}
                    </span>
                  </div>
                </div>

 {/* Chat Turn History */}
                <div style={{ background: "var(--ip-paper)", borderRadius: 12, padding: 16, minHeight: 220, maxHeight: 300, overflowY: "auto", border: "1px solid var(--ip-line)", marginBottom: 14 }}>
 {simTurns.map((turn, idx) => (
                    <div
 key={idx}
 style={{
 marginBottom: 12,
 display: "flex",
 flexDirection: "column",
 alignItems: turn.speaker === "user" ? "flex-end" : "flex-start",
 }}
 >
                      <div style={{ display: "flex", alignItems: "center", gap: 6, maxWidth: "85%" }}>
 {turn.speaker === "agent" && (
                          <button
 onClick={() => playSpeechAudio(turn.text, turn.audio_base64)}
 title="Listen to synthesized audio"
 style={{
 background: "var(--ip-surface-2)",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: "50%",
 width: 28,
 height: 28,
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 cursor: "pointer",
 fontSize: 12,
 flexShrink: 0,
 }}
 >
                            <UiIcon name="play" size={12} />
                          </button>
 )}
                        <div
 style={{
 padding: "10px 14px",
 borderRadius: 14,
 background: turn.speaker === "user" ? "#4f46e5" : "#ffffff",
 color: turn.speaker === "user" ? "#ffffff" : "#0f172a",
 boxShadow: "0 1px 2px rgba(0,0,0,0.05)",
 border: turn.speaker === "user" ? "none" : "1px solid #e2e8f0",
 fontSize: 13,
 lineHeight: 1.5,
 }}
 >
 {turn.text}
                        </div>
                      </div>
 {turn.intent && (
                        <span style={{ fontSize: 10, color: "var(--ip-muted)", marginTop: 3, fontWeight: 600 }}>
 Intent: {turn.intent} • Confidence: {Math.round((turn.confidence || 0.96) * 100)}%
                        </span>
 )}
                    </div>
 ))}
 {simLoading && (
                    <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "var(--ip-primary)", fontStyle: "italic" }}>
                      <span>Generating Sarvam Indic voice synthesis...</span>
                    </div>
 )}
                </div>

 {/* Simulator Input Form */}
                <form onSubmit={handleSimulateTurn} style={{ display: "flex", gap: 8 }}>
                  <input
 type="text"
 value={simInput}
 onChange={(e) => setSimInput(e.target.value)}
 placeholder="Type what customer says (e.g. 'Price kitna hai?', 'Kal 3 baje demo karo')..."
 style={{ flex: 1, padding: "10px 14px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                  />
                  <button
 type="submit"
 disabled={simLoading}
 style={{
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 borderRadius: 8,
 padding: "0 20px",
 fontWeight: 700,
 fontSize: 13,
 cursor: "pointer",
 }}
 >
 Send Speech
                  </button>
                </form>
              </div>

 {/* Complete Call & Auto-Sync with Central OS Card */}
              <div style={{
 background: "linear-gradient(135deg, #1e1b4b 0%, #0f172a 100%)",
 borderRadius: 16,
 padding: 24,
 color: "#ffffff",
 boxShadow: "0 4px 15px rgba(30, 27, 75, 0.4)",
 }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14 }}>
                  <div>
                    <h3 style={{ fontSize: 16, fontWeight: 800, margin: 0, color: "#ffffff" }}>
 Conclude Call &amp; Auto-Sync with Central OS
                    </h3>
                    <p style={{ margin: "2px 0 0", color: "var(--ip-faint)", fontSize: 12 }}>
 One click updates the Lead lifecycle stage, books a Calendar meeting, adds a Kanban task, and triggers Meta Cloud WhatsApp.
                    </p>
                  </div>
                  <span style={{ fontSize: 11, background: "rgba(34, 197, 94, 0.2)", color: "#4ade80", padding: "4px 10px", borderRadius: 999, fontWeight: 700, border: "1px solid rgba(34, 197, 94, 0.3)" }}>
 Multi-Channel OS Sync
                  </span>
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "1.4fr 0.6fr", gap: 14, marginBottom: 14 }}>
                  <div>
                    <label style={{ display: "block", fontSize: 11, fontWeight: 700, color: "#cbd5e1", marginBottom: 4 }}>
 SELECT CALL OUTCOME (DISPOSITION)
                    </label>
                    <select
 value={syncDisposition}
 onChange={(e) => setSyncDisposition(e.target.value)}
 style={{ width: "100%", padding: "10px", borderRadius: 8, border: "1px solid #475569", fontSize: 13, fontWeight: 700, background: "#0f172a", color: "#ffffff" }}
 >
 {sarvamDispositions.length > 0 ? (
 sarvamDispositions.map((d) => (
                          <option key={d.code} value={d.code}>{d.label}</option>
 ))
 ) : (
                        <>
                          <option value="connected_interested">Connected - Interested &amp; Qualified (Advance Stage + Meeting + Task)</option>
                          <option value="meeting_requested">Meeting Requested (Auto-Book Google Meet / Teams)</option>
                          <option value="quote_requested">Quote Requested (Auto-Send WhatsApp Deal Room)</option>
                          <option value="callback_requested">Callback Requested (Schedule 24h Task)</option>
                          <option value="not_interested">Not Interested Currently (Update Stage to Unqualified)</option>
                        </>
 )}
                    </select>
                  </div>

                  <div>
                    <label style={{ display: "block", fontSize: 11, fontWeight: 700, color: "#cbd5e1", marginBottom: 4 }}>
 CALL DURATION (SEC)
                    </label>
                    <input
 type="number"
 min={10}
 max={3600}
 value={syncDuration}
 onChange={(e) => setSyncDuration(parseInt(e.target.value) || 60)}
 style={{ width: "100%", padding: "10px", borderRadius: 8, border: "1px solid #475569", fontSize: 13, fontWeight: 700, background: "#0f172a", color: "#ffffff" }}
                    />
                  </div>
                </div>

                <div style={{ display: "flex", gap: 16, marginBottom: 16, flexWrap: "wrap" }}>
                  <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "#e2e8f0", cursor: "pointer" }}>
                    <input
 type="checkbox"
 checked={syncAutoCrm}
 onChange={(e) => setSyncAutoCrm(e.target.checked)}
 style={{ accentColor: "#6366f1" }}
                    />
                    <span>Auto-Schedule Calendar Meeting &amp; CRM Action Task</span>
                  </label>

                  <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "#e2e8f0", cursor: "pointer" }}>
                    <input
 type="checkbox"
 checked={syncAutoWhatsapp}
 onChange={(e) => setSyncAutoWhatsapp(e.target.checked)}
 style={{ accentColor: "#22c55e" }}
                    />
                    <span>Auto-Send Meta Cloud WhatsApp Deal Room Link</span>
                  </label>
                </div>

                <button
 type="button"
 onClick={handleCompleteSarvamCall}
 disabled={syncingCall}
 style={{
 width: "100%",
 background: "linear-gradient(135deg, #10b981 0%, #059669 100%)",
 color: "#ffffff",
 border: "none",
 borderRadius: 10,
 padding: "12px 20px",
 fontWeight: 800,
 fontSize: 14,
 cursor: "pointer",
 boxShadow: "0 4px 12px rgba(16, 185, 129, 0.3)",
 }}
 >
 {syncingCall ? "Synchronizing with InsightPilots central..." : "Complete call & sync to central OS"}
                </button>
              </div>
            </div>

 {/* Right Column: Indic Language Matrix & Quick Prompts */}
            <div>
              <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 20, marginBottom: 20, boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
                  <h3 style={{ fontSize: 15, fontWeight: 800, margin: 0, color: "var(--ip-ink)" }}>
 Supported Indic Languages ({sarvamLanguages.length})
                  </h3>
                  <span style={{ fontSize: 11, color: "var(--ip-muted)" }}>Sarvam AI Bulbul</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 360, overflowY: "auto" }}>
 {sarvamLanguages.map((lang) => (
                    <div
 key={lang.code}
 onClick={() => setSelectedLang(lang.code)}
 style={{
 padding: "8px 12px",
 borderRadius: 8,
 border: selectedLang === lang.code ? "2px solid #6366f1" : "1px solid #e2e8f0",
 background: selectedLang === lang.code ? "#eef2ff" : "#f8fafc",
 display: "flex",
 alignItems: "center",
 justifyContent: "space-between",
 cursor: "pointer",
 }}
 >
                      <div>
                        <span style={{ fontWeight: 700, fontSize: 13, color: "var(--ip-ink)" }}>{lang.name}</span>
                        <span style={{ fontSize: 11, color: "var(--ip-muted)", marginLeft: 8 }}>({lang.code})</span>
 {lang.default_voice && (
                          <span style={{ fontSize: 10, color: "var(--ip-primary)", marginLeft: 6, background: "rgba(79, 70, 229, 0.1)", padding: "1px 5px", borderRadius: 4 }}>
 Voice: {lang.default_voice}
                          </span>
 )}
                      </div>
 {selectedLang === lang.code && (
                        <span style={{ fontSize: 12, color: "var(--ip-primary)", fontWeight: 800 }}>✓ Selected</span>
 )}
                    </div>
 ))}
                </div>
              </div>

              <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 20, boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
                <h3 style={{ fontSize: 15, fontWeight: 800, margin: "0 0 12px", color: "var(--ip-ink)" }}>
 Contextual Indic Prompts &amp; Personas
                </h3>
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  <button
 type="button"
 onClick={() => {
 setSelectedPersona("Vikram (Urgent AIS-140 Compliance Officer)");
 setAgentObjective("AIS-140 GPS Compliance certification & subsidized hardware installation package.");
 }}
 style={{ textAlign: "left", background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 8, padding: 10, fontSize: 12, cursor: "pointer", color: "var(--ip-ink)" }}
 >
                    <strong>GPS Compliance Pitch:</strong> Introduce AIS-140 certificate mandate and 15% fleet subsidy.
                  </button>
                  <button
 type="button"
 onClick={() => {
 setSelectedPersona("Kavita (Accounts & Commercial Settlement)");
 setAgentObjective("Courteous follow-up regarding commercial invoice settlement and immediate UPI/NEFT link.");
 }}
 style={{ textAlign: "left", background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 8, padding: 10, fontSize: 12, cursor: "pointer", color: "var(--ip-ink)" }}
 >
                    <strong>Accounts Settlement:</strong> Polite settlement reminder with WhatsApp UPI payment room.
                  </button>
                  <button
 type="button"
 onClick={() => {
 setSelectedPersona("Arjun (Enterprise Fleet Telematics Specialist)");
 setAgentObjective("Executive briefing on fleet telematics, fuel theft monitoring, and automated GST e-way bills.");
 }}
 style={{ textAlign: "left", background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 8, padding: 10, fontSize: 12, cursor: "pointer", color: "var(--ip-ink)" }}
 >
                    <strong>Enterprise Director Briefing:</strong> Schedule 15-min solutions architecture call.
                  </button>
                  <button
 type="button"
 onClick={() => {
 setSelectedPersona("Ananya (Customer Retention & CPQ Specialist)");
 setAgentObjective("90-Day Enterprise Contract Renewal and proactive CPQ proposal review.");
 }}
 style={{ textAlign: "left", background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 8, padding: 10, fontSize: 12, cursor: "pointer", color: "var(--ip-ink)" }}
 >
                    <strong>Contract Renewal Pitch:</strong> Confirm active vehicles and lock multi-year savings.
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
 )}

 {/* TAB 2: In-Browser WebCalling & Click-to-Call Links */}
 {activeTab === "webcalling" && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 24 }}>
 {/* Left Column: Softphone Console */}
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 24, boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
              <div>
                <h2 style={{ fontSize: 18, fontWeight: 800, margin: 0, color: "var(--ip-ink)" }}>
 Manual call logging
                </h2>
                <p style={{ margin: "4px 0 0", color: "var(--ip-muted)", fontSize: 13 }}>
 Record the details of a call made outside InsightPilots.
                </p>
              </div>
              <span style={{ fontSize: 11, background: "var(--ip-success-soft)", color: "#059669", padding: "4px 10px", borderRadius: 999, fontWeight: 700, border: "1px solid var(--ip-success-soft)" }}>
 <UiIcon name="radio" size={10} /> Call log
              </span>
            </div>

 {/* Active Call Canvas */}
            <div style={{
 background: activeCall ? "linear-gradient(135deg, #090d16 0%, #1e293b 100%)" : "#f8fafc",
 border: activeCall ? "2px solid #38bdf8" : "1px dashed #cbd5e1",
 borderRadius: 16,
 padding: "24px 20px",
 textAlign: "center",
 color: activeCall ? "#ffffff" : "#0f172a",
 marginBottom: 20,
 minHeight: 180,
 display: "flex",
 flexDirection: "column",
 alignItems: "center",
 justifyContent: "center",
 }}>
 {activeCall ? (
                <div style={{ width: "100%" }}>
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
                    <span style={{ fontSize: 12, background: "rgba(56, 189, 248, 0.2)", color: "#38bdf8", padding: "3px 10px", borderRadius: 999, fontWeight: 700 }}>
 LOGGING CALL
                    </span>
                    <span style={{ fontSize: 18, fontWeight: 800, fontFamily: "monospace", color: "#38bdf8" }}>
 <UiIcon name="timer" size={14} /> {formatTimer(callTimer)}
                    </span>
                  </div>

                  <div style={{ fontSize: 20, fontWeight: 800, color: "#ffffff", marginBottom: 4 }}>
 {activeCall.to_number}
                  </div>
                  <div style={{ display: "flex", justifyContent: "center", marginTop: 16 }}>
                    <button
 onClick={handleHangup}
 style={{
 background: "#ef4444",
 color: "#fff",
 border: "none",
 borderRadius: 10,
 padding: "8px 20px",
 fontWeight: 700,
 fontSize: 13,
 cursor: "pointer",
 }}
 >
 Finish log
                    </button>
                  </div>
                </div>
 ) : (
                <div>
                  <div style={{ fontSize: 36, marginBottom: 8 }}><UiIcon name="mic" size={16} /></div>
                  <div style={{ fontWeight: 700, fontSize: 15, color: "var(--ip-ink)" }}>Ready to log a call</div>
                  <div style={{ fontSize: 13, color: "var(--ip-muted)", marginTop: 4 }}>
 Enter the number or select a lead before logging the call.
                  </div>
                </div>
 )}
            </div>

 {/* Quick Dial Form */}
 {!activeCall && (
              <div>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 6 }}>
 PHONE NUMBER
                </label>
                <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
                  <input
 type="text"
 value={phoneNumber}
 onChange={(e) => setPhoneNumber(e.target.value)}
 placeholder="+91-98450-XXXXX"
 style={{
 flex: 1,
 padding: "12px 14px",
 borderRadius: 10,
 border: "1px solid var(--ip-line-strong)",
 fontSize: 15,
 fontFamily: "monospace",
 fontWeight: 600,
 }}
                  />
                  <button
 onClick={() => handleDial()}
 style={{
 background: "#0284c7",
 color: "#fff",
 border: "none",
 borderRadius: 10,
 padding: "0 24px",
 fontWeight: 700,
 fontSize: 14,
 cursor: "pointer",
 display: "flex",
 alignItems: "center",
 gap: 6,
 }}
 >
 Start call log
                  </button>
                </div>
              </div>
 )}

 {/* Quick-Dial CRM Leads */}
            <div>
              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 8, textTransform: "uppercase" }}>
 Log a call for a lead
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                 {crmLeads.length === 0 && (
                  <div style={{ padding: "14px", borderRadius: 10, border: "1px dashed var(--ip-line-strong)", color: "var(--ip-muted)", fontSize: 12.5 }}>
                    No CRM leads yet. Import or create a lead with a phone number to dial from here.
                  </div>
                )}
                {crmLeads.slice(0, 4).map((lead) => (
                  <div
 key={lead.id}
 style={{
 display: "flex",
 alignItems: "center",
 justifyContent: "space-between",
 padding: "10px 14px",
 background: "var(--ip-paper)",
 borderRadius: 10,
 border: "1px solid var(--ip-line)",
 }}
 >
                    <div>
                      <div style={{ fontWeight: 700, fontSize: 13, color: "var(--ip-ink)" }}>{lead.company_name}</div>
                      <div style={{ fontSize: 11, color: "var(--ip-muted)" }}>{lead.phone || "+91-98450-XXXXX"}</div>
                    </div>
                    <button
 onClick={() => handleDial(lead.phone || phoneNumber, lead.id)}
 style={{
 background: "#0284c7",
 color: "#fff",
 border: "none",
 borderRadius: 8,
 padding: "6px 12px",
 fontSize: 12,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 Log call
                    </button>
                  </div>
 ))}
              </div>
            </div>
          </div>

 {/* Right Column: WebCall Link Generator */}
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 24, boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
            <div style={{ marginBottom: 16 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
                <h2 style={{ fontSize: 18, fontWeight: 800, margin: 0, color: "var(--ip-ink)" }}>
 Browser conversation demo
                </h2>
                <span style={{ fontSize: 11, background: "#e0f2fe", color: "#0369a1", padding: "2px 8px", borderRadius: 6, fontWeight: 700 }}>
 Text preview
                </span>
              </div>
              <p style={{ margin: 0, color: "var(--ip-muted)", fontSize: 13 }}>
 Create a link to the browser text demo. Live browser audio and phone calls are separate services.
              </p>
            </div>

            <form onSubmit={handleCreateWebCallLink} style={{ background: "var(--ip-paper)", padding: 18, borderRadius: 12, border: "1px solid var(--ip-line)", marginBottom: 20 }}>
              <div style={{ marginBottom: 12 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>
 PROSPECT OR BUYER NAME
                </label>
                <input
 type="text"
 value={webCallRecipient}
 onChange={(e) => setWebCallRecipient(e.target.value)}
 placeholder="e.g. Ramesh Narayanan (Managing Director)"
 required
 style={{ width: "100%", padding: "9px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                />
              </div>

              <div style={{ marginBottom: 14 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 4 }}>
 CALL OBJECTIVE / PURPOSE
                </label>
                <input
 type="text"
 value={webCallPurpose}
 onChange={(e) => setWebCallPurpose(e.target.value)}
 placeholder="e.g. AIS-140 GPS Compliance Architecture Review"
 required
 style={{ width: "100%", padding: "9px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
                />
              </div>

              <button
 type="submit"
 disabled={webCallGenerating}
 style={{
 width: "100%",
 background: "#0284c7",
 color: "#fff",
 border: "none",
 borderRadius: 8,
 padding: "10px 16px",
 fontWeight: 700,
 fontSize: 13,
 cursor: "pointer",
 }}
 >
 {webCallGenerating ? "Generating WebCall Link..." : " Generate Click-to-Call Link"}
              </button>
            </form>

 {/* Generated Links List */}
            <div>
              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 10, textTransform: "uppercase" }}>
 Active WebCall Links ({webCallLinks.length})
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
 {webCallLinks.map((link) => (
                  <div
 key={link.call_id}
 style={{
 border: "1px solid var(--ip-line)",
 borderRadius: 12,
 padding: 14,
 background: "var(--ip-surface)",
 }}
 >
                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 4 }}>
                      <span style={{ fontWeight: 700, fontSize: 14, color: "var(--ip-ink)" }}>{link.recipient_name}</span>
                      <span style={{ fontSize: 11, background: "var(--ip-success-soft)", color: "#16a34a", padding: "2px 8px", borderRadius: 6, fontWeight: 700 }}>
 Active Link
                      </span>
                    </div>
                    <div style={{ fontSize: 12, color: "var(--ip-muted)", marginBottom: 10 }}>{link.purpose}</div>

                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <input
 type="text"
 readOnly
 value={typeof window !== "undefined" ? `${window.location.origin}${link.webcall_url}` : link.webcall_url}
 style={{ flex: 1, padding: "6px 10px", borderRadius: 6, border: "1px solid var(--ip-line)", fontSize: 11, background: "var(--ip-paper)", color: "var(--ip-muted)", fontFamily: "monospace" }}
                      />
                      <button
 onClick={() => handleCopyLink(link.webcall_url)}
 style={{
 background: copiedLink === link.webcall_url ? "#10b981" : "#f1f5f9",
 color: copiedLink === link.webcall_url ? "#fff" : "#0f172a",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 6,
 padding: "6px 12px",
 fontSize: 11,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 {copiedLink === link.webcall_url ? "✓ Copied" : " Copy"}
                      </button>
                      <a
 href={link.webcall_url}
 target="_blank"
 rel="noreferrer"
 style={{
 background: "#0284c7",
 color: "#fff",
 border: "none",
 borderRadius: 6,
 padding: "6px 12px",
 fontSize: 11,
 fontWeight: 700,
 textDecoration: "none",
 display: "inline-block",
 }}
 >
 Test Call
                      </a>
                    </div>
                  </div>
 ))}
              </div>
            </div>
          </div>
        </div>
 )}

 {/* TAB 3: Carrier Voice Calling (Twilio / Exotel / Plivo) */}
 {activeTab === "carrier_voice" && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 24 }}>
 {/* Dialpad Console */}
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 24, boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
              <div>
                <h2 style={{ fontSize: 18, fontWeight: 800, margin: 0, color: "var(--ip-ink)" }}>
 Carrier call log
                </h2>
                <p style={{ margin: "4px 0 0", color: "var(--ip-muted)", fontSize: 13 }}>
 Log a call made with your phone carrier. This dialpad saves the number for reference.
                </p>
              </div>

              <select
 value={carrierProvider}
 onChange={(e: any) => setCarrierProvider(e.target.value)}
 style={{ padding: "6px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12, fontWeight: 700 }}
 >
                <option value="exotel">Exotel (India Landline)</option>
                <option value="twilio">Twilio Global SIP</option>
                <option value="plivo">Plivo Voice API</option>
                <option value="mock">Sandbox Simulator</option>
              </select>
            </div>

 {/* Dial Number Input */}
            <div style={{ marginBottom: 16 }}>
              <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 6 }}>
 DESTINATION NUMBER
              </label>
              <input
 type="text"
 value={phoneNumber}
 onChange={(e) => setPhoneNumber(e.target.value)}
 placeholder="+91-98450-XXXXX"
 style={{
 width: "100%",
 padding: "14px 16px",
 borderRadius: 12,
 border: "2px solid #0284c7",
 fontSize: 20,
 fontFamily: "monospace",
 fontWeight: 700,
 textAlign: "center",
 letterSpacing: "1px",
 }}
              />
            </div>

 {/* Keypad Grid */}
            <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 10, maxWidth: 280, margin: "0 auto 20px" }}>
 {["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"].map((digit) => (
                <button
 key={digit}
 onClick={() => setPhoneNumber((prev) => prev + digit)}
 style={{
 height: 52,
 borderRadius: 12,
 border: "1px solid var(--ip-line)",
 background: "var(--ip-paper)",
 fontSize: 20,
 fontWeight: 700,
 color: "var(--ip-ink)",
 cursor: "pointer",
 boxShadow: "0 1px 2px rgba(0,0,0,0.05)",
 }}
 >
 {digit}
                </button>
 ))}
            </div>

 {/* Call Action Button */}
            <div style={{ textAlign: "center" }}>
 {activeCall ? (
                <button
 onClick={handleHangup}
 style={{
 width: "100%",
 maxWidth: 280,
 background: "#ef4444",
 color: "#fff",
 border: "none",
 borderRadius: 12,
 padding: "14px 24px",
 fontWeight: 800,
 fontSize: 16,
 cursor: "pointer",
 }}
 >
 End Call ({formatTimer(callTimer)})
                </button>
 ) : (
                <button
 onClick={() => handleDial()}
 style={{
 width: "100%",
 maxWidth: 280,
 background: "linear-gradient(135deg, #10b981 0%, #059669 100%)",
 color: "#fff",
 border: "none",
 borderRadius: 12,
 padding: "14px 24px",
 fontWeight: 800,
 fontSize: 16,
 cursor: "pointer",
 boxShadow: "0 8px 16px rgba(16, 185, 129, 0.3)",
 }}
 >
 Start call log
                </button>
 )}
            </div>
          </div>

 {/* Disposition & CRM Note Taker */}
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 24, boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
            <h3 style={{ fontSize: 16, fontWeight: 800, margin: "0 0 16px", color: "var(--ip-ink)" }}>
 Call Disposition &amp; CRM Notes
            </h3>

            <div style={{ marginBottom: 16 }}>
              <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 6 }}>
 CALL OUTCOME (DISPOSITION)
              </label>
              <select
 value={callDisposition}
 onChange={(e) => setCallDisposition(e.target.value)}
 style={{ width: "100%", padding: "10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13, fontWeight: 600 }}
 >
                <option value="connected_interested">Connected - Expressed Interest in Demo</option>
                <option value="meeting_requested">Meeting Requested / Briefing Booked</option>
                <option value="callback_requested">Requested Callback (Driving / Busy)</option>
                <option value="objection_handled">Objection Handled - Sent Catalog on WhatsApp</option>
                <option value="gatekeeper_transfer">Gatekeeper Transferred to Decision Maker</option>
                <option value="not_interested">Not Interested Currently</option>
                <option value="wrong_number">Wrong Number / Invalid Contact</option>
              </select>
            </div>

            <div style={{ marginBottom: 16 }}>
              <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 6 }}>
 CALL NOTES &amp; ACTION ITEMS
              </label>
              <textarea
 rows={4}
 value={callNotes}
 onChange={(e) => setCallNotes(e.target.value)}
 placeholder="Discussed fleet size, current telematics provider contract expiring next month, requested proposal..."
 style={{ width: "100%", padding: "10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 13 }}
              />
            </div>

            <div style={{ background: "var(--ip-paper)", padding: 14, borderRadius: 10, border: "1px solid var(--ip-line)", fontSize: 12, color: "var(--ip-muted)" }}>
 All call durations, recordings, and disposition tags automatically synchronize with the CRM Lead Activity Timeline.
            </div>
          </div>
        </div>
 )}

 {/* TAB 4: Call Analytics & Recordings Vault */}
 {activeTab === "recordings_vault" && (
        <div style={{ display: "grid", gridTemplateColumns: "1.2fr 0.8fr", gap: 24 }}>
 {/* Call Records Table */}
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 24, boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16, flexWrap: "wrap", gap: 10 }}>
              <div>
                <h2 style={{ fontSize: 18, fontWeight: 800, margin: 0, color: "var(--ip-ink)" }}>
 Call Vault &amp; Recordings
                </h2>
                <p style={{ margin: "2px 0 0", color: "var(--ip-muted)", fontSize: 12 }}>
 Review recorded call activity. Transcripts and recordings appear when a provider supplies them.
                </p>
              </div>

              <div style={{ display: "flex", gap: 8 }}>
                <input
 type="text"
 placeholder="Search calls, numbers, notes..."
 value={searchVault}
 onChange={(e) => setSearchVault(e.target.value)}
 style={{ padding: "6px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12, width: 200 }}
                />
                <select
 value={vaultFilter}
 onChange={(e: any) => setVaultFilter(e.target.value)}
 style={{ padding: "6px 10px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", fontSize: 12, fontWeight: 600 }}
 >
                  <option value="all">All Types</option>
                  <option value="pstn">Carrier PSTN</option>
                  <option value="webcall">WebCalling</option>
                  <option value="sarvam">Sarvam AI Agent</option>
                </select>
              </div>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
 {filteredCalls.map((call) => (
                <div
 key={call.id}
 onClick={() => setSelectedCall(call)}
 style={{
 padding: 14,
 borderRadius: 12,
 border: selectedCall?.id === call.id ? "2px solid #0284c7" : "1px solid #e2e8f0",
 background: selectedCall?.id === call.id ? "#f0f9ff" : "#ffffff",
 cursor: "pointer",
 transition: "all 0.15s ease",
 }}
 >
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 4 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <span style={{ fontSize: 16 }}>
 {call.from_number.includes("Web") ? "" : call.from_number.includes("AI") ? "" : ""}
                      </span>
                      <strong style={{ fontSize: 14, color: "var(--ip-ink)" }}>{call.to_number}</strong>
                    </div>
                    <span style={{
 fontSize: 11,
 fontWeight: 700,
 padding: "2px 8px",
 borderRadius: 6,
 background: call.sentiment === "positive" ? "#ecfdf5" : "#f1f5f9",
 color: call.sentiment === "positive" ? "#059669" : "#475569",
 }}>
 {call.disposition_code || call.status}
                    </span>
                  </div>

                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", fontSize: 12, color: "var(--ip-muted)" }}>
                    <span>Duration: <strong>{formatTimer(call.duration_seconds)}</strong></span>
                    <span>{new Date(call.created_at).toLocaleString()}</span>
                  </div>

 {call.notes && (
                    <div style={{ fontSize: 12, color: "var(--ip-muted)", marginTop: 6, fontStyle: "italic" }}>
 &ldquo;{call.notes}&rdquo;
                    </div>
 )}
                </div>
 ))}

 {filteredCalls.length === 0 && (
                <div style={{ textAlign: "center", padding: "32px 0", color: "var(--ip-faint)", fontSize: 13 }}>
 No call records found matching criteria.
                </div>
 )}
            </div>
          </div>

 {/* Selected Call Detail & Player */}
 {selectedCall ? (
            <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 24, boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
              <div style={{ borderBottom: "1px solid var(--ip-line)", paddingBottom: 16, marginBottom: 16 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
                  <span style={{ fontSize: 20 }}>
 {selectedCall.from_number.includes("Web") ? "" : selectedCall.from_number.includes("AI") ? "" : ""}
                  </span>
                  <h3 style={{ fontSize: 18, fontWeight: 800, margin: 0, color: "var(--ip-ink)" }}>
 {selectedCall.to_number}
                  </h3>
                </div>
                <div style={{ fontSize: 12, color: "var(--ip-muted)" }}>
 Call ID: <code>{selectedCall.id}</code> • Duration: {formatTimer(selectedCall.duration_seconds)}
                </div>
              </div>

 {/* Audio Player Card */}
              <div style={{ background: "var(--ip-paper)", padding: 16, borderRadius: 12, border: "1px solid var(--ip-line)", marginBottom: 16 }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 10 }}>
                  <span style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)" }}>AUDIO RECORDING</span>
                  <div style={{ display: "flex", gap: 6 }}>
 {[1, 1.5, 2].map((s) => (
                      <button
 key={s}
 onClick={() => setPlaybackSpeed(s)}
 style={{
 padding: "2px 8px",
 borderRadius: 4,
 fontSize: 10,
 fontWeight: 700,
 border: playbackSpeed === s ? "1px solid #0284c7" : "1px solid #cbd5e1",
 background: playbackSpeed === s ? "#e0f2fe" : "#ffffff",
 color: playbackSpeed === s ? "#0284c7" : "#475569",
 cursor: "pointer",
 }}
 >
 {s}x
                      </button>
 ))}
                  </div>
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <button
 onClick={() => setPlayingCallId(playingCallId === selectedCall.id ? null : selectedCall.id)}
 style={{
 width: 40,
 height: 40,
 borderRadius: "50%",
 background: "#0284c7",
 color: "#fff",
 border: "none",
 fontSize: 16,
 cursor: "pointer",
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 }}
 >
 {playingCallId === selectedCall.id ? <UiIcon name="pause" size={16} /> : <UiIcon name="play" size={16} />}
                  </button>
                  <div style={{ flex: 1, height: 6, background: "#e2e8f0", borderRadius: 3, overflow: "hidden" }}>
                    <div style={{ width: "100%", height: "100%", background: "#4f46e5", borderRadius: 3 }} />
                  </div>
                  <span style={{ fontSize: 11, fontFamily: "monospace", color: "var(--ip-muted)" }}>
 {playingCallId === selectedCall.id ? "01:24" : formatTimer(selectedCall.duration_seconds)}
                  </span>
                </div>
              </div>

 {/* AI Key Takeaway */}
 {selectedCall.ai_summary && (
                <div style={{ background: "var(--ip-success-soft)", border: "1px solid var(--ip-success-soft)", padding: 14, borderRadius: 10, marginBottom: 16 }}>
                  <div style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-success)", marginBottom: 2 }}>
 AI EXECUTIVE SUMMARY
                  </div>
                  <div style={{ fontSize: 13, color: "#14532d", lineHeight: 1.5 }}>
 {selectedCall.ai_summary}
                  </div>
                </div>
 )}

 {/* Speech Transcript */}
              <div>
                <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-muted)", marginBottom: 6 }}>
 SPEECH TRANSCRIPT
                </div>
                <div style={{ background: "var(--ip-paper)", padding: 14, borderRadius: 10, border: "1px solid var(--ip-line)", fontSize: 12, lineHeight: 1.6, maxHeight: 220, overflowY: "auto", whiteSpace: "pre-wrap", color: "var(--ip-ink)" }}>
 {selectedCall.transcript || "No transcript available for this call."}
                </div>
              </div>
            </div>
 ) : (
            <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 32, textAlign: "center", color: "var(--ip-faint)" }}>
 Select a call record from the left to view details, playback audio, and review the AI transcript.
            </div>
 )}
        </div>
 )}

      {/* WebRTC vs PSTN Rate Card & Contact Centre Status */}
      <div style={{ marginTop: 24, background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 20 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <h3 style={{ fontSize: 16, fontWeight: 700, margin: 0, color: "var(--ip-ink)" }}>WebRTC vs PSTN Rates &amp; Contact Centre Status</h3>
          <button
            type="button"
            onClick={async () => {
              const [rRes, cRes] = await Promise.all([
                fetch(`${API_BASE}/telephony/rates`, { headers, credentials: "include" }),
                fetch(`${API_BASE}/telephony/contact-centre/status`, { headers, credentials: "include" }),
              ]);
              if (rRes.ok) setRateCard(await rRes.json());
              if (cRes.ok) setCcStatus(await cRes.json());
            }}
            style={{ fontSize: 12, padding: "6px 12px", borderRadius: 8, border: "1px solid var(--ip-line-strong)", background: "var(--ip-paper)", fontWeight: 600, cursor: "pointer" }}
          >
            Load Rates &amp; Queue Health
          </button>
        </div>
        {(rateCard || ccStatus) ? (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 14, fontSize: 13 }}>
            {rateCard && (
              <div style={{ padding: 12, borderRadius: 10, background: "var(--ip-paper)", border: "1px solid var(--ip-line)" }}>
                <strong>Browser WebRTC: ₹{rateCard.webrtc_browser?.cost_per_minute_inr ?? 0}/min</strong>
                <div style={{ fontSize: 12, color: "var(--ip-muted)", marginBottom: 6 }}>{rateCard.webrtc_browser?.note}</div>
                <ul style={{ margin: 0, padding: "0 0 0 18px", fontSize: 12 }}>
                  {(rateCard.pstn_carrier_rates || []).map((r) => (
                    <li key={r.prefix}>{r.country} ({r.prefix}, {r.carrier}): ₹{r.rate_per_min_inr}/min</li>
                  ))}
                </ul>
              </div>
            )}
            {ccStatus && (
              <div style={{ padding: 12, borderRadius: 10, background: "var(--ip-paper)", border: "1px solid var(--ip-line)" }}>
                <div><strong>Business Hours:</strong> {ccStatus.business_hours_ist} ({ccStatus.within_business_hours ? "Open" : "After hours"})</div>
                <div style={{ marginTop: 4 }}><strong>Missed-Call Recovery Queue:</strong> {ccStatus.missed_count} calls</div>
                <div style={{ marginTop: 4 }}><strong>Positive Sentiment Quality:</strong> {ccStatus.positive_quality_pct}%</div>
              </div>
            )}
          </div>
        ) : (
          <p style={{ margin: 0, fontSize: 12.5, color: "var(--ip-muted)" }}>
            Browser WebRTC calling is strictly separated from billable PSTN carrier calling. Click above to inspect live rates and queue health.
          </p>
        )}
      </div>
    </div>
 );
}

export default function TelephonyPage() {
 return (
    <Suspense fallback={<div style={{ padding: 40, textAlign: "center", color: "var(--ip-muted)" }}>Loading Telephony Studio...</div>}>
      <TelephonyContent />
    </Suspense>
 );
}
