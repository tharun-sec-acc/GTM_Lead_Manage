import { expect, test } from "@playwright/test";

for (const { redirect, destination } of [
  { redirect: "/dashboard?view=companies#companies", destination: "/dashboard?view=companies#companies" },
  { redirect: "//outside.example", destination: "/dashboard" },
]) {
  test(`sign-in ends at ${destination} for the supplied return path ${redirect}`, async ({ page }) => {
    const profile = {
      id: "test-user",
      email: "team@example.test",
      full_name: "Test User",
      is_active: true,
      is_verified: true,
    };
    let signedIn = false;
    await page.route("**/auth/me", route => route.fulfill({
      status: signedIn ? 200 : 401,
      json: signedIn ? profile : { detail: "Sign in required" },
    }));
    await page.route("**/auth/refresh", route => route.fulfill({ status: 401, json: {} }));
    await page.route("**/auth/login", route => {
      signedIn = true;
      return route.fulfill({ json: { access_token: "test-session" } });
    });
    await page.route("**/api/**", route => route.fulfill({ json: [] }));
    await page.route("**/leads?**", route => route.fulfill({ json: [] }));
    await page.route("**/batches", route => route.fulfill({ json: [] }));

    await page.goto(`/login?redirect=${encodeURIComponent(redirect)}`);
    await page.getByPlaceholder("name@company.com").fill(profile.email);
    await page.getByPlaceholder("Enter your password").fill("Test password only");
    await page.getByRole("button", { name: "Sign in to Platform" }).click();
    await expect(page).toHaveURL(destination);
  });
}


test("Google callback uses the cookie session and discards stale browser credentials", async ({ page }) => {
  await page.route("**/auth/me", route => {
    expect(route.request().headers().authorization).toBeUndefined();
    return route.fulfill({ json: { id: "cookie-user", full_name: "Cookie User", email: "user@example.test" } });
  });
  await page.addInitScript(() => {
    if (location.pathname === "/auth/callback") localStorage.setItem("gtm_access_token", "stale");
  });
  await page.goto("/auth/callback?redirect=%2Fsettings%2Fprofile#access_token=ignored");
  await expect(page).toHaveURL("/settings/profile");
  expect(await page.evaluate(() => localStorage.getItem("gtm_access_token"))).toBeNull();
});
