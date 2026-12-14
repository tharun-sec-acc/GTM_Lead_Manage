"use client";

import { useEffect, useRef } from "react";
import { getApiBase } from "./api-config";

export interface LiveEvent {
  id: string;
  event: string;
  time?: string;
  actor_id?: string | null;
  lead_id?: string | null;
  contact_id?: string | null;
  source?: string;
  properties?: Record<string, unknown>;
}

/**
 * Authenticated SSE client over GET /api/events/live.
 * Uses fetch+ReadableStream so the Bearer token can be sent (EventSource
 * cannot set headers). Reconnects with backoff and replays missed events
 * via the `after` cursor; callers should dedupe by event id.
 */
export function useLiveEvents(
  onEvent: (ev: LiveEvent) => void,
  opts: { events?: string[]; enabled?: boolean } = {},
) {
  const handlerRef = useRef(onEvent);
  handlerRef.current = onEvent;
  const optsRef = useRef(opts);
  optsRef.current = opts;

  useEffect(() => {
    if (opts.enabled === false) return;
    let stopped = false;
    let controller: AbortController | null = null;
    let retryMs = 1000;
    let lastTime: string | null = null;
    const seen = new Set<string>();

    const connect = async () => {
      while (!stopped) {
        try {
          controller = new AbortController();
          const base = getApiBase();
          const filter = optsRef.current.events?.length
            ? `&events=${optsRef.current.events.join(",")}` : "";
          const after = lastTime ? `&after=${encodeURIComponent(lastTime)}` : "";
          const token = localStorage.getItem("gtm_access_token");
          const res = await fetch(
            `${base}/api/events/live?${after.slice(1)}${filter}`,
            { headers: token ? { Authorization: `Bearer ${token}` } : {},
              signal: controller.signal });
          if (!res.ok || !res.body) {
            await new Promise(r => setTimeout(r, retryMs));
            retryMs = Math.min(retryMs * 2, 15000);
            continue;
          }
          retryMs = 1000;
          const reader = res.body.getReader();
          const decoder = new TextDecoder();
          let buf = "";
          while (!stopped) {
            const { done, value } = await reader.read();
            if (done) break;
            buf += decoder.decode(value, { stream: true });
            let idx;
            while ((idx = buf.indexOf("\n\n")) >= 0) {
              const chunk = buf.slice(0, idx);
              buf = buf.slice(idx + 2);
              const line = chunk.split("\n").find(l => l.startsWith("data:"));
              if (!line) continue;
              try {
                const ev = JSON.parse(line.slice(5).trim()) as LiveEvent;
                if (seen.has(ev.id)) continue;
                seen.add(ev.id);
                if (ev.time) lastTime = ev.time;
                if (seen.size > 5000) seen.clear();
                handlerRef.current(ev);
              } catch { /* malformed frame */ }
            }
          }
        } catch {
          if (stopped) return;
        }
        if (!stopped) {
          await new Promise(r => setTimeout(r, retryMs));
          retryMs = Math.min(retryMs * 2, 15000);
        }
      }
    };

    void connect();
    return () => { stopped = true; controller?.abort(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [opts.enabled]);
}
