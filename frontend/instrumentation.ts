/**
 * Next.js instrumentation hook — server-side OpenTelemetry.
 *
 * Runs once per server runtime (Node.js). Edge runtime is skipped because
 * the OTLP/HTTP exporters used here require Node APIs.
 *
 * Controlled entirely by standard OTEL_* environment variables:
 *   OTEL_SDK_DISABLED=true            → no-op
 *   OTEL_EXPORTER_OTLP_ENDPOINT=...   → OTLP/HTTP collector
 *   OTEL_SERVICE_NAME=...             → defaults to insightpilots-web
 *   NEXT_PUBLIC_OTEL_BROWSER=false    → disables browser RUM (see rum.ts)
 */
export async function register() {
  if (process.env.NEXT_RUNTIME !== "nodejs") return;
  if (process.env.OTEL_SDK_DISABLED === "true") return;
  if (process.env.NEXT_OTEL_DISABLED === "true") return;

  const { registerOTel } = await import("@vercel/otel");
  registerOTel({
    serviceName: process.env.OTEL_SERVICE_NAME || "insightpilots-web",
    attributes: {
      "service.namespace": "insightpilots",
      "service.version": process.env.APP_VERSION || process.env.npm_package_version || "dev",
    },
  });
}
