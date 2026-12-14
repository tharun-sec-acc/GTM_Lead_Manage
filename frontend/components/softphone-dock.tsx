"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { SipSoftphone, SoftphoneState } from "../lib/sip-softphone";
import { getApiBase } from "../lib/api-config";

/**
 * Persistent SIP.js softphone dock. Mounted once in the app shell so calls
 * survive navigation. Real WebRTC audio via the Asterisk engine — no
 * simulated call states.
 */
export default function SoftphoneDock() {
  const [state, setState] = useState<SoftphoneState>("idle");
  const [detail, setDetail] = useState<string>("");
  const [open, setOpen] = useState(false);
  const [dialValue, setDialValue] = useState("");
  const [muted, setMuted] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [callerInfo, setCallerInfo] = useState<{ name?: string; company?: string; stage?: string; opps?: number; unresolved?: boolean } | null>(null);
  const phoneRef = useRef<SipSoftphone | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const authHeaders = (): Record<string, string> => {
    const t = typeof window !== "undefined" ? localStorage.getItem("gtm_access_token") : null;
    const h: Record<string, string> = { "Content-Type": "application/json" };
    if (t) h.Authorization = `Bearer ${t}`;
    return h;
  };

  // Screen-pop: resolve caller → deterministic customer context (no LLM wait).
  const popCallerContext = async (caller: string) => {
    setCallerInfo(null);
    try {
      const base = getApiBase();
      const r = await fetch(`${base}/api/customer/identities/resolve`, {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({ channel: "voice", address: caller }),
      });
      if (!r.ok) return;
      const ident = await r.json();
      if (!ident?.lead_id) {
        setCallerInfo({ unresolved: true });
        return;
      }
      const c = await fetch(`${base}/api/customer/leads/${ident.lead_id}/context`, { headers: authHeaders() });
      if (!c.ok) { setCallerInfo({ unresolved: true }); return; }
      const ctx = await c.json();
      setCallerInfo({
        name: ctx?.lead?.company_name || ident.display_name || caller,
        company: ctx?.contacts?.[0]?.title || undefined,
        stage: ctx?.lead?.lifecycle_stage,
        opps: (ctx?.opportunities || []).length,
      });
    } catch { /* context is best-effort; call handling never blocks */ }
  };

  useEffect(() => {
    const phone = new SipSoftphone({
      onState: (s, d) => {
        setState(s);
        if (s !== "incoming") setCallerInfo(null);
        if (d) setDetail(d);
        if (s === "active" || s === "outgoing") {
          setElapsed(0);
          timerRef.current = setInterval(() => setElapsed(e => e + 1), 1000);
        } else if (timerRef.current) {
          clearInterval(timerRef.current);
          timerRef.current = null;
        }
      },
      onIncoming: (caller) => {
        setDetail(`Incoming: ${caller}`);
        setOpen(true);
        void popCallerContext(caller);
      },
      onCallEnded: () => { setState("idle"); setDetail(""); },
    });
    phoneRef.current = phone;
    return () => { phone.stop(); if (timerRef.current) clearInterval(timerRef.current); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const start = useCallback(async () => {
    setError(null);
    setState("connecting");
    try {
      await phoneRef.current!.start();
    } catch (e: any) {
      setError(e?.message || "Failed to start softphone");
      setState("error");
    }
  }, []);

  const stop = useCallback(async () => {
    await phoneRef.current?.stop();
    setState("idle");
  }, []);

  const dial = useCallback(async (target?: string) => {
    const t = (target ?? dialValue).trim();
    if (!t) return;
    setError(null);
    try {
      await phoneRef.current!.call(t);
    } catch (e: any) {
      setError(e?.message || "Call failed");
      setState("error");
    }
  }, [dialValue]);

  const fmt = (s: number) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  const inCall = ["outgoing", "active", "incoming"].includes(state);

  const statusLabel: Record<SoftphoneState, string> = {
    idle: "Phone", connecting: "Connecting…", registered: "Registered",
    unregistered: "Offline", incoming: "Incoming call", outgoing: "Calling…",
    active: "On call", ended: "Ended", error: "Error",
  };

  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col items-end gap-2">
      {open && (
        <div className="w-72 rounded-xl border border-slate-700 bg-slate-900 text-slate-100 shadow-2xl p-4">
          <div className="flex items-center justify-between mb-3">
            <span className="text-sm font-semibold">{statusLabel[state]}</span>
            <button onClick={() => setOpen(false)} className="text-slate-400 hover:text-white text-lg leading-none">×</button>
          </div>
          {detail && <p className="text-xs text-slate-400 mb-2 truncate">{detail}</p>}
          {error && <p className="text-xs text-red-400 mb-2">{error}</p>}

          {inCall && (
            <div className="mb-3 text-center">
              <div className="text-2xl font-mono">{fmt(elapsed)}</div>
            </div>
          )}

          {state === "incoming" && (
            <>
              {callerInfo && (
                <div style={{ background: "var(--ip-paper, #f8fafc)", border: "1px solid var(--ip-line, #e2e8f0)", borderRadius: 8, padding: "6px 8px", marginBottom: 8, fontSize: 11.5 }}>
                  {callerInfo.unresolved ? (
                    <span style={{ color: "#b45309" }}>Unknown caller — unresolved identity</span>
                  ) : (
                    <>
                      <strong>{callerInfo.name}</strong>
                      {callerInfo.company && <span style={{ color: "#64748b" }}> · {callerInfo.company}</span>}
                      <div style={{ color: "#64748b", fontSize: 10.5 }}>
                        {callerInfo.stage}{callerInfo.opps ? ` · ${callerInfo.opps} open opportunit${callerInfo.opps > 1 ? "ies" : "y"}` : ""}
                      </div>
                    </>
                  )}
                </div>
              )}
              <div className="flex gap-2 mb-3">
              <button onClick={() => phoneRef.current?.accept()}
                className="flex-1 rounded-lg bg-emerald-600 py-2 text-sm font-semibold hover:bg-emerald-500">Accept</button>
              <button onClick={() => phoneRef.current?.reject()}
                className="flex-1 rounded-lg bg-red-600 py-2 text-sm font-semibold hover:bg-red-500">Reject</button>
              </div>
            </>
          )}

          {state === "active" && (
            <div className="grid grid-cols-3 gap-2 mb-3">
              <button onClick={async () => setMuted(await phoneRef.current!.toggleMute())}
                className={`rounded-lg py-2 text-xs font-semibold ${muted ? "bg-amber-600" : "bg-slate-700"} hover:opacity-80`}>Mute</button>
              <button onClick={() => phoneRef.current!.hangup()}
                className="rounded-lg bg-red-600 py-2 text-xs font-semibold hover:bg-red-500">Hang up</button>
              <button onClick={() => phoneRef.current?.sendDtmf("1")}
                className="rounded-lg bg-slate-700 py-2 text-xs font-semibold hover:opacity-80">DTMF</button>
            </div>
          )}

          {(state === "idle" || state === "unregistered" || state === "error") && (
            <div className="flex gap-2">
              <input value={dialValue} onChange={e => setDialValue(e.target.value)}
                onKeyDown={e => e.key === "Enter" && dial()}
                placeholder="Extension (e.g. 1002)"
                className="flex-1 rounded-lg bg-slate-800 px-3 py-2 text-sm outline-none" />
              <button onClick={() => dial()}
                className="rounded-lg bg-emerald-600 px-3 py-2 text-sm font-semibold hover:bg-emerald-500">Call</button>
            </div>
          )}
        </div>
      )}

      <button
        onClick={() => { setOpen(o => !o); if (!open && state === "idle") start(); }}
        className={`flex h-12 w-12 items-center justify-center rounded-full text-xl shadow-lg transition-colors ${
          inCall ? "bg-emerald-600 animate-pulse" : state === "registered" ? "bg-slate-700 hover:bg-slate-600" : "bg-blue-600 hover:bg-blue-500"
        }`}
        title={statusLabel[state]}
        aria-label="Softphone"
      >
        📞
      </button>
    </div>
  );
}
