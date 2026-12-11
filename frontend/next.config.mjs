/** @type {import('next').NextConfig} */
const nextConfig = {
  poweredByHeader: false,
  reactStrictMode: true,
  async rewrites() {
    const backendUrl = process.env.INTERNAL_API_URL || "http://127.0.0.1:8000";
    const apiRoutes = [
      "/auth",
      "/api",
      "/public",
      "/campaigns",
      "/batches",
      "/contacts",
      "/organizations",
      "/zoho",
      "/google",
      "/microsoft",
      "/conversations",
      "/inbox",
      "/billing",
      "/crm",
      "/advertising",
      "/automation",
      "/commerce",
      "/customers",
      "/projects",
      "/telephony",
      "/analytics",
      "/enrollments",
      "/messages",
      "/replies",
      "/sales-tasks",
      "/suppressions",
      "/outreach",
      "/mailbox",
      "/webhooks",
      "/integrations",
      "/meetings",
      "/booking",
      "/intelligence",
      "/templates",
      "/attachments",
      "/market-intelligence",
      "/market-webhooks",
      "/health",
      "/ready",
      "/version",
      "/admin",
      "/search",
      "/events",
      "/deliverability",
      "/agents",
      "/compliance",
      "/privacy",
      "/connectors",
      "/signals",
      "/deal-rooms",
      "/renewals",
      "/ocr",
      "/tenant-integrations",
    ];

    const standardRewrites = apiRoutes.map((prefix) => ({
      source: `${prefix}/:path*`,
      destination: `${backendUrl}${prefix}/:path*`,
    }));

    // Explicitly proxy /leads API without shadowing the /leads/[id] page route
    const leadRewrites = [
      {
        source: "/leads",
        destination: `${backendUrl}/leads`,
      },
      {
        source: "/leads/:id/:action+",
        destination: `${backendUrl}/leads/:id/:action+`,
      },
    ];

    const intelligenceSource = "/intelligence/:path*";
    return {
      afterFiles: [...standardRewrites.filter(route => route.source !== intelligenceSource), ...leadRewrites],
      // Research job pages resolve locally before proxying intelligence API requests.
      fallback: standardRewrites.filter(route => route.source === intelligenceSource),
    };
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
          { key: "Content-Security-Policy", value: "object-src 'none'; base-uri 'self'; frame-ancestors 'self'" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
          ...(process.env.NODE_ENV === "production"
            ? [{ key: "Strict-Transport-Security", value: "max-age=31536000" }]
            : []),
        ],
      },
      {
        source: "/:page(verify-email|reset-password|invite)/:path*",
        headers: [
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "Cache-Control", value: "private, no-store" },
        ],
      },
    ];
  },
};

export default nextConfig;
