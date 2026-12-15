"use client";

import React, { useEffect, useState } from "react";
import { getApiBase } from "../../../lib/api-config";

const API_BASE = getApiBase();

/** Complete the session using only the API's HttpOnly cookies. */
export default function AuthCallbackPage() {
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const redirect = new URLSearchParams(window.location.search).get("redirect") || "/overview";
    const safeRedirect = /^\/(?!\/)/.test(redirect) && !/[\\\s\x00-\x1f\x7f]/.test(redirect)
      ? redirect : "/overview";
    // Discard fragments from old deployments and any stale bearer identity.
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    localStorage.removeItem("gtm_access_token");
    const controller = new AbortController();
    fetch(API_BASE + "/auth/me", {
      credentials: "include",
      cache: "no-store",
      signal: controller.signal,
    }).then((res) => {
      if (!res.ok) throw new Error("Session rejected");
      if (!controller.signal.aborted) window.location.replace(safeRedirect);
    }).catch(() => {
      if (!controller.signal.aborted) setError("Could not establish your session. Please sign in again.");
    });
    return () => controller.abort();
  }, []);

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
