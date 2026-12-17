import { expect, test, type Page, type Route } from "@playwright/test";

const AUTH_PROFILE = {
  id: "qa-admin-1",
  email: "qa-admin@revos.example",
  full_name: "QA Admin",
  is_active: true,
  is_verified: true,
  is_superadmin: false,
  active_organization: {
    id: "org-qa-1",
    name: "QA Enterprise",
    slug: "qa-enterprise",
    plan: "enterprise",
    status: "active",
    role: "owner",
  },
};

async function setupAuthenticatedMocks(page: Page) {
  // Catch-all fallbacks registered FIRST (Playwright matches routes LIFO: last registered wins)
  // Document requests and React Server Component payloads must reach Next.js.
  const jsonOk = (body: unknown) => (route: Route) => {
    const request = route.request();
    if (!["fetch", "xhr"].includes(request.resourceType()) || request.headers().rsc) {
      return route.continue();
    }
    return route.fulfill({ status: 200, json: body });
  };
  await page.route("**/api/**", jsonOk([]));
  await page.route("**/connectors**", jsonOk([]));
  await page.route("**/crm/**", jsonOk([]));
  await page.route("**/commerce/**", jsonOk([]));
  await page.route("**/projects**", jsonOk([]));
  await page.route("**/analytics/**", jsonOk({}));
  await page.route("**/studio/**", jsonOk([]));
  await page.route("**/signals/**", jsonOk([]));
  await page.route("**/deal-rooms/**", jsonOk([]));
  await page.route("**/renewals/**", jsonOk([]));
  await page.route("**/customers/**", jsonOk([]));

  await page.route("**/auth/me", (route) =>
    route.fulfill({ status: 200, json: AUTH_PROFILE })
  );
  await page.route("**/auth/refresh", (route) =>
    route.fulfill({ status: 200, json: { access_token: "qa-token" } })
  );
  await page.route("**/api/tenant-integrations", (route) =>
    route.fulfill({
      status: 200,
      json: [
        {
          provider: "sarvam_ai",
          name: "Sarvam AI Autonomous Voice Agents",
          category: "voice_and_calling",
          description: "Deploy autonomous Indian language voice bots across 11 Indic languages.",
          fields: [
            { key: "api_key", label: "Sarvam AI API Key", type: "password", placeholder: "sarvam_sk_..." },
            { key: "default_language", label: "Default Language", type: "select", options: ["hi-IN", "kn-IN", "ta-IN"] },
          ],
          is_configured: true,
          is_tenant_level: true,
          fallback_to_env: false,
          masked_credentials: { api_key: "••••••••7890", default_language: "kn-IN" },
          settings: { default_language: "kn-IN" },
        },
        {
          provider: "exotel",
          name: "Exotel Indian Cloud Telephony",
          category: "voice_and_calling",
          description: "India's premier cloud telephony platform.",
          fields: [
            { key: "exotel_sid", label: "Exotel Account SID", type: "text" },
            { key: "exotel_token", label: "API Key / Token", type: "password" },
          ],
          is_configured: false,
          is_tenant_level: false,
          fallback_to_env: false,
          masked_credentials: { exotel_sid: "—", exotel_token: "—" },
          settings: {},
        },
        {
          provider: "webrtc",
          name: "In-Browser WebCalling Gateway",
          category: "voice_and_calling",
          description: "Direct browser-to-browser WebRTC voice calling.",
          fields: [
            { key: "stun_turn_server", label: "STUN / TURN Server URL", type: "text" },
          ],
          is_configured: true,
          is_tenant_level: true,
          fallback_to_env: false,
          masked_credentials: { stun_turn_server: "stun:stun.l.google.com:19302" },
          settings: {},
        },
        {
          provider: "whatsapp",
          name: "Meta WhatsApp Cloud API",
          category: "messaging",
          description: "Official Meta-approved WhatsApp templates and 24/7 bots.",
          fields: [{ key: "phone_number_id", label: "Phone Number ID", type: "text" }],
          is_configured: false,
          is_tenant_level: false,
          fallback_to_env: false,
          masked_credentials: { phone_number_id: "—" },
          settings: {},
        },
        {
          provider: "razorpay",
          name: "Razorpay Payments & Subscriptions",
          category: "payments",
          description: "Collect CPQ payments and UPI checkouts.",
          fields: [{ key: "key_id", label: "Key ID", type: "text" }],
          is_configured: false,
          is_tenant_level: false,
          fallback_to_env: false,
          masked_credentials: { key_id: "—" },
          settings: {},
        },
      ],
    })
  );
  await page.route("**/api/tenant-integrations/*/test", (route) =>
    route.fulfill({
      status: 200,
      json: { success: true, provider: "sarvam_ai", message: "Verified live!" },
    })
  );
  await page.route("**/api/integrations/status", (route) =>
    route.fulfill({ status: 200, json: { integrations: [] } })
  );
  await page.route("**/telephony/sarvam/languages", (route) =>
    route.fulfill({
      status: 200,
      json: {
        languages: [
          { code: "hi-IN", name: "Hindi (हिंदी)", default_voice: "meera" },
          { code: "kn-IN", name: "Kannada (ಕನ್ನಡ)", default_voice: "chandra" },
          { code: "en-IN", name: "Indian English", default_voice: "arvind" },
        ],
        personas: [
          { id: "sdr_discovery", name: "Priya (Senior Fleet Solutions Specialist)", tone: "Warm", use_case: "SDR" },
        ],
        dispositions: [
          { code: "connected_interested", label: "Connected - Interested", sentiment: "positive", description: "Qualified" },
          { code: "meeting_requested", label: "Meeting Requested", sentiment: "positive", description: "Demo booked" },
        ],
      },
    })
  );
  await page.route("**/telephony/calls", (route) =>
    route.fulfill({ status: 200, json: [] })
  );
  await page.route("**/telephony/token", (route) =>
    route.fulfill({ status: 200, json: { token: "webrtc_test_tok" } })
  );
  await page.route("**/telephony/sarvam/simulate-turn", (route) =>
    route.fulfill({
      status: 200,
      json: {
        agent_response_text: "Ji bilkul, main WhatsApp par quote bhej rahi hoon.",
        detected_intent: "pricing_inquiry",
        confidence_score: 0.98,
      },
    })
  );
  await page.route("**/telephony/sarvam/calls/*/complete", (route) =>
    route.fulfill({
      status: 200,
      json: {
        status: "completed",
        call_id: "call_1",
        disposition_code: "connected_interested",
        disposition_label: "Connected - Interested",
        sentiment: "positive",
        duration_seconds: 65,
        ai_summary: "Positive discovery call.",
        actions_triggered: [
          "Logged Call Activity in Lead 360 timeline.",
          "Scheduled 30-min Executive Briefing.",
        ],
      },
    })
  );
  await page.route("**/leads", (route) =>
    route.fulfill({
      status: 200,
      json: [
        {
          id: "lead-1",
          company_name: "VRL Logistics",
          location: "Hubli, Karnataka",
          industry: "Logistics",
          phone: "+91-98450-11223",
        },
      ],
    })
  );
  await page.route("**/billing/subscription", (route) =>
    route.fulfill({
      status: 200,
      json: {
        active: true,
        plan: { code: "growth", name: "Growth", price_cents: 499900, currency: "INR", billing_interval: "month", limits: {}, features: [] },
        subscription: { id: "sub-1", status: "active", plan_code: "growth", plan_name: "Growth", seats: 5 },
        limits: {},
        usage: {},
        remaining: {},
        features: [],
      },
    })
  );
  await page.route("**/analytics/decision-intelligence/execute", (route) =>
    route.fulfill({
      status: 200,
      json: { status: "executed", task_id: "task-1", title: "Contact VRL Logistics", priority: "high" },
    })
  );
  await page.route("**/analytics/decision-intelligence", (route) =>
    route.fulfill({
      status: 200,
      json: {
        observed_facts: { leads_total: 1, email_replies: 0, ad_leads_captured: 0, overdue_invoices_count: 0 },
        predictions_and_recommendations: [
          {
            id: "rec-1",
            title: "Prioritize outreach to VRL Logistics",
            evidence: "Phone available; Hubli, Karnataka.",
            prediction: "High-fit account ready for Sarvam Voice outreach.",
            confidence: 0.86,
            action_label: "Create Priority Follow-up Task",
            action_payload: { action_type: "create_crm_task", title: "Contact VRL Logistics", priority: "high" },
            deep_link: "/telephony?lead=lead-1&tab=sarvam_agent",
          },
        ],
      },
    })
  );
  await page.route("**/analytics/overview", (route) =>
    route.fulfill({
      status: 200,
      json: {
        kpis: {
          mrr: 50000, arr: 600000, pipeline_value: 250000, weighted_pipeline: 150000,
          won_revenue: 100000, open_deals_count: 3, active_customers_count: 5,
          open_tickets_count: 1, total_calls_count: 12, average_health_score: 84,
        },
        sales_funnel: [],
        lead_sources: [],
        health_distribution: { healthy: 4, at_risk: 1, critical: 0 },
      },
    })
  );
  await page.route("**/billing/plans", (route) => route.fulfill({ status: 200, json: [] }));
}

test("all core SaaS routes render without console or runtime errors", async ({ page }) => {
  test.setTimeout(90000);
  await setupAuthenticatedMocks(page);
  const errors: string[] = [];
  let currentRoute = "";
  page.on("pageerror", (err) => errors.push(`[${currentRoute}] pageerror: ${err.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error" && !msg.text().includes("Failed to load resource")) {
      errors.push(`[${currentRoute}] console.error: ${msg.text()}`);
    }
  });

  const routes = [
    "/",
    "/login",
    "/register",
    "/dashboard",
    "/crm",
    "/telephony",
    "/settings/integrations",
    "/settings/billing",
    "/settings/team",
    "/settings/privileges",
    "/settings/email-accounts",
    "/settings/health",
    "/studio",
    "/omnichannel",
    "/signals",
    "/deal-rooms",
    "/renewals",
    "/commerce",
    "/projects",
    "/analytics",
    "/advertising",
    "/prospecting",
    "/meetings",
    "/customers",
    "/portals",
    "/followups",
  ];

  for (const r of routes) {
    currentRoute = r;
    const resp = await page.goto(r, { waitUntil: "domcontentloaded" });
    expect(resp?.status(), `Route ${r} HTTP status`).toBeLessThan(500);
    await expect(page.locator("body")).toBeVisible();
    if (!["/", "/login", "/register"].includes(r)) {
      await expect(page.getByRole("button", { name: "Sign out", exact: true })).toBeVisible();
    }
  }

  expect(errors, `Unexpected JS/console errors: ${errors.join(" | ")}`).toEqual([]);
});

test("integrations vault: all tabs, voice/webcalling/agent BYO providers, modal & test ping work", async ({ page }) => {
  await setupAuthenticatedMocks(page);
  await page.goto("/settings/integrations");

  // Default tab is Tenant BYO
  await expect(page.getByText("Bring Your Own API Keys (Tenant BYO)")).toBeVisible();

  // Filter by Voice Calling, WebCalling & Sarvam AI
  await page.getByRole("button", { name: /Voice Calling, WebCalling & Sarvam AI/i }).click();
  await expect(page.getByText("Sarvam AI Autonomous Voice Agents")).toBeVisible();
  await expect(page.getByText("Exotel Indian Cloud Telephony")).toBeVisible();
  await expect(page.getByText("In-Browser WebCalling Gateway")).toBeVisible();

  // Click Check settings on Sarvam AI
  const pingButtons = page.getByRole("button", { name: /Check settings/i });
  await pingButtons.first().click();
  await expect(page.getByText(/Verification Passed/i)).toBeVisible();

  // Open Connect Account modal on Exotel
  await page.getByRole("button", { name: /Connect Account/i }).first().click();
  await expect(page.getByText(/Configure Exotel Indian Cloud Telephony/i)).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();

  // Switch across all main tabs
  await page.getByRole("button", { name: /6 Strategic Connector Ecosystems/i }).click();
  await expect(page.getByText(/Business Registries/i)).toBeVisible();
  await page.getByRole("button", { name: /B2B Inbound Lead Sources/i }).click();
  await page.getByRole("button", { name: /Webhook Outbox Logs/i }).click();
});

test("telephony studio: all 4 tabs, Sarvam simulator, and Central OS auto-sync work", async ({ page }) => {
  await setupAuthenticatedMocks(page);
  await page.goto("/telephony");

  // Tab 1: Switch to Sarvam AI Autonomous Voice Agents
  await expect(page.getByText("Voice Calling, WebCalling & Sarvam AI Agent Studio")).toBeVisible();
  await page.getByRole("button", { name: /Sarvam AI Autonomous Voice Agents/i }).click();
  await page.getByPlaceholder(/Type what customer says/i).fill("Price kitna hai?");
  await page.getByRole("button", { name: "Send Speech" }).click();
  await expect(page.getByText("Ji bilkul, main WhatsApp par quote bhej rahi hoon.")).toBeVisible();

  // Complete Call & Sync Central OS button
  await page.getByRole("button", { name: /Complete call & sync to central OS/i }).click();
  await expect(page.getByText("Central OS Auto-Sync Completed Successfully!")).toBeVisible();

  // Tab 2: In-Browser WebCalling & Links
  await page.getByRole("button", { name: /In-Browser WebCalling & Links/i }).click();
  await expect(page.getByText("Manual call logging")).toBeVisible();

  // Tab 3: Carrier settings and call logs
  await page.getByRole("button", { name: /Carrier settings and call logs/i }).click();
  await expect(page.getByText("Carrier call log")).toBeVisible();

  // Tab 4: Call Analytics & Recordings Vault
  await page.getByRole("button", { name: /Call Analytics & Recordings Vault/i }).click();
  await expect(page.getByText("Call Vault & Recordings")).toBeVisible();
});

test("accessibility & responsive layout check on desktop and mobile viewports", async ({ page }) => {
  await setupAuthenticatedMocks(page);

  for (const vp of [
    { name: "desktop", width: 1440, height: 900 },
    { name: "mobile", width: 390, height: 844 },
  ]) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    for (const path of ["/", "/login", "/register"]) {
      await page.goto(path, { waitUntil: "load" });
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth
      );
      expect(overflow, `Horizontal overflow on ${path} (${vp.name})`).toBeLessThanOrEqual(4);

      const unnamedButtons = await page.evaluate(() => {
        const btns = Array.from(document.querySelectorAll("button"));
        return btns.filter((b) => {
          const visible = b.offsetParent !== null;
          const label = (b.innerText || b.getAttribute("aria-label") || b.getAttribute("title") || "").trim();
          return visible && label.length === 0;
        }).length;
      });
      expect(unnamedButtons, `Unnamed buttons on ${path} (${vp.name})`).toBe(0);
    }
  }
});

test("analytics decision intelligence: observed facts & human-approved execution button work", async ({ page }) => {
  await setupAuthenticatedMocks(page);
  await page.goto("/analytics");
  await expect(page.getByText("Observed Facts & Human-Approved Next Best Actions")).toBeVisible();
  await expect(page.getByText("Prioritize outreach to VRL Logistics")).toBeVisible();
  await page.getByRole("button", { name: /Approve: Create Priority Follow-up Task/i }).click();
  await expect(page.getByRole("button", { name: /Approved & Executed/i })).toBeVisible();
});
