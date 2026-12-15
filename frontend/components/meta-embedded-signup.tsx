"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "../lib/auth-context";
import { getApiBase } from "../lib/api-config";

const API_BASE = getApiBase();

declare global {
  interface Window {
    FB?: {
      init: (options: Record<string, any>) => void;
      login: (callback: (response: any) => void, options: Record<string, any>) => void;
    };
  }
}

interface EmbeddedConfig {
  configured: boolean;
  app_id?: string | null;
  config_id?: string | null;
  sdk_version?: string;
}

async function loadFacebookSdk(version: string): Promise<void> {
  if (typeof window === "undefined") return;
  if (window.FB) return;
  await new Promise<void>((resolve, reject) => {
    const existing = document.getElementById("facebook-jssdk");
    if (existing) {
      existing.addEventListener("load", () => resolve(), { once: true });
      return;
    }
    const script = document.createElement("script");
    script.id = "facebook-jssdk";
    script.async = true;
    script.defer = true;
    script.crossOrigin = "anonymous";
    script.src = `https://connect.facebook.net/en_US/sdk.js`;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("Could not load the Meta JavaScript SDK."));
    document.body.appendChild(script);
  });
  void version;
}

/**
 * Meta JavaScript SDK Embedded Signup (WhatsApp Business Platform).
 *
 * Flow: FB.login({config_id, response_type: "code"}) opens Meta's hosted
 * Embedded Signup; the WA_EMBEDDED_SIGNUP window message carries the WABA and
 * phone-number ids; the authorization code and ids are sent to the backend,
 * which exchanges the code with the app secret and registers the asset for the
 * authenticated organization. No app secret is exposed to the browser.
 */
export default function MetaEmbeddedSignup({
  onConnected,
  onError,
}: {
  onConnected?: (result: any) => void;
  onError?: (message: string) => void;
}) {
  const { fetchWithAuth } = useAuth();
  const [config, setConfig] = useState<EmbeddedConfig | null>(null);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const sessionInfo = useRef<{ waba_id?: string; phone_number_id?: string }>({});
  const pendingCode = useRef<string | null>(null);
  const codeResolver = useRef<((code: string | null) => void) | null>(null);

  useEffect(() => {
    let active = true;
    fetchWithAuth(`${API_BASE}/api/meta/embedded-signup/config`)
      .then(async (res) => {
        if (!active || !res.ok) return;
        setConfig(await res.json());
      })
      .catch(() => {});
    return () => { active = false; };
  }, [fetchWithAuth]);

  const finishSignup = useCallback(async (code: string, info: { waba_id?: string; phone_number_id?: string }) => {
    setBusy(true);
    setStatus("Finishing Meta Embedded Signup...");
    try {
      const res = await fetchWithAuth(`${API_BASE}/api/meta/embedded-signup`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          code,
          waba_id: info.waba_id || null,
          phone_number_id: info.phone_number_id || null,
        }),
      });
      const payload = await res.json().catch(() => ({}));
      if (!res.ok) {
        const message = typeof payload.detail === "string" ? payload.detail : "Meta Embedded Signup failed.";
        setStatus(null);
        setBusy(false);
        onError?.(message);
        return;
      }
      setStatus("WhatsApp connected and registered for this workspace.");
      setBusy(false);
      onConnected?.(payload);
    } catch {
      setStatus(null);
      setBusy(false);
      onError?.("Could not reach the server to finish Meta Embedded Signup.");
    }
  }, [fetchWithAuth, onConnected, onError]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const onMessage = (event: MessageEvent) => {
      if (!/^https:\/\/([a-z0-9-]+\.)?facebook\.com$/.test(event.origin)) return;
      const data = event.data;
      if (!data || typeof data !== "object") return;
      if (data.type === "WA_EMBEDDED_SIGNUP") {
        if (data.event === "FINISH" && data.data) {
          sessionInfo.current = {
            waba_id: data.data.waba_id,
            phone_number_id: data.data.phone_number_id,
          };
          if (pendingCode.current) {
            const code = pendingCode.current;
            pendingCode.current = null;
            void finishSignup(code, sessionInfo.current);
          }
        } else if (data.event === "CANCEL") {
          pendingCode.current = null;
          codeResolver.current?.(null);
          setBusy(false);
          setStatus("Embedded Signup was cancelled.");
          onError?.("Meta Embedded Signup was cancelled.");
        } else if (data.event === "ERROR") {
          pendingCode.current = null;
          codeResolver.current?.(null);
          setBusy(false);
          const message = data.data?.error_message || "Meta reported an error during Embedded Signup.";
          setStatus(null);
          onError?.(message);
        }
      }
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [finishSignup, onError]);

  const startSignup = async () => {
    if (!config?.configured || !config.app_id || !config.config_id) {
      onError?.("Set META_APP_ID and META_OAUTH_CONFIG_ID on the server to use Embedded Signup.");
      return;
    }
    setBusy(true);
    setStatus("Opening Meta Embedded Signup...");
    sessionInfo.current = {};
    pendingCode.current = null;
    try {
      await loadFacebookSdk(config.sdk_version || "v21.0");
      if (!window.FB) throw new Error("Meta JavaScript SDK is unavailable.");
      window.FB.init({
        appId: config.app_id,
        autoLogAppEvents: true,
        xfbml: false,
        version: config.sdk_version || "v21.0",
      });
      window.FB.login(
        (response: any) => {
          const code = response?.authResponse?.code;
          if (!code) {
            setBusy(false);
            setStatus(null);
            onError?.("Meta signup was cancelled or did not return an authorization code.");
            return;
          }
          if (sessionInfo.current.waba_id || sessionInfo.current.phone_number_id) {
            void finishSignup(code, sessionInfo.current);
          } else {
            // The sessionInfo message can arrive just before or after the callback.
            pendingCode.current = code;
            setStatus("Waiting for Meta to finish sharing the WhatsApp Business account...");
            setTimeout(() => {
              if (pendingCode.current === code) {
                pendingCode.current = null;
                setBusy(false);
                setStatus(null);
                onError?.("Meta did not return WhatsApp Business Account details. Please try again.");
              }
            }, 8000);
          }
        },
        {
          config_id: config.config_id,
          response_type: "code",
          override_default_response_type: true,
          extras: { setup: {}, featureType: "", sessionInfoVersion: "3" },
        },
      );
    } catch (err: any) {
      setBusy(false);
      setStatus(null);
      onError?.(err?.message || "Could not start Meta Embedded Signup.");
    }
  };

  return (
    <div style={{ marginBottom: 10 }}>
      <button
        type="button"
        onClick={startSignup}
        disabled={busy || config?.configured === false}
        title={config?.configured === false ? "Server Meta app credentials are not configured" : "Open Meta Embedded Signup"}
        style={{
          fontSize: 11.5, padding: "4px 10px", background: "#25D366", border: "none",
          color: "#ffffff", borderRadius: 4, cursor: busy ? "wait" : "pointer", fontWeight: 700,
          opacity: config?.configured === false ? 0.5 : 1,
        }}
      >
        {busy ? "Connecting WhatsApp..." : "WhatsApp Embedded Signup"}
      </button>
      {status && <div style={{ fontSize: 11, color: "var(--ip-muted)", marginTop: 4 }}>{status}</div>}
      {config && !config.configured && (
        <div style={{ fontSize: 10.5, color: "var(--ip-muted)", marginTop: 4 }}>
          Requires META_APP_ID and META_OAUTH_CONFIG_ID on the server.
        </div>
      )}
    </div>
  );
}
