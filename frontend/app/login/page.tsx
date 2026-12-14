"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";
import UiIcon from "../../components/ui-icon";
import GoogleSignInButton from "../../components/google-signin-button";

const API_BASE = getApiBase();

export default function LoginPage() {
  const { login, isLoading } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [needsVerification, setNeedsVerification] = useState(false);
  const [resendState, setResendState] = useState<"idle" | "sending" | "sent">("idle");
  const [devVerifyToken, setDevVerifyToken] = useState<string | null>(null);

  useEffect(() => {
    const gerr = new URLSearchParams(window.location.search).get("google_error");
    if (gerr) {
      const messages: Record<string, string> = {
        access_denied: "Google sign-in was cancelled.",
        email_unverified: "Your Google account email is not verified.",
        account_disabled: "This account has been deactivated.",
        token_exchange: "Google sign-in failed during token exchange. Please try again.",
        google_error: "Google sign-in failed. Please try again.",
      };
      setError(messages[gerr] || "Google sign-in failed. Please try again.");
    }
  }, []);
  // Browser password managers and some paste paths write straight into the
  // DOM without firing React's change events, so the visible values can differ
  // from component state. Read the inputs at submit time instead.
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const currentEmail = () => (emailRef.current?.value ?? email).trim();
  const currentPassword = () => passwordRef.current?.value ?? password;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNeedsVerification(false);
    setResendState("idle");
    setDevVerifyToken(null);

    const submittedEmail = currentEmail();
    const submittedPassword = currentPassword();
    if (!submittedEmail || !submittedPassword) {
      setError("Please fill in both email and password.");
      return;
    }
    // Keep component state aligned with what is actually in the fields so a
    // re-render does not wipe values that were filled in programmatically.
    setEmail(submittedEmail);
    setPassword(submittedPassword);

    try {
      const redirect = new URLSearchParams(window.location.search).get("redirect") ?? undefined;
      await login(submittedEmail, submittedPassword, redirect);
    } catch (err: any) {
      const msg = err.message || "Failed to log in. Please check your credentials.";
      if (msg.includes("NetworkError") || msg.includes("Failed to fetch")) {
        setError("Unable to connect to the server. Please try again in a moment.");
      } else if (msg.toLowerCase().includes("not verified")) {
        setNeedsVerification(true);
        setError("This email address has not been verified yet.");
      } else {
        setError(msg);
      }
    }
  };

  const handleResend = async () => {
    const resendEmail = currentEmail();
    if (!resendEmail) {
      setError("Enter your work email address first, then request a new link.");
      return;
    }
    setResendState("sending");
    try {
      const res = await fetch(`${API_BASE}/auth/resend-verification`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: resendEmail }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Please wait before requesting another verification email.");
      setResendState("sent");
      if (data.verification_token) {
        setDevVerifyToken(data.verification_token);
      }
    } catch (err: any) {
      setResendState("idle");
      setError(err?.message || "Could not request a new verification email. Please try again.");
    }
  };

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
        maxWidth: 440,
        background: "var(--card-bg, var(--ip-surface))",
        border: "1px solid var(--border-color, var(--ip-line))",
        borderRadius: 16,
        padding: "36px 32px",
        boxShadow: "0 10px 25px -5px rgba(0, 0, 0, 0.05), 0 8px 10px -6px rgba(0, 0, 0, 0.01)",
      }}>
        <div style={{ textAlign: "center", marginBottom: 28 }}>
          <h1 className="workspace-title" style={{ fontSize: 28, color: "var(--text-primary, var(--ip-ink))", margin: "0 0 6px 0" }}>
            Welcome back
          </h1>
          <p style={{ fontSize: 14, color: "var(--text-secondary, var(--ip-muted))", margin: 0 }}>
            Sign in to your workspace
          </p>
        </div>

        {error && (
          <div style={{
            background: needsVerification ? "var(--ip-warning-soft)" : "var(--ip-error-soft)",
            border: `1px solid ${needsVerification ? "var(--ip-warning-soft)" : "var(--ip-error-soft)"}`,
            color: needsVerification ? "var(--ip-warning)" : "var(--ip-error)",
            padding: "12px 14px",
            borderRadius: 8,
            fontSize: 13,
            marginBottom: 20,
            display: "flex",
            flexDirection: "column",
            gap: 10,
          }}>
            <div style={{ display: "flex", alignItems: "flex-start", gap: 8 }}>
              <span style={{ display: "inline-flex", marginTop: 1 }}>
                <UiIcon name={needsVerification ? "mail" : "alert"} size={16} />
              </span>
              <span style={{ lineHeight: 1.5 }}>{error}</span>
            </div>

            {needsVerification && (
              <div style={{ paddingLeft: 24, display: "flex", flexDirection: "column", gap: 8 }}>
                {resendState === "sent" ? (
                  <span style={{ color: "var(--ip-success)", lineHeight: 1.5 }}>
                    A new verification link has been sent to {email}.
                  </span>
                ) : (
                  <span style={{ lineHeight: 1.5 }}>
                    Open the verification link we emailed you to finish setting up your account.
                  </span>
                )}
                <button
                  type="button"
                  onClick={handleResend}
                  disabled={resendState === "sending"}
                  style={{
                    alignSelf: "flex-start",
                    background: "transparent",
                    border: "none",
                    padding: 0,
                    color: "var(--ip-primary)",
                    fontSize: 13,
                    fontWeight: 600,
                    cursor: resendState === "sending" ? "wait" : "pointer",
                  }}
                >
                  {resendState === "sending" ? "Sending new link..." : "Resend verification email"}
                </button>
                {devVerifyToken && (
                  <Link
                    href={`/verify-email?token=${devVerifyToken}`}
                    style={{ color: "var(--ip-primary)", fontSize: 13, fontWeight: 500, wordBreak: "break-all" }}
                  >
                    Development mode: verify this address now
                  </Link>
                )}
              </div>
            )}
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div>
            <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "var(--text-primary, var(--ip-ink))", marginBottom: 6 }}>
              Work Email Address
            </label>
            <input
              type="email"
              required
              autoComplete="email"
              ref={emailRef}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@company.com"
              style={{
                width: "100%",
                padding: "10px 14px",
                border: "1px solid var(--border-color, var(--ip-line-strong))",
                borderRadius: 8,
                fontSize: 14,
                color: "var(--text-primary, var(--ip-ink))",
                outline: "none",
                background: "var(--ip-paper)",
                boxSizing: "border-box",
              }}
            />
          </div>

          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
              <label style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary, var(--ip-ink))", margin: 0 }}>
                Password
              </label>
              <Link href="/forgot-password" style={{ fontSize: 12, color: "var(--ip-primary)", textDecoration: "none", fontWeight: 500 }}>
                Forgot password?
              </Link>
            </div>
            <div style={{ position: "relative" }}>
              <input
                type={showPassword ? "text" : "password"}
                required
                autoComplete="current-password"
                ref={passwordRef}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                style={{
                  width: "100%",
                  padding: "10px 56px 10px 14px",
                  border: "1px solid var(--border-color, var(--ip-line-strong))",
                  borderRadius: 8,
                  fontSize: 14,
                  color: "var(--text-primary, var(--ip-ink))",
                  outline: "none",
                  background: "var(--ip-paper)",
                  boxSizing: "border-box",
                }}
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                style={{
                  position: "absolute",
                  right: 6,
                  top: "50%",
                  transform: "translateY(-50%)",
                  background: "transparent",
                  border: "none",
                  cursor: "pointer",
                  color: "var(--ip-muted)",
                  fontSize: 12,
                  fontWeight: 600,
                  padding: "6px 8px",
                }}
              >
                {showPassword ? "Hide" : "Show"}
              </button>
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
              marginTop: 4,
            }}
          >
            {isLoading ? "Signing in..." : "Sign in to Platform"}
          </button>
        </form>

        <GoogleSignInButton />

        <div style={{ marginTop: 28, textAlign: "center", borderTop: "1px solid var(--ip-surface-2)", paddingTop: 20 }}>
          <p style={{ fontSize: 13, color: "var(--ip-muted)", margin: 0 }}>
            Don&apos;t have an account?{" "}
            <Link href="/register" style={{ color: "var(--ip-primary)", fontWeight: 600, textDecoration: "none" }}>
              Start your organization
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
