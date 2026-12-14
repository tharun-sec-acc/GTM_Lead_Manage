"use client";

import React, { useEffect, useState } from "react";
import { getApiBase } from "../lib/api-config";

const API_BASE = getApiBase();

/**
 * "Continue with Google" button for auth pages.
 * Self-hides when the backend reports Google sign-in is not configured
 * (GET /auth/google/status). Navigates through the backend OAuth start
 * endpoint so state/nonce handling stays server-side.
 */
export default function GoogleSignInButton({ redirect }: { redirect?: string }) {
  const [enabled, setEnabled] = useState(false);
  // Honor a ?redirect= deep-link when no explicit prop is given.
  const target = redirect ?? (
    typeof window !== "undefined"
      ? new URLSearchParams(window.location.search).get("redirect") ?? undefined
      : undefined
  );

  useEffect(() => {
    fetch(`${API_BASE}/auth/google/status`)
      .then(r => (r.ok ? r.json() : null))
      .then(d => { if (d?.enabled) setEnabled(true); })
      .catch(() => {});
  }, []);

  if (!enabled) return null;

  return (
    <>
      <div style={{ display: "flex", alignItems: "center", gap: 12, margin: "20px 0" }}>
        <div style={{ flex: 1, height: 1, background: "var(--ip-line)" }} />
        <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>or</span>
        <div style={{ flex: 1, height: 1, background: "var(--ip-line)" }} />
      </div>
      <button
        type="button"
        onClick={() => {
          window.location.href = `${API_BASE}/auth/google/start${target ? `?redirect=${encodeURIComponent(target)}` : ""}`;
        }}
        style={{
          width: "100%",
          padding: "11px 16px",
          background: "#fff",
          color: "var(--ip-ink)",
          border: "1px solid var(--ip-line-strong)",
          borderRadius: 8,
          fontSize: 14,
          fontWeight: 600,
          cursor: "pointer",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          gap: 10,
        }}
      >
        <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
          <path fill="#4285F4" d="M17.64 9.2c0-.64-.06-1.25-.16-1.84H9v3.48h4.84a4.14 4.14 0 0 1-1.8 2.72v2.26h2.92c1.7-1.57 2.68-3.88 2.68-6.62Z"/>
          <path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.18l-2.92-2.26c-.8.54-1.84.86-3.04.86-2.34 0-4.32-1.58-5.03-3.7H.96v2.33A9 9 0 0 0 9 18Z"/>
          <path fill="#FBBC05" d="M3.97 10.72a5.4 5.4 0 0 1 0-3.44V4.95H.96a9 9 0 0 0 0 8.1l3.01-2.33Z"/>
          <path fill="#EA4335" d="M9 3.58c1.32 0 2.5.45 3.44 1.35l2.58-2.58C13.46.9 11.43 0 9 0A9 9 0 0 0 .96 4.95l3.01 2.33C4.68 5.16 6.66 3.58 9 3.58Z"/>
        </svg>
        Continue with Google
      </button>
    </>
  );
}
