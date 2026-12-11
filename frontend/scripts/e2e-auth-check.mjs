import { chromium } from "playwright";

const BASE = process.env.E2E_BASE || "http://localhost:3000";
const email = `e2e.${Date.now()}@example.com`;
const password = "E2ePassword123!";
const results = [];
let failures = 0;

function check(name, ok, detail = "") {
  results.push(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? ` — ${detail}` : ""}`);
  if (!ok) failures += 1;
}

const browser = await chromium.launch({
  executablePath: "/usr/bin/chromium",
  args: ["--no-sandbox"],
});
const page = await browser.newPage();
const consoleErrors = [];
page.on("pageerror", (err) => consoleErrors.push(`pageerror: ${err.message}`));
page.on("console", (msg) => {
  if (msg.type() === "error") consoleErrors.push(`console: ${msg.text()}`);
});
page.on("requestfailed", (req) => consoleErrors.push(`requestfailed: ${req.url()} ${req.failure()?.errorText}`));

try {
  // 1. Protected route redirects to login
  await page.goto(`${BASE}/dashboard`, { waitUntil: "domcontentloaded" });
  await page.waitForURL(/\/login/, { timeout: 15000 }).catch(() => {});
  check("anonymous /dashboard redirects to /login", page.url().includes("/login"), page.url());

  // 2. Register a brand new organization
  await page.goto(`${BASE}/register`, { waitUntil: "domcontentloaded" });
  await page.fill('input[placeholder="e.g. Sarah Connor"]', "E2E Pilot");
  await page.fill('input[placeholder="s.connor@cyberdyne.com"]', email);
  await page.fill('input[placeholder="e.g. Cyberdyne Systems"]', "E2E Workspace");
  await page.fill('input[placeholder="Min 8 characters"]', password);
  await page.fill('input[placeholder="Repeat password"]', password);
  await page.click('button:has-text("Create Organization & Account")');
  await page.waitForSelector("text=Confirm your email address", { timeout: 30000 });
  check("registration shows confirm-email step", true);

  // 3. Follow the development verification link
  const verifyHref = await page.getAttribute('a:has-text("Development mode")', "href");
  check("verification link is generated", Boolean(verifyHref), verifyHref || "missing");
  await page.goto(`${BASE}${verifyHref}`, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("text=Email verified", { timeout: 20000 });
  check("verification link activates the account", true);

  // 4. Login with the new credentials
  await page.click('a:has-text("Continue to sign in")');
  await page.waitForURL(/\/login/, { timeout: 15000 });
  await page.fill('input[placeholder="name@company.com"]', email);
  await page.fill('input[placeholder="Enter your password"]', password);
  await page.click('button:has-text("Sign in to Platform")');
  await page.waitForURL(/\/dashboard/, { timeout: 20000 });
  check("verified user reaches /dashboard", true, page.url());

  // 5. Session survives a reload
  await page.reload({ waitUntil: "domcontentloaded" });
  const sessionRestored = await page
    .waitForSelector(`text=${email}`, { timeout: 15000 })
    .then(() => true)
    .catch(() => false);
  check("session persists on reload", page.url().includes("/dashboard") && sessionRestored, page.url());

  // 6. Sign out revokes the token server-side
  const tokenBeforeSignout = await page.evaluate(() => localStorage.getItem("gtm_access_token"));
  await page.click(".sidebar-signout");
  await page.waitForURL(/\/login/, { timeout: 15000 });
  check("sign out returns to /login", true, page.url());

  const revokedStatus = await page.evaluate(async (token) => {
    const res = await fetch("/auth/me", { headers: { Authorization: `Bearer ${token}` } });
    return res.status;
  }, tokenBeforeSignout);
  check("sign out revokes the access token", revokedStatus === 401, `GET /auth/me -> ${revokedStatus}`);

  const storedToken = await page.evaluate(() => localStorage.getItem("gtm_access_token"));
  check("local session token cleared", storedToken === null, storedToken || "null");

  // 7. Protected route still requires a session after logout
  await page.goto(`${BASE}/dashboard`, { waitUntil: "domcontentloaded" });
  await page.waitForURL(/\/login/, { timeout: 15000 }).catch(() => {});
  check("/dashboard requires login after sign out", page.url().includes("/login"), page.url());

  // 8. Wrong password shows a clean, non-emoji error
  await page.fill('input[placeholder="name@company.com"]', email);
  await page.fill('input[placeholder="Enter your password"]', "WrongPassword123!");
  await page.click('button:has-text("Sign in to Platform")');
  await page.waitForSelector("text=Invalid email or password", { timeout: 15000 });
  const loginText = (await page.textContent("body")) || "";
  check("invalid credentials error shown", loginText.includes("Invalid email or password"));
  check("no warning emoji in UI", !/[\u26A0\uFE0F]/u.test(loginText));

  // 9. Unverified account is told to verify instead of a generic failure
  const pendingEmail = `e2e.pending.${Date.now()}@example.com`;
  const pending = await page.evaluate(async ({ email, password }) => {
    const res = await fetch("/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ email, password, full_name: "Pending Pilot", organization_name: "Pending Workspace" }),
    });
    return res.status;
  }, { email: pendingEmail, password });
  check("second registration accepted", pending === 201, `status ${pending}`);

  await page.fill('input[placeholder="name@company.com"]', pendingEmail);
  await page.fill('input[placeholder="Enter your password"]', password);
  await page.click('button:has-text("Sign in to Platform")');
  await page.waitForSelector("text=has not been verified", { timeout: 15000 });
  const pendingText = (await page.textContent("body")) || "";
  check("unverified login explains the verification step", pendingText.includes("has not been verified"));
  check("resend action offered", pendingText.includes("Resend verification email"));

  const brandText = (await page.textContent("body")) || "";
  check("no legacy brand names in UI", !/Solwer|RevOS|GTMProspecting/i.test(brandText));
} catch (err) {
  check("script completed without exceptions", false, err.message);
} finally {
  const noisy = consoleErrors.filter(
    (e) => !e.includes("401") && !e.includes("Failed to load resource") && !e.includes("ERR_ABORTED"),
  );
  check("no browser console errors", noisy.length === 0, noisy.slice(0, 4).join(" | "));
  await browser.close();
}

console.log(`\nE2E auth run against ${BASE} (${email})\n`);
results.forEach((line) => console.log(line));
console.log(`\n${results.length - failures}/${results.length} checks passed`);
process.exit(failures === 0 ? 0 : 1);
