"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import UiIcon from "../../components/ui-icon";
import { getApiBase } from "../../lib/api-config";

type Milestone = {
 id: string;
 deal_room_id: string;
 title: string;
 description: string | null;
 owner_type: string;
 owner_name: string | null;
 due_date: string | null;
 is_completed: boolean;
 completed_at: string | null;
 sort_order: number;
};

type DealRoom = {
 id: string;
 organization_id: string;
 opportunity_id: string | null;
 lead_id: string;
 company_name: string;
 slug: string;
 title: string;
 target_go_live_date: string | null;
 status: string;
 e_signature_status: string;
 signer_name: string | null;
 signer_email: string | null;
 signed_at: string | null;
 contract_value_cents: number;
 currency: string;
 welcome_message: string | null;
 proposal_document_url: string | null;
 milestones: Milestone[];
 total_telemetry_events: number;
 pricing_dwell_seconds: number;
};

export default function DealRoomsPage() {
 const [rooms, setRooms] = useState<DealRoom[]>([]);
 const [loading, setLoading] = useState<boolean>(true);
 const [selectedRoom, setSelectedRoom] = useState<DealRoom | null>(null);
 const [copiedSlug, setCopiedSlug] = useState<string | null>(null);
 const [rzpCopiedRoom, setRzpCopiedRoom] = useState<string | null>(null);
 const [rzpLoading, setRzpLoading] = useState(false);

 const API = getApiBase();

 const loadData = async () => {
 try {
 const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
 const headers: Record<string, string> = { Accept: "application/json" };
 if (token) headers["Authorization"] = `Bearer ${token}`;

 const res = await fetch(`${API}/api/deal-rooms`, { headers, cache: "no-store" });
 if (res.ok) {
 const data = await res.json();
 setRooms(data);
 if (data.length > 0 && !selectedRoom) {
 setSelectedRoom(data[0]);
 }
 }
 } catch {
      // quiet fallback
 } finally {
 setLoading(false);
 }
 };

 useEffect(() => {
 loadData();
 }, []);

 const toggleMilestone = async (milestoneId: string, currentCompleted: boolean) => {
 try {
 const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
 const headers: Record<string, string> = {
        "Content-Type": "application/json",
 Accept: "application/json",
 };
 if (token) headers["Authorization"] = `Bearer ${token}`;

 await fetch(`${API}/api/deal-rooms/milestones/${milestoneId}`, {
 method: "PATCH",
 headers,
 body: JSON.stringify({ is_completed: !currentCompleted }),
 });
 loadData();
 } catch {
      // quiet fallback
 }
 };

 const copyPortalLink = (slug: string) => {
 const origin = typeof window !== "undefined" ? window.location.origin : "http://localhost:3000";
 const url = `${origin}/public/deal-room/${slug}`;
 if (typeof navigator !== "undefined" && navigator.clipboard) {
 navigator.clipboard.writeText(url);
 }
 setCopiedSlug(slug);
 setTimeout(() => setCopiedSlug(null), 3000);
 };

 const generateRazorpayDealLink = async (room: DealRoom) => {
 setRzpLoading(true);
 try {
 const token = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
 const h: Record<string, string> = {
        "Content-Type": "application/json",
 Accept: "application/json",
 };
 if (token) h["Authorization"] = `Bearer ${token}`;

 const res = await fetch(`${API}/commerce/razorpay/payment-link`, {
 method: "POST",
 headers: h,
 body: JSON.stringify({
 amount: room.contract_value_cents > 0 ? room.contract_value_cents / 100 : 25000,
 customer_name: room.company_name,
 customer_email: room.signer_email || "buyer@dealroom.com",
 description: `Contract Settlement: ${room.title}`,
 }),
 });

 if (res.ok) {
 const data = await res.json();
 if (typeof navigator !== "undefined" && navigator.clipboard) {
 navigator.clipboard.writeText(data.short_url);
 }
 setRzpCopiedRoom(room.id);
 setTimeout(() => setRzpCopiedRoom(null), 4000);
 } else {
 alert("Failed to generate Razorpay payment link");
 }
 } catch {
 alert("Error generating Razorpay payment link");
 } finally {
 setRzpLoading(false);
 }
 };

 const totalValue = rooms.reduce((acc, r) => acc + r.contract_value_cents, 0);
 const signedCount = rooms.filter((r) => r.e_signature_status === "signed").length;

 return (
    <main style={{ padding: "28px 36px", maxWidth: 1400, margin: "0 auto" }}>
 {/* Header */}
      <div style={{
 background: "#183C49",
 borderRadius: 16,
 padding: "28px 32px",
 color: "#ffffff",
 marginBottom: 24,
 boxShadow: "0 10px 25px -5px rgba(15, 23, 42, 0.25)",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 20,
 position: "relative",
 overflow: "hidden",
 }}>
        <div style={{ position: "relative", zIndex: 2, maxWidth: 820 }}>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "4px 12px", borderRadius: 999, background: "rgba(99, 102, 241, 0.2)", border: "1px solid rgba(199, 210, 254, 0.3)", color: "#c7d2fe", fontSize: 11.5, fontWeight: 700, marginBottom: 8, letterSpacing: "0.06em", textTransform: "uppercase" }}>
            <span className="anim-live-blink" style={{ width: 7, height: 7, borderRadius: "50%", background: "#6366f1" }} />
 Digital Sales Rooms &amp; Mutual Action Plans (MAPs)
          </div>
          <h1 style={{ margin: "0 0 8px 0", fontSize: 26, fontWeight: 800, color: "#ffffff", letterSpacing: "-0.02em" }}>
 Autonomous Deal Rooms &amp; Buyer Telemetry
          </h1>
          <p style={{ margin: 0, color: "#cbd5e1", fontSize: 14, lineHeight: 1.5 }}>
 Interactive collaborative workspaces for enterprise buyers and sellers. Mutual Action Plan (MAP) milestone tracking, real-time pricing dwell telemetry, and native legally binding e-Signatures.
          </p>
        </div>

        <div style={{ display: "flex", gap: 10, position: "relative", zIndex: 2 }}>
          <Link
 href="/crm"
 style={{ padding: "9px 16px", borderRadius: 8, border: "1px solid rgba(255, 255, 255, 0.2)", background: "rgba(255, 255, 255, 0.08)", color: "#ffffff", fontWeight: 650, fontSize: 13, textDecoration: "none", backdropFilter: "blur(8px)" }}
 >
 ← Back to CRM Pipeline
          </Link>
          <Link
 href="/commerce"
 style={{ padding: "9px 18px", borderRadius: 8, background: "var(--ip-primary)", color: "var(--ip-on-primary)", fontWeight: 750, fontSize: 13, textDecoration: "none", display: "inline-flex", alignItems: "center", gap: 6, boxShadow: "0 4px 12px rgba(79, 70, 229, 0.4)" }}
 >
 CPQ Quotes &amp; Pricing <UiIcon name="arrow" size={13} />
          </Link>
        </div>
      </div>

 {/* KPI Cards */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 14, marginBottom: 24 }}>
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
          <small style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>Active Deal Rooms</small>
          <div style={{ fontSize: 24, fontWeight: 800, color: "var(--ip-ink)", marginTop: 4 }}>{rooms.length}</div>
          <span style={{ fontSize: 12, color: "var(--ip-primary)", fontWeight: 600 }}>Proposal / Negotiation</span>
        </div>
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
          <small style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>Pipeline in Deal Rooms</small>
          <div style={{ fontSize: 24, fontWeight: 800, color: "var(--ip-ink)", marginTop: 4 }}>₹{(totalValue / 100).toLocaleString()}</div>
          <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>Contracted value</span>
        </div>
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
          <small style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>Signed Contracts</small>
          <div style={{ fontSize: 24, fontWeight: 800, color: "#059669", marginTop: 4 }}>{signedCount}</div>
          <span style={{ fontSize: 12, color: "#059669", fontWeight: 600 }}>e-Signatures verified</span>
        </div>
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
          <small style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>Buyer Dwell Telemetry</small>
          <div style={{ fontSize: 24, fontWeight: 800, color: "var(--ip-ink)", marginTop: 4 }}>
 {rooms[0]?.pricing_dwell_seconds ? `${rooms[0].pricing_dwell_seconds}s` : "--"}
          </div>
          <span style={{ fontSize: 12, color: "#059669" }}>Feeds into Engagement (E) score</span>
        </div>
      </div>

 {/* Main Dual-Panel View: Room List & Active MAP Workspace */}
      <div style={{ display: "grid", gridTemplateColumns: "minmax(320px, 1fr) minmax(450px, 1.6fr)", gap: 20 }}>
 {/* Left Column: Deal Rooms List */}
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <h2 style={{ margin: "0 0 6px 0", fontSize: 16, fontWeight: 700, color: "var(--ip-ink)" }}>Active Deal Rooms</h2>
 {loading ? (
            <div style={{ padding: 40, color: "var(--ip-muted)" }}>Loading deal rooms...</div>
 ) : rooms.map((r) => {
 const isSelected = selectedRoom?.id === r.id;
 return (
              <div
 key={r.id}
 onClick={() => setSelectedRoom(r)}
 style={{
 background: isSelected ? "#f5f3ff" : "#ffffff",
 border: isSelected ? "2px solid #6366f1" : "1px solid #eae6df",
 borderRadius: 12,
 padding: "16px 18px",
 cursor: "pointer",
 boxShadow: "0 1px 2px rgba(0,0,0,0.03)",
 transition: "all 0.15s ease",
 }}
 >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                  <strong style={{ fontSize: 15, color: "var(--ip-ink)" }}>{r.company_name}</strong>
                  <span
 style={{
 fontSize: 11,
 fontWeight: 700,
 padding: "2px 8px",
 borderRadius: 999,
 background: r.e_signature_status === "signed" ? "#ecfdf5" : "#fefce8",
 color: r.e_signature_status === "signed" ? "#047857" : "#a16207",
 border: `1px solid ${r.e_signature_status === "signed" ? "#a7f3d0" : "#fef08a"}`,
 }}
 >
 {r.e_signature_status === "signed" ? "Signed ✓" : "e-Sign Pending"}
                  </span>
                </div>
                <div style={{ fontSize: 13, color: "var(--ip-muted)", marginBottom: 8 }}>{r.title}</div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 12, color: "var(--ip-muted)" }}>
                  <span>Value: <strong style={{ color: "var(--ip-ink)" }}>₹{(r.contract_value_cents / 100).toLocaleString()}</strong></span>
                  <span>Target Go-Live: {r.target_go_live_date || "30 days"}</span>
                </div>
              </div>
 );
 })}
        </div>

 {/* Right Column: Selected Room Workspace */}
 {selectedRoom ? (
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 14, padding: "24px 28px", boxShadow: "0 1px 3px rgba(0,0,0,0.03)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 16, flexWrap: "wrap", gap: 12 }}>
              <div>
                <span style={{ fontSize: 12, fontWeight: 700, color: "var(--ip-primary)", textTransform: "uppercase", letterSpacing: "0.06em" }}>
 Digital Sales Room #{selectedRoom.slug}
                </span>
                <h2 style={{ margin: "4px 0", fontSize: 20, fontWeight: 800, color: "var(--ip-ink)" }}>
 {selectedRoom.title}
                </h2>
                <span style={{ fontSize: 13, color: "var(--ip-muted)" }}>
 Account: <strong style={{ color: "var(--ip-ink)" }}>{selectedRoom.company_name}</strong> · Contract Value: <strong style={{ color: "var(--ip-ink)" }}>₹{(selectedRoom.contract_value_cents / 100).toLocaleString()}</strong>
                </span>
              </div>
              <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                <button
 type="button"
 onClick={() => generateRazorpayDealLink(selectedRoom)}
 disabled={rzpLoading}
 style={{
 padding: "8px 16px",
 borderRadius: 8,
 border: "none",
 background: rzpCopiedRoom === selectedRoom.id ? "#10b981" : "linear-gradient(135deg, #0c2340 0%, #1752b0 100%)",
 color: "#ffffff",
 fontWeight: 700,
 fontSize: 12.5,
 cursor: "pointer",
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 boxShadow: "0 2px 8px rgba(12, 35, 64, 0.25)",
 }}
 >
                  <span><UiIcon name="bolt" size={16} /></span> {rzpCopiedRoom === selectedRoom.id ? "Copied Razorpay Link!" : rzpLoading ? "Generating..." : "Collect via Razorpay"}
                </button>
                <button
 type="button"
 onClick={() => copyPortalLink(selectedRoom.slug)}
 style={{
 padding: "8px 16px",
 borderRadius: 8,
 border: "1px solid var(--ip-line-strong)",
 background: copiedSlug === selectedRoom.slug ? "#ecfdf5" : "#ffffff",
 color: copiedSlug === selectedRoom.slug ? "#065f46" : "#1e293b",
 fontWeight: 650,
 fontSize: 12.5,
 cursor: "pointer",
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 }}
 >
 {copiedSlug === selectedRoom.slug ? "Copied Buyer URL!" : "Copy Buyer Portal URL"}
                </button>
                <Link
 href={`/telephony?recipient=${encodeURIComponent(selectedRoom.company_name)}`}
 style={{
 padding: "8px 16px",
 borderRadius: 8,
 border: "1px solid #38bdf8",
 background: "#f0f9ff",
 color: "#0369a1",
 fontWeight: 650,
 fontSize: 12.5,
 cursor: "pointer",
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 textDecoration: "none",
 }}
 >
                  <span><UiIcon name="mic" size={16} /></span> In-Browser WebCall
                </Link>
              </div>
            </div>

 {/* Buyer Telemetry Banner */}
            <div style={{ background: "var(--ip-paper)", border: "1px solid #f1ede6", borderRadius: 10, padding: "12px 16px", marginBottom: 20, display: "flex", alignItems: "center", gap: 20, flexWrap: "wrap" }}>
              <div>
                <small style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase" }}>Pricing Page Dwell</small>
                <div style={{ fontSize: 16, fontWeight: 700, color: "var(--ip-ink)" }}>{selectedRoom.pricing_dwell_seconds ? `${selectedRoom.pricing_dwell_seconds} seconds` : "--"}</div>
              </div>
              <div>
                <small style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase" }}>e-Signature Status</small>
                <div style={{ fontSize: 16, fontWeight: 700, color: selectedRoom.e_signature_status === "signed" ? "#059669" : "#d97706" }}>
 {selectedRoom.e_signature_status === "signed" ? `Signed by ${selectedRoom.signer_name || "Buyer"}` : "Awaiting Execution"}
                </div>
              </div>
            </div>

 {/* Mutual Action Plan Checklist */}
            <h3 style={{ margin: "0 0 12px 0", fontSize: 16, fontWeight: 700, color: "var(--ip-ink)", display: "flex", alignItems: "center", gap: 8 }}>
              <span><UiIcon name="clipboard" size={16} /></span> Mutual Action Plan (MAP) Milestones
            </h3>
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
 {selectedRoom.milestones.map((m) => (
                <div
 key={m.id}
 style={{
 display: "flex",
 alignItems: "center",
 justifyContent: "space-between",
 padding: "12px 16px",
 background: m.is_completed ? "#f8fafc" : "#ffffff",
 border: "1px solid var(--ip-line)",
 borderRadius: 8,
 gap: 12,
 }}
 >
                  <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                    <input
 type="checkbox"
 checked={m.is_completed}
 onChange={() => toggleMilestone(m.id, m.is_completed)}
 style={{ width: 18, height: 18, cursor: "pointer", accentColor: "#4f46e5" }}
                    />
                    <div>
                      <div style={{ fontSize: 14, fontWeight: 600, color: m.is_completed ? "#94a3b8" : "#0f172a", textDecoration: m.is_completed ? "line-through" : "none" }}>
 {m.title}
                      </div>
                      <span style={{ fontSize: 11.5, color: "var(--ip-muted)" }}>
 Owner: <strong>{m.owner_name || m.owner_type}</strong> ({m.owner_type}) · Due: {m.due_date || "Standard"}
                      </span>
                    </div>
                  </div>
                  <span style={{ fontSize: 11.5, fontWeight: 700, color: m.is_completed ? "#059669" : "#64748b" }}>
 {m.is_completed ? "Completed ✓" : "In Progress"}
                  </span>
                </div>
 ))}
            </div>
          </div>
 ) : null}
      </div>
    </main>
 );
}
