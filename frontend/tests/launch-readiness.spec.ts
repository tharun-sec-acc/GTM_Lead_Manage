import { expect, test } from "@playwright/test";

test("homepage animates sections as they appear and keeps demo and contact links available", async ({ page }) => {
  await page.route("**/auth/me", route => route.fulfill({ status: 401, json: {} }));
  await page.route("**/auth/refresh", route => route.fulfill({ status: 401, json: {} }));
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.setViewportSize({ width: 390, height: 800 });
  await page.goto("/");

  const card = page.locator("#capture");
  await expect(card).toHaveAttribute("data-scroll-reveal", "pending");
  await card.scrollIntoViewIfNeeded();
  await expect(card).toHaveAttribute("data-scroll-reveal", "entered");
  await page.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name: "Contact" }).click();
  const contact = page.getByRole("region", { name: "Talk to us" });
  await expect(contact.getByRole("link", { name: "Request a demo", exact: true })).toHaveAttribute("href", /mailto:info@suncrest.cloud\?subject=/);
  await expect(contact.getByRole("link", { name: /^WhatsApp / })).toHaveAttribute("href", "https://wa.me/918147750910");
  await expect(contact.getByRole("link", { name: /^Call / })).toHaveAttribute("href", "tel:+918147750910");
  await expect(contact.getByRole("link", { name: /^Email / })).toHaveAttribute("href", "mailto:info@suncrest.cloud");

  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await card.scrollIntoViewIfNeeded();
  await expect(card).toBeVisible();
  await expect(card).toHaveCSS("animation-name", "none");
});

test("applying an AI lead form draft waits for an explicit create action", async ({ page }) => {
  const org = { id: "test-org", name: "Northwind", role: "owner", slug: "northwind", plan: "business", status: "active" };
  await page.route("**/auth/me", route => route.fulfill({
    json: { id: "test-user", full_name: "Test User", active_organization: org, organizations: [org], is_active: true },
  }));
  let submittedForm: Record<string, unknown> | undefined;
  await page.route(url => url.pathname.startsWith("/advertising/"), route => {
    const request = route.request();
    if (request.method() === "POST" && new URL(request.url()).pathname.endsWith("/forms")) {
      submittedForm = request.postDataJSON();
      return route.fulfill({ status: 201, json: { id: "form-test", name: "Product demo", provider: "website", slug: "product-demo" } });
    }
    if (new URL(request.url()).pathname.endsWith("/reports/campaigns")) {
      return route.fulfill({ json: { campaigns: [], totals: {} } });
    }
    return route.fulfill({ json: [] });
  });
  await page.route("**/api/studio/ai-generate", route => route.fulfill({
    json: {
      name: "Product demo",
      target_type: "ad_campaign",
      explanation: "Draft for review.",
      preview_markdown: "Product demo",
      generated_content: {
        campaign_name: "Product demo",
        lead_form: { name: "Product demo", slug: "product-demo", fields: ["name", "email"], consent_text: "May we contact you?" },
      },
    },
  }));
  await page.goto("/advertising");
  await page.getByRole("button", { name: "Draft ads & a lead form" }).click();
  await page.getByRole("button", { name: /Generate/ }).click();
  await page.getByRole("button", { name: "Apply to Builder & Edit" }).click();
  await expect(page.getByLabel("Form name")).toHaveValue("Product demo");
  await expect(page.getByLabel("Consent message")).toHaveValue("May we contact you?");
  expect(submittedForm).toBeUndefined();
  await page.getByRole("button", { name: "Create form", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: 'Form "Product demo" is ready' })).toBeVisible();
  expect(submittedForm).toMatchObject({ name: "Product demo", slug: "product-demo", consent_text: "May we contact you?" });
});

test("registration reports when the verification email could not be sent", async ({ page }) => {
  await page.route("**/auth/me", route => route.fulfill({ status: 401, json: {} }));
  await page.route("**/auth/refresh", route => route.fulfill({ status: 401, json: {} }));
  await page.route("**/auth/register", route => route.fulfill({ status: 201, json: { verification_email_sent: false } }));
  await page.route("**/auth/resend-verification", route => route.fulfill({
    json: { verification_email_sent: false, retry_after: 30 },
  }));
  await page.goto("/register");
  await page.getByPlaceholder("e.g. Sarah Connor").fill("Test User");
  await page.getByPlaceholder("s.connor@cyberdyne.com").fill("tester@example.test");
  await page.getByPlaceholder("Min 8 characters").fill("TestPassword123");
  await page.getByPlaceholder("Repeat password").fill("TestPassword123");
  await page.getByRole("button", { name: "Create Organization & Account" }).click();
  await expect(page.getByText(/the verification email couldn’t be sent/)).toBeVisible();
  await page.getByRole("button", { name: "Resend verification email" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Please wait" })).toBeVisible();
});

test("a missing public link offers a way back without requiring sign-in", async ({ page }) => {
  await page.route("**/auth/me", route => route.fulfill({ status: 401, json: {} }));
  const response = await page.goto("/missing-release-check");
  expect(response?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Talk to us" })).toHaveAttribute("href", "/#contact");
  await expect(page).toHaveURL(/\/missing-release-check$/);
});
