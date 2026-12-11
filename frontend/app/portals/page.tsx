"use client";

import React, { useState, useEffect } from "react";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";

const API_BASE = getApiBase();

interface Message {
 id: string;
 sender_type: string;
 sender_email: string;
 body: string;
 is_internal: boolean;
 created_at: string;
}

interface TicketData {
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
 messages: Message[];
}

export default function PortalsPage() {
 const { organization } = useAuth();
 const [activePortalTab, setActivePortalTab] = useState<"client" | "partner" | "vendor">("client");

  // Ticket Submission Form State
 const [showSubmitModal, setShowSubmitModal] = useState(false);
 const [submittingTicket, setSubmittingTicket] = useState(false);
 const [contactName, setContactName] = useState("");
 const [contactEmail, setContactEmail] = useState("");
 const [contactPhone, setContactPhone] = useState("");
 const [productAffected, setProductAffected] = useState("Sarvam Voice Calling");
 const [category, setCategory] = useState("technical");
 const [priority, setPriority] = useState("medium");
 const [subject, setSubject] = useState("");
 const [description, setDescription] = useState("");
 const [submittedTicket, setSubmittedTicket] = useState<TicketData | null>(null);

  // Ticket Tracking State
 const [searchTicketNum, setSearchTicketNum] = useState("");
 const [trackingLoading, setTrackingLoading] = useState(false);
 const [trackedTicket, setTrackedTicket] = useState<TicketData | null>(null);
 const [slaStatus, setSlaStatus] = useState<string>("on_track");
 const [slaHoursRemaining, setSlaHoursRemaining] = useState<number | null>(null);
 const [trackError, setTrackError] = useState<string | null>(null);

  // Customer Reply State
 const [customerReply, setCustomerReply] = useState("");
 const [replying, setReplying] = useState(false);

  // CSAT Rating State
 const [csatRating, setCsatRating] = useState<number>(5);
 const [csatFeedback, setCsatFeedback] = useState("");
 const [csatSubmitted, setCsatSubmitted] = useState(false);
 const [csatLoading, setCsatLoading] = useState(false);

  // Copy Magic Link state
 const [copiedLink, setCopiedLink] = useState(false);

  // Initialize query params (?ticket=... &rate=...)
 useEffect(() => {
 if (typeof window !== "undefined") {
 const params = new URLSearchParams(window.location.search);
 const ticketParam = params.get("ticket");
 const rateParam = params.get("rate");
 if (ticketParam) {
 setSearchTicketNum(ticketParam);
 handleLookupTicket(ticketParam);
 }
 if (rateParam) {
 setCsatRating(parseInt(rateParam, 10) || 5);
 }
 }
 }, []);

 const handleLookupTicket = async (ticketNumToSearch?: string) => {
 const num = ticketNumToSearch || searchTicketNum;
 if (!num.trim()) return;

 setTrackingLoading(true);
 setTrackError(null);
 try {
 const res = await fetch(`${API_BASE}/customers/tickets/public/track?ticket_number=${encodeURIComponent(num.trim())}`);
 if (!res.ok) {
 setTrackedTicket(null);
 setTrackError("Ticket not found. Please verify the ticket number (e.g., TCK-12345).");
 return;
 }
 const data = await res.json();
 setTrackedTicket(data.ticket);
 setSlaStatus(data.sla_status);
 setSlaHoursRemaining(data.sla_hours_remaining);
 } catch {
 setTrackError("Could not connect to ticket service. Please try again.");
 } finally {
 setTrackingLoading(false);
 }
 };

 const handlePublicSubmit = async (e: React.FormEvent) => {
 e.preventDefault();
 setSubmittingTicket(true);
 try {
 const res = await fetch(`${API_BASE}/customers/tickets/public/submit`, {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({
 contact_name: contactName,
 contact_email: contactEmail,
 contact_phone: contactPhone || null,
 product_affected: productAffected,
 category,
 priority,
 subject,
 description,
 }),
 });

 if (res.ok) {
 const created: TicketData = await res.json();
 setSubmittedTicket(created);
 setShowSubmitModal(false);
        // Pre-fill tracker with new ticket
 setSearchTicketNum(created.ticket_number);
 handleLookupTicket(created.ticket_number);
        // Reset form fields
 setSubject("");
 setDescription("");
 } else {
 alert("Failed to submit ticket. Please check your contact information.");
 }
 } catch {
 alert("Network error submitting ticket.");
 } finally {
 setSubmittingTicket(false);
 }
 };

 const handleCustomerReply = async (e: React.FormEvent) => {
 e.preventDefault();
 if (!trackedTicket || !customerReply.trim()) return;

 setReplying(true);
 try {
 const res = await fetch(`${API_BASE}/customers/tickets/public/${trackedTicket.ticket_number}/reply`, {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({
 body: customerReply.trim(),
 is_internal: false,
 }),
 });
 if (res.ok) {
 setCustomerReply("");
        // Refresh ticket details
 handleLookupTicket(trackedTicket.ticket_number);
 } else {
 alert("Could not append reply. Please retry.");
 }
 } catch {
 alert("Network error posting reply.");
 } finally {
 setReplying(false);
 }
 };

 const handleCsatSubmit = async () => {
 if (!trackedTicket) return;
 setCsatLoading(true);
 try {
 const res = await fetch(`${API_BASE}/customers/tickets/public/csat`, {
 method: "POST",
 headers: { "Content-Type": "application/json" },
 body: JSON.stringify({
 ticket_number: trackedTicket.ticket_number,
 score: csatRating,
 feedback: csatFeedback.trim() || null,
 }),
 });
 if (res.ok) {
 setCsatSubmitted(true);
 handleLookupTicket(trackedTicket.ticket_number);
 }
 } catch {
 alert("Failed to record rating.");
 } finally {
 setCsatLoading(false);
 }
 };

 const handleCopyLink = () => {
 if (typeof window !== "undefined") {
 navigator.clipboard.writeText(window.location.href);
 setCopiedLink(true);
 setTimeout(() => setCopiedLink(false), 3000);
 }
 };

 return (
    <div style={{ padding: "28px 32px", maxWidth: 1200, margin: "0 auto", fontFamily: "inherit" }}>
 {/* Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 28 }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 6 }}>
            <h1 style={{ fontSize: 24, fontWeight: 700, margin: 0, color: "var(--ip-ink)" }}>
 Portals & External Collaboration Hub
            </h1>
            <span style={{ fontSize: 11, fontWeight: 700, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", padding: "3px 8px", borderRadius: 4 }}>
 ENTERPRISE GTM SLA
            </span>
          </div>
          <p style={{ margin: 0, fontSize: 14, color: "var(--ip-muted)" }}>
 Client-facing delivery hubs, traditional support ticket portal, partner deal registration, and vendor collaboration for {organization?.name || "Zyrotek"}.
          </p>
        </div>

        <button
 onClick={handleCopyLink}
 style={{
 background: copiedLink ? "#059669" : "#0f172a",
 color: "#ffffff",
 border: "none",
 padding: "9px 18px",
 borderRadius: 8,
 fontSize: 12.5,
 fontWeight: 600,
 cursor: "pointer",
 display: "flex",
 alignItems: "center",
 gap: 6,
 transition: "background 0.2s",
 }}
 >
 {copiedLink ? "✓ Link Copied!" : " Shareable Client Portal Link"}
        </button>
      </div>

 {/* Main Tabs */}
      <div style={{ display: "flex", gap: 8, borderBottom: "1px solid var(--ip-line)", marginBottom: 24 }}>
 {[
 { key: "client", label: "Client Workspace & Support Portal" },
 { key: "partner", label: "Partner & Reseller Portal" },
 { key: "vendor", label: "Vendor & Supplier Portal" },
 ].map((tab) => (
          <button
 key={tab.key}
 onClick={() => setActivePortalTab(tab.key as any)}
 style={{
 padding: "10px 20px",
 border: "none",
 background: "none",
 cursor: "pointer",
 fontSize: 14,
 fontWeight: activePortalTab === tab.key ? 700 : 500,
 color: activePortalTab === tab.key ? "#4f46e5" : "#64748b",
 borderBottom: activePortalTab === tab.key ? "2px solid #4f46e5" : "2px solid transparent",
 }}
 >
 {tab.label}
          </button>
 ))}
      </div>

 {/* Tab 1: Client Workspace & Support Portal */}
 {activePortalTab === "client" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
 {/* Submission Banner Confirmation if just created */}
 {submittedTicket && (
            <div style={{ background: "var(--ip-success-soft)", border: "1px solid var(--ip-success-soft)", borderRadius: 12, padding: "18px 22px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
                  
                  <div>
                    <h3 style={{ margin: "0 0 4px 0", fontSize: 16, fontWeight: 700, color: "var(--ip-success)" }}>
 Support Ticket Registered: #{submittedTicket.ticket_number}
                    </h3>
                    <p style={{ margin: "0 0 6px 0", fontSize: 13.5, color: "var(--ip-success)" }}>
                      <strong>Traditional Email Dispatch Confirmed:</strong> A receipt has been sent to <strong>{submittedTicket.contact_email}</strong> with your SLA resolution commitment and instructions to reply directly by email.
                    </p>
                    <div style={{ fontSize: 12.5, color: "var(--ip-success)" }}>
 Committed SLA Response: <strong>Within {submittedTicket.priority === "urgent" ? "4" : submittedTicket.priority === "high" ? "12" : "48"} hours</strong> &bull; Priority: <strong style={{ textTransform: "uppercase" }}>{submittedTicket.priority}</strong>
                    </div>
                  </div>
                </div>
                <button
 onClick={() => setSubmittedTicket(null)}
 style={{ background: "none", border: "none", cursor: "pointer", color: "var(--ip-success)", fontSize: 16 }}
 >
 ✕
                </button>
              </div>
            </div>
 )}

 {/* Action Ribbon: Submit vs Track */}
          <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 24, boxShadow: "0 2px 8px rgba(0,0,0,0.02)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 16, marginBottom: 20 }}>
              <div>
                <span style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-primary)", background: "var(--ip-primary-soft)", padding: "2px 8px", borderRadius: 4 }}>
 CLIENT SELF-SERVICE DESK
                </span>
                <h2 style={{ fontSize: 20, fontWeight: 700, margin: "6px 0 2px 0", color: "var(--ip-ink)" }}>
 Autonomous Client Operations & Support Hub
                </h2>
                <p style={{ margin: 0, fontSize: 13, color: "var(--ip-muted)" }}>
 Submit technical queries, monitor live SLAs, review sprint deliverables, and track multi-channel conversation threads.
                </p>
              </div>

              <button
 onClick={() => setShowSubmitModal(true)}
 style={{
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 padding: "10px 20px",
 borderRadius: 8,
 fontSize: 13.5,
 fontWeight: 700,
 cursor: "pointer",
 display: "flex",
 alignItems: "center",
 gap: 8,
 boxShadow: "0 4px 6px -1px rgba(79, 70, 229, 0.25)",
 }}
 >
 + Open New Support Ticket
              </button>
            </div>

 {/* Quick Track Input Bar */}
            <div style={{ background: "var(--ip-paper)", padding: "16px 20px", borderRadius: 10, border: "1px solid var(--ip-line)" }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: "var(--ip-ink)", marginBottom: 8 }}>
 Look Up Support Ticket by ID or Email:
              </div>
              <div style={{ display: "flex", gap: 10 }}>
                <input
 type="text"
 placeholder="Enter Ticket Number (e.g., TCK-12345 or TCK-98712)..."
 value={searchTicketNum}
 onChange={(e) => setSearchTicketNum(e.target.value)}
 onKeyDown={(e) => e.key === "Enter" && handleLookupTicket()}
 style={{
 flex: 1,
 padding: "9px 14px",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 6,
 fontSize: 13.5,
 }}
                />
                <button
 onClick={() => handleLookupTicket()}
 disabled={trackingLoading}
 style={{
 background: "#0f172a",
 color: "#ffffff",
 border: "none",
 padding: "9px 20px",
 borderRadius: 6,
 fontSize: 13,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 {trackingLoading ? "Locating..." : "Track Status"}
                </button>
              </div>
 {trackError && (
                <div style={{ marginTop: 8, fontSize: 12.5, color: "#dc2626", fontWeight: 500 }}>
 {trackError}
                </div>
 )}
            </div>
          </div>

 {/* Live Ticket Tracker & Conversation Thread View */}
 {trackedTicket && (
            <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 24 }}>
 {/* Ticket Tracker Header */}
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", borderBottom: "1px solid #f1f5f9", paddingBottom: 16, marginBottom: 20 }}>
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <span style={{ fontSize: 16, fontWeight: 800, color: "var(--ip-primary)" }}>
 #{trackedTicket.ticket_number}
                    </span>
                    <span style={{
 padding: "3px 10px",
 borderRadius: 12,
 fontSize: 11,
 fontWeight: 700,
 background: trackedTicket.status === "resolved" ? "#dcfce7" : "#e0e7ff",
 color: trackedTicket.status === "resolved" ? "#166534" : "#3730a3",
 textTransform: "uppercase",
 }}>
 {trackedTicket.status}
                    </span>
                    <span style={{
 padding: "3px 10px",
 borderRadius: 12,
 fontSize: 11,
 fontWeight: 700,
 background: trackedTicket.priority === "urgent" ? "#fee2e2" : trackedTicket.priority === "high" ? "#ffedd5" : "#f1f5f9",
 color: trackedTicket.priority === "urgent" ? "#991b1b" : trackedTicket.priority === "high" ? "#9a3412" : "#475569",
 textTransform: "uppercase",
 }}>
 {trackedTicket.priority} PRIORITY
                    </span>
                  </div>
                  <h3 style={{ fontSize: 18, fontWeight: 700, margin: "8px 0 4px 0", color: "var(--ip-ink)" }}>
 {trackedTicket.subject}
                  </h3>
                  <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>
 Requester: <strong>{trackedTicket.contact_name || trackedTicket.contact_email}</strong> ({trackedTicket.contact_email}) &bull; Product Affected: <strong>{trackedTicket.product_affected || "InsightPilots platform"}</strong>
                  </div>
                </div>

 {/* SLA Timer Indicator */}
                <div style={{ textAlign: "right" }}>
                  <div style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", textTransform: "uppercase", marginBottom: 2 }}>
 SLA Status
                  </div>
                  <span style={{
 padding: "4px 10px",
 borderRadius: 6,
 fontSize: 12,
 fontWeight: 700,
 background: slaStatus === "resolved" ? "#dcfce7" : slaStatus === "breached" ? "#fee2e2" : "#e0e7ff",
 color: slaStatus === "resolved" ? "#166534" : slaStatus === "breached" ? "#991b1b" : "#4338ca",
 }}>
 {slaStatus === "resolved" ? "Resolved within SLA" : slaStatus === "breached" ? "SLA breached (escalated)" : `<UiIcon name="clock" size={12} /> On track (${slaHoursRemaining ?? 0}h remaining)`}
                  </span>
                </div>
              </div>

 {/* Conversation Thread */}
              <div style={{ marginBottom: 24 }}>
                <h4 style={{ fontSize: 14, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 14px 0" }}>
 Conversation Thread ({trackedTicket.messages.length} messages)
                </h4>
                <div style={{ display: "flex", flexDirection: "column", gap: 14, maxHeight: 420, overflowY: "auto", paddingRight: 6 }}>
 {trackedTicket.messages.map((m) => {
 const isAgent = m.sender_type === "agent";
 return (
                      <div
 key={m.id}
 style={{
 alignSelf: isAgent ? "flex-start" : "flex-end",
 maxWidth: "85%",
 background: isAgent ? "#f0f4ff" : "#f8fafc",
 border: `1px solid ${isAgent ? "#c7d2fe" : "#e2e8f0"}`,
 borderRadius: 12,
 padding: "12px 16px",
 }}
 >
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, marginBottom: 6 }}>
                          <span style={{ fontSize: 11.5, fontWeight: 700, color: isAgent ? "#4338ca" : "#475569" }}>
 {isAgent ? " Support Engineering" : " Requester (Client)"}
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
 })}
                </div>
              </div>

 {/* Follow-up Reply Box */}
              <form onSubmit={handleCustomerReply} style={{ borderTop: "1px solid #f1f5f9", paddingTop: 18 }}>
                <label style={{ display: "block", fontSize: 12.5, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 6 }}>
 Post Follow-Up Reply or Additional Context:
                </label>
                <div style={{ display: "flex", gap: 10 }}>
                  <textarea
 rows={2}
 value={customerReply}
 onChange={(e) => setCustomerReply(e.target.value)}
 placeholder="Type a follow-up message to the engineering team..."
 style={{ flex: 1, padding: "10px 14px", border: "1px solid var(--ip-line-strong)", borderRadius: 8, fontSize: 13 }}
                  />
                  <button
 type="submit"
 disabled={replying || !customerReply.trim()}
 style={{
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 padding: "0 20px",
 borderRadius: 8,
 fontSize: 13,
 fontWeight: 600,
 cursor: "pointer",
 alignSelf: "stretch",
 }}
 >
 {replying ? "Sending..." : "Reply"}
                  </button>
                </div>
                <div style={{ fontSize: 11.5, color: "var(--ip-faint)", marginTop: 6 }}>
 Tip: You can also reply directly to the notification email from your Gmail/Outlook client to append to this thread automatically.
                </div>
              </form>

 {/* Interactive CSAT Survey if Ticket is Resolved */}
 {(trackedTicket.status === "resolved" || trackedTicket.csat_score !== null) && (
                <div style={{ marginTop: 24, padding: 18, background: "var(--ip-success-soft)", border: "1px solid var(--ip-success-soft)", borderRadius: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                    <div>
                      <h4 style={{ margin: 0, fontSize: 15, fontWeight: 700, color: "var(--ip-success)" }}>
 Customer Satisfaction Survey (CSAT)
                      </h4>
                      <p style={{ margin: "2px 0 0 0", fontSize: 12.5, color: "var(--ip-success)" }}>
 How would you rate the resolution speed and support quality for Ticket #{trackedTicket.ticket_number}?
                      </p>
                    </div>
 {trackedTicket.csat_score && (
                      <span style={{ fontSize: 12, fontWeight: 700, background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "4px 10px", borderRadius: 20 }}>
 Current Rating: {trackedTicket.csat_score}/5 
                      </span>
 )}
                  </div>

 {csatSubmitted ? (
                    <div style={{ fontSize: 13.5, fontWeight: 600, color: "var(--ip-success)" }}>
 Thank you! Your satisfaction rating has been recorded and delivered to the engineering team.
                    </div>
 ) : (
                    <div>
                      <div style={{ display: "flex", gap: 10, marginBottom: 12 }}>
 {[
 { score: 5, label: "5 Excellent" },
 { score: 4, label: "4 Good" },
 { score: 3, label: "3 Fair" },
 { score: 2, label: "2 Poor" },
 { score: 1, label: "1 Critical" },
 ].map((btn) => (
                          <button
 key={btn.score}
 type="button"
 onClick={() => setCsatRating(btn.score)}
 style={{
 padding: "7px 14px",
 borderRadius: 6,
 fontSize: 12.5,
 fontWeight: csatRating === btn.score ? 700 : 500,
 background: csatRating === btn.score ? "#166534" : "#ffffff",
 color: csatRating === btn.score ? "#ffffff" : "#166534",
 border: "1px solid #86efac",
 cursor: "pointer",
 }}
 >
 {btn.label}
                          </button>
 ))}
                      </div>

                      <div style={{ display: "flex", gap: 10 }}>
                        <input
 type="text"
 placeholder="Optional feedback or comments on support experience..."
 value={csatFeedback}
 onChange={(e) => setCsatFeedback(e.target.value)}
 style={{ flex: 1, padding: "8px 12px", border: "1px solid #86efac", borderRadius: 6, fontSize: 12.5 }}
                        />
                        <button
 type="button"
 onClick={handleCsatSubmit}
 disabled={csatLoading}
 style={{
 background: "#166534",
 color: "#ffffff",
 border: "none",
 padding: "8px 16px",
 borderRadius: 6,
 fontSize: 12.5,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 {csatLoading ? "Submitting..." : "Submit CSAT"}
                        </button>
                      </div>
                    </div>
 )}
                </div>
 )}
            </div>
 )}

 {/* Live Deliverables & Billing Cards */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 16 }}>
            <div style={{ background: "var(--ip-surface)", padding: 20, borderRadius: 12, border: "1px solid var(--ip-line)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                <h4 style={{ margin: 0, fontSize: 14, fontWeight: 700, color: "var(--ip-ink)" }}>Live Deliverables</h4>
                <span style={{ fontSize: 11, fontWeight: 700, background: "var(--ip-primary-soft)", color: "var(--ip-primary)", padding: "2px 8px", borderRadius: 4 }}>
 SPRINT 4
                </span>
              </div>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: "var(--ip-muted)", lineHeight: 1.8 }}>
                <li>Sarvam Indic Dialect Voice Pipeline (Completed)</li>
                <li>WhatsApp Template & OmniFlow Studio (In Progress)</li>
                <li>GSTIN Registration Radar & 5-Tone Corridors (Completed)</li>
                <li>Final Enterprise UAT & Production Launch (Scheduled)</li>
              </ul>
            </div>

            <div style={{ background: "var(--ip-surface)", padding: 20, borderRadius: 12, border: "1px solid var(--ip-line)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                <h4 style={{ margin: 0, fontSize: 14, fontWeight: 700, color: "var(--ip-ink)" }}>Billing & Invoices</h4>
                <span style={{ fontSize: 11, fontWeight: 700, background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "2px 8px", borderRadius: 4 }}>
 ACCOUNT IN GOOD STANDING
                </span>
              </div>
              <div style={{ fontSize: 13, color: "var(--ip-muted)", marginBottom: 6 }}>
 Active Invoice: <strong>INV-90214 (₹1,02,500.00)</strong>
              </div>
              <div style={{ fontSize: 12, color: "var(--ip-muted)", marginBottom: 12 }}>
 GSTIN: <strong>29AAAAA0000A1Z5</strong> &bull; CGST/SGST Included
              </div>
              <span style={{ fontSize: 11, fontWeight: 700, background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "3px 8px", borderRadius: 4 }}>
 PAID &bull; RECEIPT GENERATED
              </span>
            </div>

            <div style={{ background: "var(--ip-surface)", padding: 20, borderRadius: 12, border: "1px solid var(--ip-line)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                <h4 style={{ margin: 0, fontSize: 14, fontWeight: 700, color: "var(--ip-ink)" }}>Support SLA Compliance</h4>
                <span style={{ fontSize: 11, fontWeight: 700, background: "var(--ip-success-soft)", color: "var(--ip-success)", padding: "2px 8px", borderRadius: 4 }}>
 98.4% ON TARGET
                </span>
              </div>
              <div style={{ fontSize: 13, color: "var(--ip-muted)", marginBottom: 8 }}>
 Priority Response Windows:
              </div>
              <div style={{ fontSize: 12, color: "var(--ip-muted)", lineHeight: 1.6 }}>
 &bull; Urgent: <strong>4 Hours</strong><br />
 &bull; High: <strong>12 Hours</strong><br />
 &bull; Medium / Low: <strong>24-48 Hours</strong>
              </div>
            </div>
          </div>
        </div>
 )}

 {/* Tab 2: Partner Portal */}
 {activePortalTab === "partner" && (
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 28 }}>
          <h3 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 12px 0", color: "var(--ip-ink)" }}>
 Partner Deal Registration & Revenue Share Hub
          </h3>
          <p style={{ fontSize: 14, color: "var(--ip-muted)", marginBottom: 20 }}>
 Allow authorized channel partners to register prospective deals, prevent territory conflicts, and claim 20% recurring revenue share.
          </p>
          <div style={{ padding: 24, background: "var(--ip-paper)", borderRadius: 12, border: "1px dashed var(--ip-line-strong)", textAlign: "center" }}>
            <div style={{ fontSize: 15, fontWeight: 600, color: "var(--ip-ink)", marginBottom: 6 }}>
 Partner Registration Portal Active
            </div>
            <code style={{ fontSize: 13, background: "#e2e8f0", padding: "4px 8px", borderRadius: 4 }}>
 https://zyrotek.gtmprospect.com/partner/register
            </code>
          </div>
        </div>
 )}

 {/* Tab 3: Vendor Portal */}
 {activePortalTab === "vendor" && (
        <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16, padding: 28 }}>
          <h3 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 12px 0", color: "var(--ip-ink)" }}>
 Vendor & Supplier Compliance Hub
          </h3>
          <p style={{ fontSize: 14, color: "var(--ip-muted)", marginBottom: 20 }}>
 Submit MSME declarations, upload GST compliance returns, review procurement purchase requests, and monitor payment approvals.
          </p>
        </div>
 )}

 {/* Submit Support Ticket Modal */}
 {showSubmitModal && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(15, 23, 42, 0.6)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100, padding: 20 }}>
          <div style={{ background: "var(--ip-surface)", borderRadius: 16, width: "100%", maxWidth: 540, maxHeight: "90vh", overflowY: "auto", boxShadow: "0 20px 25px -5px rgba(0,0,0,0.1)" }}>
            <div style={{ padding: "20px 24px", borderBottom: "1px solid #f1f5f9", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div>
                <h3 style={{ margin: 0, fontSize: 18, fontWeight: 700, color: "var(--ip-ink)" }}>
 Open Traditional Support Ticket
                </h3>
                <p style={{ margin: "2px 0 0 0", fontSize: 12.5, color: "var(--ip-muted)" }}>
 Dispatches acknowledgment email with SLA window & tracking token.
                </p>
              </div>
              <button
 type="button"
 onClick={() => setShowSubmitModal(false)}
 style={{ background: "none", border: "none", fontSize: 18, cursor: "pointer", color: "var(--ip-muted)" }}
 >
 ✕
              </button>
            </div>

            <form onSubmit={handlePublicSubmit} style={{ padding: 24 }}>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14, marginBottom: 14 }}>
                <div>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>
 Your Name *
                  </label>
                  <input
 type="text"
 required
 value={contactName}
 onChange={(e) => setContactName(e.target.value)}
 placeholder="e.g., Rajesh Sharma"
 style={{ width: "100%", padding: "8px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
                  />
                </div>
                <div>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>
 Work Email * (For Receipt & Updates)
                  </label>
                  <input
 type="email"
 required
 value={contactEmail}
 onChange={(e) => setContactEmail(e.target.value)}
 placeholder="rajesh@enterprise.com"
 style={{ width: "100%", padding: "8px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
                  />
                </div>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14, marginBottom: 14 }}>
                <div>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>
 Contact Phone (Optional)
                  </label>
                  <input
 type="tel"
 value={contactPhone}
 onChange={(e) => setContactPhone(e.target.value)}
 placeholder="+91 98765 43210"
 style={{ width: "100%", padding: "8px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
                  />
                </div>
                <div>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>
 Affected Product / Module
                  </label>
                  <select
 value={productAffected}
 onChange={(e) => setProductAffected(e.target.value)}
 style={{ width: "100%", padding: "8px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
 >
                    <option value="Sarvam Voice Calling">Sarvam Indic Voice Agents</option>
                    <option value="Omnichannel WhatsApp">WhatsApp Campaigns & OmniFlow</option>
                    <option value="GSTIN Radar">Product-Aware GSTIN Radar</option>
                    <option value="GTM Lead Engine">GTM Lead Pipeline & Enrichment</option>
                    <option value="Invoicing & Billing">Invoicing, GST & Razorpay</option>
                    <option value="General Platform">General Platform & Access</option>
                  </select>
                </div>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14, marginBottom: 14 }}>
                <div>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>
 Category
                  </label>
                  <select
 value={category}
 onChange={(e) => setCategory(e.target.value)}
 style={{ width: "100%", padding: "8px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
 >
                    <option value="technical">Technical Support</option>
                    <option value="billing">Billing & Invoicing</option>
                    <option value="bug">Bug Report</option>
                    <option value="feature_request">Feature Request</option>
                    <option value="account">Account & Permissions</option>
                  </select>
                </div>
                <div>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>
 Priority & SLA Window
                  </label>
                  <select
 value={priority}
 onChange={(e) => setPriority(e.target.value)}
 style={{ width: "100%", padding: "8px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
 >
                    <option value="low">Low (48h Resolution SLA)</option>
                    <option value="medium">Medium (24h Resolution SLA)</option>
                    <option value="high">High (12h Priority SLA)</option>
                    <option value="urgent">Urgent (4h Critical SLA)</option>
                  </select>
                </div>
              </div>

              <div style={{ marginBottom: 14 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>
 Subject *
                </label>
                <input
 type="text"
 required
 value={subject}
 onChange={(e) => setSubject(e.target.value)}
 placeholder="e.g., Sarvam Voice Streaming Latency on Marathi Outbound"
 style={{ width: "100%", padding: "8px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
                />
              </div>

              <div style={{ marginBottom: 20 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ip-muted)", marginBottom: 4 }}>
 Detailed Problem Description *
                </label>
                <textarea
 required
 rows={4}
 value={description}
 onChange={(e) => setDescription(e.target.value)}
 placeholder="Provide complete steps to reproduce, error codes, webhook URLs, or timestamps..."
 style={{ width: "100%", padding: "10px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}
                />
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
                <button
 type="button"
 onClick={() => setShowSubmitModal(false)}
 style={{
 padding: "9px 16px",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 6,
 background: "var(--ip-surface)",
 color: "var(--ip-muted)",
 fontWeight: 500,
 cursor: "pointer",
 }}
 >
 Cancel
                </button>
                <button
 type="submit"
 disabled={submittingTicket}
 style={{
 padding: "9px 20px",
 border: "none",
 borderRadius: 6,
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 fontWeight: 700,
 fontSize: 13.5,
 cursor: "pointer",
 }}
 >
 {submittingTicket ? "Registering & Dispatching..." : "Submit Support Ticket"}
                </button>
              </div>
            </form>
          </div>
        </div>
 )}
    </div>
 );
}
