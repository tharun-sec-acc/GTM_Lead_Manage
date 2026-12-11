"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useAuth } from "../../../lib/auth-context";
import { getApiBase } from "../../../lib/api-config";
import UiIcon from "../../../components/ui-icon";

interface ConnectedEmailAccount {
 id: string;
 provider: "google" | "microsoft";
 display_name: string;
 account_email: string;
 status: string;
 is_default: boolean;
 scopes: string[];
 error_message?: string | null;
 last_sync_at?: string | null;
 last_synced_count?: number;
 updated_at?: string | null;
 is_owner: boolean;
}

function EmailAccountsContent() {
 const { fetchWithAuth, organization } = useAuth();
 const searchParams = useSearchParams();
 const [accounts, setAccounts] = useState<ConnectedEmailAccount[]>([]);
 const [isLoading, setIsLoading] = useState<boolean>(true);
 const [syncingId, setSyncingId] = useState<string | null>(null);
 const [errorMsg, setErrorMsg] = useState<string | null>(null);
 const [successMsg, setSuccessMsg] = useState<string | null>(null);

 const API_BASE = getApiBase();

 useEffect(() => {
 const success = searchParams.get("success");
 const error = searchParams.get("error");
 if (success === "google_connected") {
 setSuccessMsg("Google Gmail account connected successfully! You can now send emails from this address.");
 } else if (success === "microsoft_connected") {
 setSuccessMsg("Microsoft Outlook account connected successfully! You can now send emails from this address.");
 }
 if (error) {
 setErrorMsg(`Authorization error: ${decodeURIComponent(error)}`);
 }
 }, [searchParams]);

 const loadAccounts = async () => {
 setIsLoading(true);
 try {
 const res = await fetchWithAuth("/api/email-accounts");
 if (res.ok) {
 const data = await res.json();
 setAccounts(data);
 } else {
 setErrorMsg("Failed to load connected email accounts.");
 }
 } catch {
 setErrorMsg("Network error loading email accounts.");
 } finally {
 setIsLoading(false);
 }
 };

 useEffect(() => {
 loadAccounts();
 }, []);

 const handleSetDefault = async (id: string) => {
 try {
 const res = await fetchWithAuth(`/api/email-accounts/${id}/default`, { method: "POST" });
 if (res.ok) {
 setSuccessMsg("Default email sending account updated.");
 loadAccounts();
 }
 } catch {
 setErrorMsg("Failed to update default sender.");
 }
 };

 const handleDisconnect = async (id: string) => {
 if (!confirm("Are you sure you want to disconnect this email account? Direct email sending from this address will stop.")) return;
 try {
 const res = await fetchWithAuth(`/api/email-accounts/${id}/disconnect`, { method: "POST" });
 if (res.ok) {
 setSuccessMsg("Email account disconnected.");
 loadAccounts();
 }
 } catch {
 setErrorMsg("Failed to disconnect email account.");
 }
 };

 const handleSyncInbox = async (id: string) => {
 setSyncingId(id);
 setErrorMsg(null);
 try {
 const res = await fetchWithAuth(`/api/email-accounts/${id}/sync`, { method: "POST" });
 const data = await res.json();
 if (res.ok) {
 setSuccessMsg(`Inbox synchronized! Processed ${data.synced_count || 0} messages (${data.matched_replies || 0} customer replies matched).`);
 loadAccounts();
 } else {
 setErrorMsg(data.detail || "Inbox synchronization failed.");
 }
 } catch {
 setErrorMsg("Network error during inbox sync.");
 } finally {
 setSyncingId(null);
 }
 };

 return (
    <div style={{ maxWidth: 1040, margin: "0 auto", padding: "32px 24px" }}>
 {/* Header */}
      <div style={{ marginBottom: 28 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 16 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
              <span style={{ fontSize: 24 }}><UiIcon name="inbox" size={16} /></span>
              <h1 style={{ fontSize: 26, fontWeight: 700, color: "var(--ip-ink)", margin: 0 }}>
 Email Accounts &amp; Outreach Sending
              </h1>
            </div>
            <p style={{ color: "var(--ip-muted)", fontSize: 14, margin: 0, lineHeight: 1.5 }}>
 Connect your personal or corporate Google Workspace and Microsoft 365 Outlook mailboxes. Emails to your leads are sent directly through your authenticated user accounts and saved to your official Sent folder with full deliverability reputation preservation.
            </p>
          </div>
          <Link
 href="/omnichannel"
 style={{
 display: "inline-flex",
 alignItems: "center",
 gap: 8,
 padding: "10px 18px",
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 borderRadius: 8,
 fontSize: 13.5,
 fontWeight: 600,
 textDecoration: "none",
 boxShadow: "0 4px 12px rgba(79, 70, 229, 0.25)",
 }}
 >
            <span><UiIcon name="chat" size={16} /></span>
            <span>Open Omnichannel Inbox</span>
            <span>→</span>
          </Link>
        </div>
      </div>

 {/* Notifications */}
 {successMsg && (
        <div style={{
 backgroundColor: "var(--ip-success-soft)",
 border: "1px solid var(--ip-success-soft)",
 color: "var(--ip-success)",
 padding: "12px 16px",
 borderRadius: 8,
 marginBottom: 20,
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 fontSize: 13.5,
 fontWeight: 600,
 }}>
          <span> {successMsg}</span>
          <button onClick={() => setSuccessMsg(null)} style={{ background: "none", border: "none", color: "var(--ip-success)", cursor: "pointer", fontSize: 16 }}>✕</button>
        </div>
 )}

 {errorMsg && (
        <div style={{
 backgroundColor: "var(--ip-error-soft)",
 border: "1px solid var(--ip-error-soft)",
 color: "var(--ip-error)",
 padding: "12px 16px",
 borderRadius: 8,
 marginBottom: 20,
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 fontSize: 13.5,
 fontWeight: 600,
 }}>
          <span> {errorMsg}</span>
          <button onClick={() => setErrorMsg(null)} style={{ background: "none", border: "none", color: "var(--ip-error)", cursor: "pointer", fontSize: 16 }}>✕</button>
        </div>
 )}

 {/* Connection Buttons Grid */}
      <div style={{
 display: "grid",
 gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))",
 gap: 20,
 marginBottom: 32,
 }}>
 {/* Connect Gmail */}
        <div style={{
 backgroundColor: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 12,
 padding: 24,
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.05)",
 display: "flex",
 flexDirection: "column",
 justifyContent: "space-between",
 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: 12 }}>
              <div style={{ width: 42, height: 42, borderRadius: 10, backgroundColor: "var(--ip-error-soft)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 20 }}><UiIcon name="mail" size={16} /></div>
              <div>
                <div style={{ fontWeight: 700, color: "var(--ip-ink)", fontSize: 16 }}>Google Gmail &amp; Workspace</div>
                <div style={{ fontSize: 12.5, color: "var(--ip-muted)", marginTop: 2 }}>OAuth with verified gmail.send &amp; readonly scopes</div>
              </div>
            </div>
            <p style={{ fontSize: 13, color: "var(--ip-muted)", margin: "0 0 20px 0", lineHeight: 1.5 }}>
 Send sequences directly from your G Suite account. Preserves custom DKIM/SPF domain reputation and auto-syncs replies into your unified inbox.
            </p>
          </div>
          <a
 href={`${API_BASE}/api/email-accounts/oauth/google/start`}
 style={{
 display: "block",
 textAlign: "center",
 padding: "11px 16px",
 borderRadius: 8,
 backgroundColor: "#ea4335",
 color: "#ffffff",
 textDecoration: "none",
 fontWeight: 700,
 fontSize: 13.5,
 boxShadow: "0 2px 4px rgba(234, 67, 53, 0.25)",
 transition: "opacity 0.15s ease",
 }}
 >
 + Connect Google Account
          </a>
        </div>

 {/* Connect Outlook */}
        <div style={{
 backgroundColor: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 12,
 padding: 24,
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.05)",
 display: "flex",
 flexDirection: "column",
 justifyContent: "space-between",
 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: 12 }}>
              <div style={{ width: 42, height: 42, borderRadius: 10, backgroundColor: "#dbeafe", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 20 }}><UiIcon name="inbox" size={16} /></div>
              <div>
                <div style={{ fontWeight: 700, color: "var(--ip-ink)", fontSize: 16 }}>Microsoft Outlook &amp; Office 365</div>
                <div style={{ fontSize: 12.5, color: "var(--ip-muted)", marginTop: 2 }}>Microsoft Graph Mail.Send &amp; Mail.ReadWrite</div>
              </div>
            </div>
            <p style={{ fontSize: 13, color: "var(--ip-muted)", margin: "0 0 20px 0", lineHeight: 1.5 }}>
 Enterprise Exchange / Azure AD authorization. Send cold and warm outreach natively with enterprise security and automatic MoM scheduling.
            </p>
          </div>
          <a
 href={`${API_BASE}/api/email-accounts/oauth/microsoft/start`}
 style={{
 display: "block",
 textAlign: "center",
 padding: "11px 16px",
 borderRadius: 8,
 backgroundColor: "#0078d4",
 color: "#ffffff",
 textDecoration: "none",
 fontWeight: 700,
 fontSize: 13.5,
 boxShadow: "0 2px 4px rgba(0, 120, 212, 0.25)",
 transition: "opacity 0.15s ease",
 }}
 >
 + Connect Microsoft 365 Account
          </a>
        </div>
      </div>

 {/* Connected Accounts List */}
      <div style={{
 backgroundColor: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 12,
 padding: 24,
 boxShadow: "0 1px 3px rgba(15, 23, 42, 0.05)",
 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 18, borderBottom: "1px solid #f1f5f9", paddingBottom: 12 }}>
          <h2 style={{ fontSize: 17, fontWeight: 700, color: "var(--ip-ink)", margin: 0 }}>
 Connected Sending Accounts ({accounts.length})
          </h2>
          <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>
 Organization: <strong>{organization?.name || "Default Organization"}</strong>
          </span>
        </div>

 {isLoading ? (
          <p style={{ color: "var(--ip-muted)", fontSize: 13.5 }}>Loading connected mailboxes...</p>
 ) : accounts.length === 0 ? (
          <div style={{ textAlign: "center", padding: "44px 20px", color: "var(--ip-muted)" }}>
            <div style={{ fontSize: 40, marginBottom: 14 }}><UiIcon name="inbox" size={16} /></div>
            <p style={{ fontSize: 17, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 8px 0" }}>
 No email accounts connected yet
            </p>
            <p style={{ fontSize: 14, color: "var(--ip-muted)", maxWidth: 520, margin: "0 auto 18px auto", lineHeight: 1.6 }}>
 Connect your Google Workspace or Microsoft 365 Outlook account above to enable direct customer email sending and sequence automation from inside your CRM.
            </p>
            <div style={{ display: "inline-flex", gap: 10, alignItems: "center", flexWrap: "wrap", justifyContent: "center" }}>
              <span style={{ fontSize: 12, fontWeight: 600, color: "#0369a1", background: "#f0f9ff", padding: "6px 14px", borderRadius: 20, border: "1px solid #bae6fd" }}>
 256-Bit Encrypted OAuth
              </span>
              <span style={{ fontSize: 12, fontWeight: 600, color: "var(--ip-success)", background: "var(--ip-success-soft)", padding: "6px 14px", borderRadius: 20, border: "1px solid var(--ip-success-soft)" }}>
 Auto-sync with Lead 360
              </span>
              <span style={{ fontSize: 12, fontWeight: 600, color: "var(--ip-primary)", background: "var(--ip-primary-soft)", padding: "6px 14px", borderRadius: 20, border: "1px solid var(--ip-line-strong)" }}>
 DKIM &amp; SPF Intact
              </span>
            </div>
          </div>
 ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
 {accounts.map(acc => (
              <div
 key={acc.id}
 style={{
 display: "flex",
 alignItems: "center",
 justifyContent: "space-between",
 padding: 16,
 borderRadius: 10,
 backgroundColor: "var(--ip-paper)",
 border: acc.is_default ? "1px solid #6366f1" : "1px solid #eae6df",
 boxShadow: acc.is_default ? "0 0 0 1px #6366f1" : "none",
 }}
 >
                <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
                  
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <span style={{ fontWeight: 700, color: "var(--ip-ink)", fontSize: 15 }}>{acc.account_email}</span>
 {acc.is_default && (
                        <span style={{
 fontSize: 10.5,
 fontWeight: 700,
 backgroundColor: "var(--ip-primary-soft)",
 color: "var(--ip-primary)",
 border: "1px solid var(--ip-line-strong)",
 padding: "2px 8px",
 borderRadius: 4,
 textTransform: "uppercase",
 }}>
 DEFAULT SENDER
                        </span>
 )}
                      <span style={{
 fontSize: 10.5,
 fontWeight: 700,
 padding: "2px 8px",
 borderRadius: 4,
 backgroundColor: acc.status === "connected" ? "#f0fdf4" : "#fef2f2",
 color: acc.status === "connected" ? "#166534" : "#991b1b",
 border: acc.status === "connected" ? "1px solid #bbf7d0" : "1px solid #fecaca",
 textTransform: "uppercase",
 }}>
 {acc.status}
                      </span>
                    </div>
                    <div style={{ fontSize: 12.5, color: "var(--ip-muted)", marginTop: 3 }}>
 {acc.display_name} • Scopes: {acc.scopes.join(", ") || "mail.send"}
                    </div>
                    <div style={{ fontSize: 12, color: "var(--ip-muted)", marginTop: 4, display: "flex", alignItems: "center", gap: 8 }}>
                      <span> Last synced: {acc.last_sync_at ? new Date(acc.last_sync_at).toLocaleString() : "Never synced"}</span>
 {acc.last_synced_count !== undefined && acc.last_synced_count > 0 && (
                        <span>• ({acc.last_synced_count} messages indexed)</span>
 )}
                    </div>
                  </div>
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                  <button
 type="button"
 onClick={() => handleSyncInbox(acc.id)}
 disabled={syncingId === acc.id || acc.status !== "connected"}
 style={{
 padding: "7px 14px",
 borderRadius: 6,
 backgroundColor: "var(--ip-primary-soft)",
 color: "var(--ip-primary)",
 border: "1px solid var(--ip-line-strong)",
 fontSize: 12.5,
 fontWeight: 600,
 cursor: syncingId === acc.id || acc.status !== "connected" ? "not-allowed" : "pointer",
 display: "flex",
 alignItems: "center",
 gap: 6,
 }}
 >
                    <span><UiIcon name="refresh" size={16} /></span>
                    <span>{syncingId === acc.id ? "Syncing..." : "Sync Inbox"}</span>
                  </button>
 {!acc.is_default && (
                    <button
 type="button"
 onClick={() => handleSetDefault(acc.id)}
 style={{
 padding: "7px 14px",
 borderRadius: 6,
 backgroundColor: "var(--ip-surface)",
 color: "var(--ip-ink)",
 border: "1px solid var(--ip-line-strong)",
 fontSize: 12.5,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 Make Default
                    </button>
 )}
                  <button
 type="button"
 onClick={() => handleDisconnect(acc.id)}
 style={{
 padding: "7px 14px",
 borderRadius: 6,
 backgroundColor: "var(--ip-error-soft)",
 color: "var(--ip-error)",
 border: "1px solid var(--ip-error-soft)",
 fontSize: 12.5,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 Disconnect
                  </button>
                </div>
              </div>
 ))}
          </div>
 )}
      </div>
    </div>
 );
}

export default function EmailAccountsPage() {
 return (
    <Suspense fallback={<div style={{ padding: "40px", color: "var(--ip-muted)" }}>Loading Email Accounts...</div>}>
      <EmailAccountsContent />
    </Suspense>
 );
}
