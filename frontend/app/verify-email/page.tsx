"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { getApiBase } from "../../lib/api-config";
import UiIcon from "../../components/ui-icon";

const API_BASE = getApiBase();

type Status = "idle" | "verifying" | "verified" | "invalid";

export default function VerifyEmailPage() {
  const [status, setStatus] = useState<Status>("idle");
  const [message, setMessage] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [resendState, setResendState] = useState<"idle" | "sending" | "sent">("idle");
  const [devToken, setDevToken] = useState<string | null>(null);

  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get("token");
    if (!token) {
      setStatus("idle");
      return;
    }

    let cancelled = false;
    setStatus("verifying");
    fetch(`${API_BASE}/auth/verify-email`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    })
      .then(async (res) => {
        const data = await res.json().catch(() => ({}));
        if (cancelled) return;
        if (res.ok) {
          setStatus("verified");
          if (data.email) setEmail(data.email);
        } else {
          setStatus("invalid");
          setMessage(data.detail || "This verification link is invalid or has expired.");
        }
      })
      .catch(() => {
        if (cancelled) return;
        setStatus("invalid");
        setMessage("We could not reach the server. Please check your connection and try again.");
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const handleResend = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email) return;
    setResendState("sending");
    try {
      const res = await fetch(`${API_BASE}/auth/resend-verification`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Please wait before requesting another verification email.");
      setResendState("sent");
      if (data.verification_token) setDevToken(data.verification_token);
    } catch (err: any) {
      setResendState("idle");
      setMessage(err?.message || "Could not request a new verification email. Please try again.");
    }
  };

  const showResendForm = status === "idle" || status === "invalid";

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
        maxWidth: 460,
        background: "var(--card-bg, #ffffff)",
        border: "1px solid var(--border-color, #e2e8f0)",
        borderRadius: 16,
        padding: "36px 32px",
        boxShadow: "0 10px 25px -5px rgba(0, 0, 0, 0.05)",
      }}>
        <div style={{ textAlign: "center", marginBottom: 24 }}>
          <div style={{
            display: "inline-flex",
            alignItems: "center",
            justifyContent: "center",
            width: 48,
            height: 48,
            borderRadius: 12,
            background: status === "verified" ? "#ecfdf5" : "#eef2ff",
            color: status === "verified" ? "#047857" : "#4f46e5",
            marginBottom: 16,
          }}>
            <UiIcon name={status === "verified" ? "checkCircle" : "mail"} size={22} />
          </div>
          <h1 style={{ fontSize: 22, fontWeight: 700, color: "#0f172a", margin: "0 0 8px 0" }}>
            {status === "verified" ? "Email verified" : "Verify your email address"}
          </h1>
          <p style={{ fontSize: 14, color: "#64748b", margin: 0, lineHeight: 1.6 }}>
            {status === "verified"
              ? email
                ? `${email} is confirmed. You can now sign in to your workspace.`
                : "Your email address is confirmed. You can now sign in to your workspace."
              : status === "verifying"
                ? "Confirming your verification link..."
                : "Verification keeps your workspace secure and makes sure we can reach you."}
          </p>
        </div>

        {status === "invalid" && message && (
          <div style={{
            background: "#fffbeb",
            border: "1px solid #fde68a",
            color: "#92400e",
            padding: "12px 14px",
            borderRadius: 8,
            fontSize: 13,
            lineHeight: 1.5,
            marginBottom: 20,
            display: "flex",
            alignItems: "flex-start",
            gap: 8,
          }}>
            <span style={{ display: "inline-flex", marginTop: 1 }}><UiIcon name="alert" size={16} /></span>
            <span>{message}</span>
          </div>
        )}

        {status === "verified" ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <Link
              href="/login"
              style={{
                display: "block",
                textAlign: "center",
                padding: "11px 16px",
                background: "linear-gradient(135deg, #4f46e5 0%, #6366f1 100%)",
                color: "#ffffff",
                borderRadius: 8,
                fontSize: 14,
                fontWeight: 600,
                textDecoration: "none",
              }}
            >
              Continue to sign in
            </Link>
            <p style={{ fontSize: 12, color: "#94a3b8", textAlign: "center", margin: 0 }}>
              For security, sign in again with your email and password.
            </p>
          </div>
        ) : (
          <>
            {status === "verifying" && (
              <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 10, padding: "8px 0", color: "#64748b", fontSize: 13 }}>
                <span style={{
                  width: 16,
                  height: 16,
                  borderRadius: "50%",
                  border: "2px solid #cbd5e1",
                  borderTopColor: "#4f46e5",
                  display: "inline-block",
                  animation: "spinSlow 0.8s linear infinite",
                }} />
                Verifying
              </div>
            )}

            {showResendForm && (
              <form onSubmit={handleResend} style={{ display: "flex", flexDirection: "column", gap: 12, marginTop: 4 }}>
                <label style={{ fontSize: 13, fontWeight: 600, color: "#1e293b" }}>
                  Need a new link?
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@company.com"
                  style={{
                    width: "100%",
                    padding: "10px 14px",
                    border: "1px solid #cbd5e1",
                    borderRadius: 8,
                    fontSize: 14,
                    outline: "none",
                    background: "#f8fafc",
                    boxSizing: "border-box",
                  }}
                />
                <button
                  type="submit"
                  disabled={resendState === "sending"}
                  style={{
                    width: "100%",
                    padding: "11px 16px",
                    background: resendState === "sending" ? "#94a3b8" : "#4f46e5",
                    color: "#ffffff",
                    border: "none",
                    borderRadius: 8,
                    fontSize: 14,
                    fontWeight: 600,
                    cursor: resendState === "sending" ? "not-allowed" : "pointer",
                  }}
                >
                  {resendState === "sending" ? "Sending..." : "Send verification link"}
                </button>

                {resendState === "sent" && (
                  <div style={{ background: "#f0fdf4", border: "1px solid #bbf7d0", color: "#166534", padding: "10px 12px", borderRadius: 8, fontSize: 13, lineHeight: 1.5 }}>
                    If that address still needs verification, a new link is on its way.
                    {devToken && (
                      <>
                        {" "}
                        <Link href={`/verify-email?token=${devToken}`} style={{ color: "#15803d", fontWeight: 600 }}>
                          Development mode: verify now
                        </Link>
                      </>
                    )}
                  </div>
                )}
              </form>
            )}

            <div style={{ marginTop: 24, textAlign: "center" }}>
              <Link href="/login" style={{ fontSize: 13, color: "#4f46e5", fontWeight: 600, textDecoration: "none" }}>
                Back to sign in
              </Link>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
