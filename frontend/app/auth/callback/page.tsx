"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getApiBase } from "../../../lib/api-config";

const API_BASE = getApiBase();

/**
 * Landing page for OAuth redirects (Google sign-in).
 * The backend redirects here with tokens in the URL fragment
 * (#access_token=…&refresh_token=…&redirect=…) so they never hit server
 * logs or Referer headers. We persist the access token exactly like the
 * password-login flow and hand off to the normal post-login destination.
 */
export default function AuthCallbackPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const params = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    const accessToken = params.get("access_token");
    const redirect = params.get("redirect") || "/overview";

    // Sanitize: only local paths.
    const safeRedirect = redirect.startsWith("/") && !redirect.startsWith("//")
      ? redirect
      : "/overview";

    if (!accessToken) {
      setError("Sign-in did not return a session. Please try again.");
      return;
    }

    const finish = async () => {
      try {
        // Verify the token resolves to a real user before navigating.
        const res = await fetch(`${API_BASE}/auth/me`, {
          headers: { Authorization: `Bearer ${accessToken}` },
          credentials: "include",
        });
        if (!res.ok) throw new Error("Session rejected");
        localStorage.setItem("gtm_access_token", accessToken);
        // Full navigation so AuthProvider re-initializes with the token.
        window.location.href = safeRedirect;
      } catch {
        setError("Could not establish your session. Please sign in again.");
      }
    };
    void finish();
  }, [router]);

  return (
    <div style={{
      minHeight: "60vh", display: "flex", alignItems: "center",
      justifyContent: "center", flexDirection: "column", gap: 12,
    }}>
      {error ? (
        <>
          <p style={{ color: "var(--ip-error, #b91c1c)", fontSize: 14 }}>{error}</p>
          <a href="/login" style={{ color: "var(--ip-primary)", fontSize: 13 }}>
            Back to sign in
          </a>
        </>
      ) : (
        <p style={{ color: "var(--ip-muted)", fontSize: 14 }}>
          Completing sign-in…
        </p>
      )}
    </div>
  );
}
