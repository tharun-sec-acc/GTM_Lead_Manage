import { chromium } from 'playwright';

const routes = ['/', '/leads/1', '/omnichannel', '/market-intelligence', '/signals', '/settings/integrations'];
const emoji = /[\u{1F000}-\u{1FFFF}\u{2600}-\u{27BF}\u{2B50}\u{2700}-\u{27BF}\u{1F300}-\u{1F5FF}\u{1F600}-\u{1F64F}\u{1F680}-\u{1F6FF}\u{1F900}-\u{1F9FF}\u{203C}\u{2049}\u{2122}\u{2139}\u{2190}-\u{2199}\u{21A9}-\u{21AA}\u{231A}-\u{231B}\u{23E9}-\u{23F3}\u{23F8}-\u{23FA}\u{24C2}\u{25AA}-\u{25AB}\u{25B6}\u{25C0}\u{25FB}-\u{25FE}\u{2702}\u{2705}\u{2708}-\u{270D}\u{270F}-\u{2712}\u{2714}\u{2716}\u{271D}\u{271F}-\u{2721}\u{2728}\u{2733}-\u{2734}\u{2747}\u{274C}\u{274E}\u{2753}-\u{2755}\u{2757}\u{2763}-\u{2764}\u{2795}-\u{2797}\u{27A1}\u{27B0}\u{2934}-\u{2935}\u{2B05}-\u{2B07}\u{2B1B}-\u{2B1C}\u{2B55}\u{3030}\u{FE00}-\u{FE0F}\u{FE30}-\u{FE4F}\u{1F1E6}-\u{1F1FF}]/u;

const browser = await chromium.launch({ executablePath: '/usr/bin/chromium', headless: true, args: ['--no-sandbox','--disable-gpu'] });
for (const r of routes) {
  const page = await browser.newPage();
  try {
    await page.goto(`http://localhost:3004${r}`, { waitUntil: 'domcontentloaded', timeout: 45000 });
    await page.waitForTimeout(2500);
    const html = await page.content();
    const m = html.match(emoji);
    console.log(r, '->', m ? m.length : 0, 'emoji' + (m && m.length ? ' (sample: ' + [...new Set(m)].slice(0,6).map(s => 'U+' + s.codePointAt(0).toString(16).toUpperCase()).join(', ') + ')' : ''));
  } catch (e) {
    console.log(r, 'FAIL', e.message.slice(0, 120));
  } finally {
    await page.close();
  }
}
await browser.close();
console.log('DONE');
