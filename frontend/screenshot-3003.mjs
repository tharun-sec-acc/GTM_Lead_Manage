import { chromium } from 'playwright';

const routes = [
  ['/', '/tmp/sc-3003-home.png'],
  ['/leads/1', '/tmp/sc-3003-leads.png'],
  ['/omnichannel', '/tmp/sc-3003-omnichannel.png'],
  ['/market-intelligence', '/tmp/sc-3003-market-intelligence.png'],
  ['/signals', '/tmp/sc-3003-signals.png'],
  ['/settings/integrations', '/tmp/sc-3003-settings-integrations.png'],
];

const browser = await chromium.launch({ executablePath: '/usr/bin/chromium', headless: true, args: ['--no-sandbox','--disable-gpu'] });
const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, userAgent: 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36' });
for (const [path, out] of routes) {
  const page = await ctx.newPage();
  try {
    await page.goto(`http://localhost:3003${path}`, { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.waitForTimeout(2500);
    await page.screenshot({ fullPage: false, path: out });
    console.log('OK', path, '->', out);
  } catch (e) {
    console.log('FAIL', path, e.message.slice(0, 200));
  } finally {
    await page.close();
  }
}
await browser.close();
