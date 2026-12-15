import { expect, test } from "@playwright/test";

const profile = {
  id: "palette-review",
  email: "review@example.test",
  full_name: "Design Review",
  is_active: true,
  is_verified: true,
};

const emptyAnalytics = {
  kpis: {
    mrr: 0,
    arr: 0,
    pipeline_value: 0,
    weighted_pipeline: 0,
    won_revenue: 0,
    open_deals_count: 0,
    active_customers_count: 0,
    open_tickets_count: 0,
    total_calls_count: 0,
    average_health_score: 0,
  },
  sales_funnel: [],
  lead_sources: [],
  health_distribution: { healthy: 0, at_risk: 0, critical: 0 },
};

test.beforeEach(async ({ page }) => {
  await page.route("**/auth/me", route => route.fulfill({ json: profile }));
  await page.route("**/analytics/decision-intelligence", route => route.fulfill({ status: 503 }));
});

test("appearance persists across reload and follows the operating system in System mode", async ({ page }) => {
  await page.route("**/analytics/overview", route => route.fulfill({ json: emptyAnalytics }));
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/settings/profile");

  const root = page.locator("html");
  const theme = page.getByRole("group", { name: "Theme" });
  await expect(root).toHaveAttribute("data-theme", "light");
  await theme.getByRole("button", { name: "After Hours" }).click();
  await expect(root).toHaveAttribute("data-theme", "dark");
  await expect(page.locator(".workspace-context")).toHaveCSS("background-color", "rgb(28, 31, 36)");
  const search = page.getByRole("button", { name: "Search your workspace", exact: true });
  await search.click();
  const palette = page.getByRole("dialog", { name: /Global Search/ });
  await expect(palette).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(palette).toBeHidden();
  await expect(search).toBeFocused();
  await page.reload();
  await expect(theme.getByRole("button", { name: "After Hours" })).toHaveAttribute("aria-pressed", "true");

  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("combobox", { name: "Theme", exact: true }).selectOption("system");
  await expect(root).toHaveAttribute("data-theme", "light");
  await page.emulateMedia({ colorScheme: "dark" });
  await expect(root).toHaveAttribute("data-theme", "dark");
});

test("analytics distinguishes an empty workspace from an unavailable report", async ({ page }) => {
  await page.route("**/analytics/overview", route => route.fulfill({ json: emptyAnalytics }));
  await page.goto("/analytics");
  await expect(page.getByText("No lead sources to report.")).toBeVisible();
  await expect(page.getByText("No customer health scores have been recorded.")).toBeVisible();
  await expect(page.getByText("Live Sync Active")).toHaveCount(0);

  await page.route("**/analytics/overview", route => route.fulfill({ status: 503 }));
  await page.reload();
  await expect(page.getByRole("heading", { name: "Analytics unavailable" })).toBeVisible();
});

test("the daily briefing shows scheduled activity and links reviewers to pending approvals", async ({ page }) => {
  const organization = { id: "design-org", name: "Northline Instruments", slug: "northline", plan: "enterprise", status: "active", role: "owner" };
  await page.route("**/auth/me", route => route.fulfill({ json: { ...profile, active_organization: organization, organizations: [organization] } }));
  await page.route("**/meetings?status=scheduled", route => route.fulfill({
    json: [{ id: "meeting-review", title: "Manufacturing discovery call", scheduled_start: new Date(Date.now() + 86400000).toISOString() }],
  }));
  await page.route("**/api/automation/approvals", route => route.fulfill({
    json: [{ id: "approval-review", action_type: "send_email", summary: "Review proposed customer reply", created_at: "2026-12-11T09:00:00Z" }],
  }));
  await page.route("**/api/automation/workflows", route => route.fulfill({ json: [] }));
  await page.route("**/api/automation/segments", route => route.fulfill({ json: [] }));
  await page.route("**/intelligence/research?limit=3", route => route.fulfill({ json: { items: [], total: 0 } }));
  await page.route("**/campaigns", route => route.fulfill({ json: [] }));

  await page.addInitScript(() => {
    localStorage.setItem("insightpilots_analytics_consent", JSON.stringify({ analytics_enabled: false, replay_enabled: false }));
  });
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Daily briefing" })).toBeVisible();
  await expect(page.getByText("Manufacturing discovery call")).toBeVisible();
  await expect(page.getByText("1 waiting for review.")).toBeVisible();
  await page.getByRole("link", { name: "Review approvals" }).click();
  await expect(page).toHaveURL(/\/automation\?view=approvals$/, { timeout: 15000 });
  await expect(page.getByText("Review proposed customer reply")).toBeVisible();
});
