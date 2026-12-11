import { chromium } from "@playwright/test";

const BASE = "http://127.0.0.1:3105";
const results = [];
const check = (name, ok, extra = "") => { results.push({ name, ok, extra }); console.log(`${ok ? "PASS" : "FAIL"} ${name}${extra ? " — " + extra : ""}`); };

const browser = await chromium.launch();
const page = await browser.newPage();
const errors = [];
page.on("pageerror", e => errors.push(String(e)));
page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });

// 1. Public invoice page
await page.goto(`${BASE}/invoice/C1ouA6zTs90pmC4Zp-NPdClZTqycsGpu`, { waitUntil: "domcontentloaded" });
await page.waitForSelector("text=/INV-|not found|error|unavailable/i", { timeout: 20000 }).catch(() => {});
await page.waitForTimeout(1500);
const bodyText = await page.textContent("body");
check("public invoice renders", /INV-521104/.test(bodyText), bodyText.slice(0, 80).replace(/\s+/g, " "));

// sign it
await page.locator('input[placeholder="e.g. Jane Doe"]').fill("UI Test Signer");
await page.locator('input[type="email"]').fill("uitest@example.com");
const consent = page.locator('input[type="checkbox"]');
if (await consent.count()) await consent.check();
const signBtn = page.getByRole("button", { name: /sign invoice/i });
await signBtn.click();
await page.waitForTimeout(2500);
const after = await page.textContent("body");
check("invoice signed via UI", /signed|signature|thank/i.test(after));

// verify signed state via API
const pub = await page.request.get("http://127.0.0.1:8000/commerce/public/invoices/C1ouA6zTs90pmC4Zp-NPdClZTqycsGpu");
const pubJson = await pub.json();
check("API confirms signature", pubJson.signature_name === "UI Test Signer" || !!pubJson.signed_at, JSON.stringify({sig: pubJson.signature_name, signed: pubJson.signed_at}));

// PDF link present
const pdfHref = await page.locator('a[href*="/pdf"]').first().getAttribute("href").catch(() => null);
check("PDF download link present", !!pdfHref, pdfHref || "none");

// 2. Login flow
await page.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
await page.waitForTimeout(3500);
await page.locator('input[type="email"], input[name="email"]').first().fill("ocr-e2e3@test.com");
await page.locator('input[type="password"]').first().fill("TestPass123!");
await page.getByRole("button", { name: /sign in|log in/i }).click();
await page.waitForURL((u) => !u.pathname.includes("/login"), { timeout: 20000 }).catch(() => {});
check("login redirects to app", !page.url().includes("/login"), page.url());

// 3. Dashboard: no floating contact, no JS errors
const dashText = await page.textContent("body");
check("dashboard renders", dashText.length > 200);
check("no floating 'Talk to us' nav on dashboard", !(await page.locator('nav[aria-label="Quick contact"]').count()));

// 4. Commerce page renders
await page.goto(`${BASE}/commerce`, { waitUntil: "domcontentloaded" });
await page.waitForTimeout(1500);
const commText = await page.textContent("body");
check("commerce page renders", /invoice|commerce|cpq/i.test(commText));

const realErrors = errors.filter(e => !/favicon|Download the React|hydration|Failed to load resource.*401/i.test(e));
check("no page JS errors", realErrors.length === 0, realErrors.slice(0, 2).join(" | ").slice(0, 200));

await browser.close();
const failed = results.filter(r => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
process.exit(failed.length ? 1 : 0);
