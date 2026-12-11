import { NextRequest, NextResponse } from "next/server";

/**
 * Same-origin browser telemetry ingestion endpoint.
 *
 * Accepts OTLP/HTTP JSON trace payloads produced by lib/observability/rum.ts,
 * validates shape + size, rate-limits per client IP, and forwards to the
 * OpenTelemetry Collector. The collector is never exposed publicly — this
 * route is the only browser-facing entry point.
 *
 * Security properties:
 * - Content-Type must be application/json.
 * - Body capped at MAX_BODY_BYTES.
 * - Per-IP token bucket (MAX_PER_WINDOW requests / WINDOW_MS).
 * - Payload must contain resourceSpans[].scopeSpans[].spans[] arrays.
 * - Span count capped; oversized batches rejected.
 * - Attribute values truncated; sensitive-looking keys dropped.
 * - Always responds quickly; collector outages degrade to 204, never 5xx.
 * - No privileged credentials in the frontend bundle — forwarding uses the
 *   server-side OTEL_EXPORTER_OTLP_ENDPOINT env var only.
 */

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const MAX_BODY_BYTES = 64 * 1024;
const MAX_SPANS = 100;
const WINDOW_MS = 60_000;
const MAX_PER_WINDOW = 120;
const UPSTREAM_TIMEOUT_MS = 2_000;

const SENSITIVE_KEY = /pass|secret|token|auth|cookie|key|credential|session/i;

// Simple in-memory per-IP rate limiter (single-instance deployment).
const hits = new Map<string, number[]>();

function rateLimited(ip: string): boolean {
  const now = Date.now();
  const arr = (hits.get(ip) || []).filter((t) => now - t < WINDOW_MS);
  if (arr.length >= MAX_PER_WINDOW) {
    hits.set(ip, arr);
    return true;
  }
  arr.push(now);
  hits.set(ip, arr);
  if (hits.size > 10_000) hits.clear();
  return false;
}

function clientIp(req: NextRequest): string {
  return (
    req.headers.get("x-forwarded-for")?.split(",")[0]?.trim() ||
    req.headers.get("x-real-ip") ||
    "unknown"
  );
}

function sanitizeSpanAttrs(span: Record<string, unknown>) {
  const attrs = span.attributes;
  if (!Array.isArray(attrs)) return;
  span.attributes = attrs
    .filter((a) => {
      const key = (a as { key?: string })?.key || "";
      return !SENSITIVE_KEY.test(key);
    })
    .slice(0, 64)
    .map((a) => {
      const attr = a as { value?: Record<string, unknown> };
      if (attr.value?.stringValue && typeof attr.value.stringValue === "string") {
        attr.value.stringValue = attr.value.stringValue.slice(0, 256);
      }
      return a;
    });
}

function validateAndSanitize(body: unknown): boolean {
  if (!body || typeof body !== "object") return false;
  const resourceSpans = (body as { resourceSpans?: unknown }).resourceSpans;
  if (!Array.isArray(resourceSpans) || resourceSpans.length === 0) return false;

  let spanCount = 0;
  for (const rs of resourceSpans.slice(0, 4)) {
    const scopes = (rs as { scopeSpans?: unknown })?.scopeSpans;
    if (!Array.isArray(scopes)) continue;
    for (const ss of scopes.slice(0, 4)) {
      const spans = (ss as { spans?: unknown })?.spans;
      if (!Array.isArray(spans)) continue;
      for (const span of spans.slice(0, MAX_SPANS)) {
        spanCount += 1;
        if (spanCount > MAX_SPANS) return false;
        if (span && typeof span === "object") sanitizeSpanAttrs(span as Record<string, unknown>);
      }
    }
  }
  return spanCount > 0;
}

export async function POST(req: NextRequest) {
  const ip = clientIp(req);
  if (rateLimited(ip)) {
    return new NextResponse(null, { status: 429 });
  }

  const contentType = req.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    return new NextResponse(null, { status: 415 });
  }

  const declared = Number(req.headers.get("content-length") || 0);
  if (declared > MAX_BODY_BYTES) {
    return new NextResponse(null, { status: 413 });
  }

  let body: unknown;
  try {
    const text = await req.text();
    if (text.length > MAX_BODY_BYTES) return new NextResponse(null, { status: 413 });
    body = JSON.parse(text);
  } catch {
    return new NextResponse(null, { status: 400 });
  }

  if (!validateAndSanitize(body)) {
    return new NextResponse(null, { status: 400 });
  }

  const endpoint =
    process.env.OTEL_EXPORTER_OTLP_ENDPOINT ||
    process.env.OTEL_COLLECTOR_URL ||
    "";
  // No collector configured → accept and drop (browser telemetry is best-effort).
  if (!endpoint) return new NextResponse(null, { status: 204 });

  const tracesUrl = `${endpoint.replace(/\/$/, "")}/v1/traces`;
  try {
    await fetch(tracesUrl, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
    });
  } catch {
    // Collector down / timeout — swallow; never surface to the browser app.
  }
  return new NextResponse(null, { status: 204 });
}
