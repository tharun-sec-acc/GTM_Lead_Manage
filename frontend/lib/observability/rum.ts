"use client";

/**
 * Browser Real User Monitoring (RUM) for InsightPilots.
 *
 * Captures, with strict privacy bounds:
 * - Core Web Vitals: LCP, INP, CLS, FCP, TTFB
 * - Fetch/XHR request timing + failures (route templates only, no bodies)
 * - JavaScript errors and unhandled promise rejections
 * - Client-side route transitions
 * - Explicit business actions via trackAction()
 *
 * NEVER records: form values, tokens, cookies, request/response bodies,
 * full URLs with query strings, DOM content, or personal data.
 *
 * Telemetry is sent as OTLP/HTTP JSON to the same-origin /api/telemetry
 * route, which validates, rate-limits and forwards to the collector.
 * When NEXT_PUBLIC_OTEL_BROWSER=false the module is a complete no-op.
 */
import { useEffect } from "react";
import { usePathname } from "next/navigation";
import {
  onCLS,
  onFCP,
  onINP,
  onLCP,
  onTTFB,
  type Metric,
} from "web-vitals";

const ENABLED =
  typeof window !== "undefined" &&
  process.env.NEXT_PUBLIC_OTEL_BROWSER !== "false" &&
  process.env.NODE_ENV !== "test";

const INGEST_URL = "/api/telemetry";
const MAX_QUEUE = 50;
const FLUSH_INTERVAL_MS = 5000;

// ---------------------------------------------------------------------------
// OTLP/HTTP JSON encoding (traces signal only)
// ---------------------------------------------------------------------------

type AttrValue = string | number | boolean;

interface PendingSpan {
  name: string;
  kind: number; // 1=internal 2=server 3=client
  startMs: number;
  endMs: number;
  attrs: Record<string, AttrValue>;
  status?: "ok" | "error";
  errorCategory?: string;
}

const queue: PendingSpan[] = [];
let flushTimer: ReturnType<typeof setInterval> | null = null;
let initialized = false;

function hexId(bytes: number): string {
  const arr = new Uint8Array(bytes);
  crypto.getRandomValues(arr);
  return Array.from(arr, (b) => b.toString(16).padStart(2, "0")).join("");
}

function attrKv(key: string, value: AttrValue) {
  if (typeof value === "boolean") return { key, value: { boolValue: value } };
  if (typeof value === "number")
    return Number.isInteger(value)
      ? { key, value: { intValue: String(value) } }
      : { key, value: { doubleValue: value } };
  return { key, value: { stringValue: String(value).slice(0, 256) } };
}

function toNanos(ms: number): string {
  return String(Math.round(ms * 1e6));
}

/** Normalize a URL to a path template — strips origin, query and fragments. */
export function normalizeRoute(input: string): string {
  try {
    const url = new URL(input, window.location.origin);
    // Collapse UUIDs / long numeric ids to :id for bounded cardinality.
    return (
      url.pathname
        .replace(/\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/gi, "/:id")
        .replace(/\/\d{4,}/g, "/:id")
        .slice(0, 200) || "/"
    );
  } catch {
    return "/";
  }
}

function encodePayload(spans: PendingSpan[]) {
  return {
    resourceSpans: [
      {
        resource: {
          attributes: [
            attrKv("service.name", "insightpilots-browser"),
            attrKv("service.namespace", "insightpilots"),
            attrKv(
              "deployment.environment.name",
              process.env.NODE_ENV || "development",
            ),
          ],
        },
        scopeSpans: [
          {
            scope: { name: "insightpilots.rum", version: "1.0.0" },
            spans: spans.map((s) => ({
              traceId: hexId(16),
              spanId: hexId(8),
              name: s.name.slice(0, 128),
              kind: s.kind,
              startTimeUnixNano: toNanos(s.startMs),
              endTimeUnixNano: toNanos(s.endMs),
              attributes: Object.entries(s.attrs).map(([k, v]) =>
                attrKv(k, v as AttrValue),
              ),
              status: s.status === "error"
                ? { code: 2, message: s.errorCategory || "error" }
                : { code: 1 },
            })),
          },
        ],
      },
    ],
  };
}

function flush(useBeacon = false) {
  if (!queue.length) return;
  const batch = queue.splice(0, MAX_QUEUE);
  const body = JSON.stringify(encodePayload(batch));
  try {
    if (useBeacon && navigator.sendBeacon) {
      navigator.sendBeacon(
        INGEST_URL,
        new Blob([body], { type: "application/json" }),
      );
      return;
    }
    void fetch(INGEST_URL, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body,
      keepalive: true,
    }).catch(() => {});
  } catch {
    /* telemetry must never break the app */
  }
}

function enqueue(span: PendingSpan) {
  if (!ENABLED) return;
  if (queue.length >= MAX_QUEUE) queue.shift();
  queue.push(span);
}

// ---------------------------------------------------------------------------
// Instrumentation sources
// ---------------------------------------------------------------------------

function instrumentVitals() {
  const report = (metric: Metric) => {
    const now = performance.now();
    enqueue({
      name: `web.vital.${metric.name.toLowerCase()}`,
      kind: 1,
      startMs: now - (metric.delta || 0),
      endMs: now,
      attrs: {
        "web_vital.name": metric.name,
        "web_vital.value": Math.round(metric.value * 1000) / 1000,
        "web_vital.rating": metric.rating,
        "web_vital.navigation_type": metric.navigationType,
      },
    });
  };
  onLCP(report);
  onINP(report);
  onCLS(report);
  onFCP(report);
  onTTFB(report);
}

function instrumentErrors() {
  window.addEventListener("error", (event) => {
    enqueue({
      name: "browser.error",
      kind: 1,
      startMs: performance.now(),
      endMs: performance.now(),
      status: "error",
      errorCategory: "js_error",
      attrs: {
        "error.type": event.error?.name || "Error",
        "error.message": (event.message || "").slice(0, 200),
        "browser.route": normalizeRoute(window.location.pathname),
      },
    });
  });
  window.addEventListener("unhandledrejection", (event) => {
    enqueue({
      name: "browser.unhandled_rejection",
      kind: 1,
      startMs: performance.now(),
      endMs: performance.now(),
      status: "error",
      errorCategory: "unhandled_rejection",
      attrs: {
        "error.message": String(event.reason || "").slice(0, 200),
        "browser.route": normalizeRoute(window.location.pathname),
      },
    });
  });
}

function instrumentFetch() {
  const original = window.fetch;
  window.fetch = function instrumentedFetch(input: RequestInfo | URL, init?: RequestInit) {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const method = (init?.method || (input instanceof Request ? input.method : "GET")).toUpperCase();
    const isApi = url.startsWith("/") || url.includes(window.location.host);
    const start = performance.now();
    const promise = original.call(this, input, init);
    if (!isApi) return promise;
    promise.then(
      (res) => {
        enqueue({
          name: "http.client",
          kind: 3,
          startMs: start,
          endMs: performance.now(),
          status: res.status >= 500 ? "error" : "ok",
          errorCategory: res.status >= 500 ? `http_${Math.floor(res.status / 100)}xx` : undefined,
          attrs: {
            "http.method": method,
            "http.route": normalizeRoute(url),
            "http.status_code": res.status,
          },
        });
      },
      () => {
        enqueue({
          name: "http.client",
          kind: 3,
          startMs: start,
          endMs: performance.now(),
          status: "error",
          errorCategory: "network_error",
          attrs: { "http.method": method, "http.route": normalizeRoute(url) },
        });
      },
    );
    return promise;
  };
}

// ---------------------------------------------------------------------------
// Public API
// ---------------------------------------------------------------------------

/** Record a named business action (bounded names only — no payloads). */
export function trackAction(action: string, outcome: "success" | "failure" = "success") {
  const now = performance.now();
  enqueue({
    name: `ui.action.${action.slice(0, 64)}`,
    kind: 1,
    startMs: now,
    endMs: now,
    status: outcome === "failure" ? "error" : "ok",
    attrs: { "ui.action": action.slice(0, 64), "browser.route": normalizeRoute(window.location.pathname) },
  });
  flush();
}

/** Client component that owns RUM lifecycle + route-transition spans. */
export function TelemetryProvider() {
  const pathname = usePathname();
  const lastPath = { current: pathname };

  useEffect(() => {
    if (!ENABLED || initialized) return;
    initialized = true;
    instrumentVitals();
    instrumentErrors();
    instrumentFetch();
    flushTimer = setInterval(() => flush(false), FLUSH_INTERVAL_MS);
    window.addEventListener("pagehide", () => flush(true));
    return () => {
      if (flushTimer) clearInterval(flushTimer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!ENABLED || !pathname || pathname === lastPath.current) return;
    const now = performance.now();
    enqueue({
      name: "browser.navigation",
      kind: 1,
      startMs: now,
      endMs: now,
      attrs: { "http.route": normalizeRoute(pathname) },
    });
    lastPath.current = pathname;
  }, [pathname]);

  return null;
}
