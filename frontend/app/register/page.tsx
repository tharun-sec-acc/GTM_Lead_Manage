"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";
import UiIcon from "../../components/ui-icon";
import GoogleSignInButton from "../../components/google-signin-button";

const API_BASE = getApiBase();

export default function RegisterPage() {
 const { register, isLoading } = useAuth();
 const [fullName, setFullName] = useState("");
 const [email, setEmail] = useState("");
 const [orgName, setOrgName] = useState("");
 const [password, setPassword] = useState("");
 const [confirmPassword, setConfirmPassword] = useState("");
   const [error, setError] = useState<string | null>(null);
  const [pendingEmail, setPendingEmail] = useState<string | null>(null);
  const [verificationEmailSent, setVerificationEmailSent] = useState(false);
  const [devVerifyToken, setDevVerifyToken] = useState<string | null>(null);
  const [resendState, setResendState] = useState<"idle" | "sending" | "sent">("idle");

  const handleSubmit = async (e: React.FormEvent) => {
 e.preventDefault();
 setError(null);
 if (!fullName || !email || !password) {
 setError("Please fill in all required fields.");
 return;
 }
 if (password.length < 8) {
 setError("Password must be at least 8 characters long.");
 return;
 }
 if (password !== confirmPassword) {
 setError("Passwords do not match.");
 return;
 }

   try {
    const result = await register({
      full_name: fullName,
      email,
      organization_name: orgName.trim() || undefined,
      password,
    });
    setPendingEmail(email.trim());
    setVerificationEmailSent(result.verification_email_sent === true);
    if (result?.verification_token) {
      setDevVerifyToken(result.verification_token);
    }
  } catch (err: any) {
 const msg = err.message || "Failed to create account. Please try again.";
 if (msg.includes("NetworkError") || msg.includes("Failed to fetch")) {
 setError("We couldn’t connect. Please try again in a moment.");
 } else {
 setError(msg);
 }
 }
 };

   const handleResend = async () => {
    if (!pendingEmail) return;
    setError(null);
    setResendState("sending");
    try {
      const res = await fetch(`${API_BASE}/auth/resend-verification`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: pendingEmail }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Please wait before requesting another verification email.");
      if (data.retry_after || data.verification_email_sent === false) {
        setError(data.retry_after ? "Please wait before requesting another verification link." : "We couldn’t send the verification email. You can try again.");
        setResendState("idle");
      } else {
        setResendState("sent");
      }
      if (data.verification_token) setDevVerifyToken(data.verification_token);
    } catch (err: any) {
      setResendState("idle");
      setError(err?.message || "Could not request a new verification email. Please try again.");
    }
  };

  if (pendingEmail) {
    return (
      <div style={{ minHeight: "85vh", display: "flex", alignItems: "center", justifyContent: "center", padding: "24px 16px" }}>
        <div style={{
          width: "100%",
          maxWidth: 460,
          background: "var(--card-bg, var(--ip-surface))",
          border: "1px solid var(--border-color, var(--ip-line))",
          borderRadius: 16,
          padding: "36px 32px",
          boxShadow: "0 10px 25px -5px rgba(0, 0, 0, 0.05)",
          textAlign: "center",
        }}>
          <div style={{
            display: "inline-flex",
            alignItems: "center",
            justifyContent: "center",
            width: 48,
            height: 48,
            borderRadius: 12,
            background: "var(--ip-primary-soft)",
            color: "var(--ip-primary)",
            marginBottom: 16,
          }}>
            <UiIcon name="mail" size={22} />
          </div>
          <h1 className="workspace-title" style={{ fontSize: 22, fontWeight: 700, color: "var(--ip-ink)", margin: "0 0 8px 0" }}>
            Confirm your email address
          </h1>
          <p style={{ fontSize: 14, color: "var(--ip-muted)", margin: 0, lineHeight: 1.6 }}>
            {verificationEmailSent ? (
              <>We sent a verification link to <strong>{pendingEmail}</strong>. Open it to activate your workspace.</>
            ) : (
              <>Your account was created for <strong>{pendingEmail}</strong>, but the verification email couldn’t be sent. Request a new link below or <Link href="/#contact">contact us</Link>.</>
            )}
          </p>
          {error && <p role="alert" style={{ fontSize: 13, color: "var(--ip-error)" }}>{error}</p>}
          {resendState === "sent" && <p role="status" style={{ fontSize: 13, color: "var(--ip-success)" }}>Verification link requested. Check your inbox and spam folder.</p>}

          <div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 24 }}>
            <Link
              href="/login"
              style={{
                display: "block",
                padding: "11px 16px",
                background: "var(--ip-primary)",
                color: "var(--ip-on-primary)",
                borderRadius: 8,
                fontSize: 14,
                fontWeight: 600,
                textDecoration: "none",
              }}
            >
              Go to sign in
            </Link>
            <button
              type="button"
              onClick={handleResend}
              disabled={resendState === "sending"}
              style={{
                background: "transparent",
                border: "1px solid var(--ip-line)",
                borderRadius: 8,
                padding: "10px 16px",
                color: resendState === "sent" ? "var(--ip-success)" : "var(--ip-muted)",
                fontSize: 13,
                fontWeight: 600,
                cursor: resendState === "sending" ? "wait" : "pointer",
              }}
            >
              {resendState === "sending"
                ? "Sending..."
                : resendState === "sent"
                  ? "Link requested"
                  : "Resend verification email"}
            </button>
            {devVerifyToken && (
              <Link
                href={`/verify-email?token=${devVerifyToken}`}
                style={{ color: "var(--ip-primary)", fontSize: 13, fontWeight: 600, textDecoration: "none" }}
              >
                Development mode: verify this address now
              </Link>
            )}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div style={{
      minHeight: "85vh",
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
      padding: "24px 16px",
    }}>
      <div style={{
        width: "100%",
        maxWidth: 480,
 background: "var(--card-bg, var(--ip-surface))",
 border: "1px solid var(--border-color, var(--ip-line))",
 borderRadius: 16,
 padding: "36px 32px",
 boxShadow: "0 10px 25px -5px rgba(0, 0, 0, 0.05), 0 8px 10px -6px rgba(0, 0, 0, 0.01)",
 }}>
        <div style={{ textAlign: "center", marginBottom: 28 }}>
          <h1 className="workspace-title" style={{ fontSize: 28, color: "var(--text-primary, var(--ip-ink))", margin: "0 0 6px 0" }}>
 Create your workspace
          </h1>
          <p style={{ fontSize: 14, color: "var(--text-secondary, var(--ip-muted))", margin: 0 }}>
 Set up a home for your team and customer work
          </p>
        </div>

 {error && (
          <div style={{
 background: "var(--ip-error-soft)",
 border: "1px solid var(--ip-error-soft)",
 color: "var(--ip-error)",
 padding: "10px 14px",
 borderRadius: 8,
 fontSize: 13,
 marginBottom: 20,
 display: "flex",
 alignItems: "center",
 justifyContent: "space-between",
 flexWrap: "wrap",
 gap: 8,
 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span><UiIcon name="alert" size={16} /></span>
              <span>{error}</span>
            </div>
 {error.toLowerCase().includes("already exists") && (
              <Link href="/login" style={{ color: "var(--ip-primary)", fontWeight: 700, textDecoration: "underline", fontSize: 13 }}>
 Sign in here →
              </Link>
 )}
          </div>
 )}

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div>
            <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "var(--text-primary, var(--ip-ink))", marginBottom: 6 }}>
 Full Name *
            </label>
            <input
 type="text"
 required
 value={fullName}
 onChange={(e) => setFullName(e.target.value)}
 placeholder="e.g. Sarah Connor"
 style={{
 width: "100%",
 padding: "10px 14px",
 border: "1px solid var(--border-color, var(--ip-line-strong))",
 borderRadius: 8,
 fontSize: 14,
 outline: "none",
 background: "var(--ip-paper)",
 boxSizing: "border-box",
 }}
            />
          </div>

          <div>
            <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "var(--text-primary, var(--ip-ink))", marginBottom: 6 }}>
 Business Email Address *
            </label>
            <input
 type="email"
 required
 autoComplete="email"
 value={email}
 onChange={(e) => setEmail(e.target.value)}
 placeholder="s.connor@cyberdyne.com"
 style={{
 width: "100%",
 padding: "10px 14px",
 border: "1px solid var(--border-color, var(--ip-line-strong))",
 borderRadius: 8,
 fontSize: 14,
 outline: "none",
 background: "var(--ip-paper)",
 boxSizing: "border-box",
 }}
            />
          </div>

          <div>
            <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "var(--text-primary, var(--ip-ink))", marginBottom: 6 }}>
 Organization / Company Name
            </label>
            <input
 type="text"
 value={orgName}
 onChange={(e) => setOrgName(e.target.value)}
 placeholder="e.g. Cyberdyne Systems"
 style={{
 width: "100%",
 padding: "10px 14px",
 border: "1px solid var(--border-color, var(--ip-line-strong))",
 borderRadius: 8,
 fontSize: 14,
 outline: "none",
 background: "var(--ip-paper)",
 boxSizing: "border-box",
 }}
            />
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <div>
              <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "var(--text-primary, var(--ip-ink))", marginBottom: 6 }}>
 Password *
              </label>
              <input
 type="password"
 required
 value={password}
 onChange={(e) => setPassword(e.target.value)}
 placeholder="Min 8 characters"
 style={{
 width: "100%",
 padding: "10px 14px",
 border: "1px solid var(--border-color, var(--ip-line-strong))",
 borderRadius: 8,
 fontSize: 14,
 outline: "none",
 background: "var(--ip-paper)",
 boxSizing: "border-box",
 }}
              />
            </div>
            <div>
              <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "var(--text-primary, var(--ip-ink))", marginBottom: 6 }}>
 Confirm Password *
              </label>
              <input
 type="password"
 required
 value={confirmPassword}
 onChange={(e) => setConfirmPassword(e.target.value)}
 placeholder="Repeat password"
 style={{
 width: "100%",
 padding: "10px 14px",
 border: "1px solid var(--border-color, var(--ip-line-strong))",
 borderRadius: 8,
 fontSize: 14,
 outline: "none",
 background: "var(--ip-paper)",
 boxSizing: "border-box",
 }}
              />
            </div>
          </div>

          <button
 type="submit"
 disabled={isLoading}
 style={{
 width: "100%",
 padding: "11px 16px",
 background: isLoading ? "var(--ip-muted)" : "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 borderRadius: 8,
 fontSize: 14,
 fontWeight: 600,
 cursor: isLoading ? "not-allowed" : "pointer",
 boxShadow: "0 2px 4px rgba(79, 70, 229, 0.2)",
 transition: "all 0.2s ease",
 marginTop: 8,
 }}
 >
 {isLoading ? "Setting up workspace..." : "Create Organization & Account"}
          </button>
        </form>

        <GoogleSignInButton redirect="/overview" />

        <div style={{ marginTop: 24, textAlign: "center", borderTop: "1px solid var(--ip-surface-2)", paddingTop: 18 }}>
          <p style={{ fontSize: 13, color: "var(--ip-muted)", margin: 0 }}>
 Already have an account?{" "}
            <Link href="/login" style={{ color: "var(--ip-primary)", fontWeight: 600, textDecoration: "none" }}>
 Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
 );
}
