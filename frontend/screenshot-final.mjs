import { chromium } from 'playwright';

const routes = [
  ['/', '/tmp/sc-final-home.png'],
  ['/leads/1', '/tmp/sc-final-leads.png'],
  ['/omnichannel', '/tmp/sc-final-omnichannel.png'],
  ['/market-intelligence', '/tmp/sc-final-market-intelligence.png'],
  ['/signals', '/tmp/sc-final-signals.png'],
  ['/settings/integrations', '/tmp/sc-final-settings-integrations.png'],
];

const browser = await chromium.launch({ executablePath: '/usr/bin/chromium', headless: true, args: ['--no-sandbox','--disable-gpu'] });
const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, userAgent: 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36' });
for (const [path, out] of routes) {
  const page = await ctx.newPage();
  try {
    await page.goto(`http://localhost:3000${path}`, { waitUntil: 'domcontentloaded', timeout: 25000 });
    await page.waitForTimeout(1500);
    await page.screenshot({ fullPage: false, path: out });
    console.log('OK', path, '->', out);
  } catch (e) {
    console.log('FAIL', path, e.message.slice(0, 200));
  } finally {
    await page.close();
  }
}
await browser.close();
