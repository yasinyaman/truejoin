// The flow screen's pictures, taken from the running servers of serve.py: one as it is, one with
// --least 3 (figures held back), one with --none (no certified flow). The browser asks for less
// motion, so that the dots stand still and two runs give the same picture.
//   node shots.mjs [out folder] [http://127.0.0.1:8811] […:8812] […:8813]
// ONLY=arranging (a part of a name; several with a comma between) takes those alone. The arranging ones are an administrator's.
import { mkdirSync } from 'node:fs';
const { chromium } = await import(`${process.env.PLAYWRIGHT || '/opt/npm-tools/node_modules/playwright'}/index.mjs`);
const [out = new URL('../../evidence/screen/', import.meta.url).pathname, site = 'http://127.0.0.1:8811', least = 'http://127.0.0.1:8812', none = 'http://127.0.0.1:8813'] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-background-networking'] });
const weeks = (page) => page.waitForSelector('.flow-weeks table');
const unit = async (page, name) => {
  await weeks(page);
  await page.click(`[name="flow-unit"][value="${name}"]`);
  await page.waitForFunction((name) => document.querySelector('.flow-weeks').dataset.unit === name, name);
};
// A window of one's own by the days it is away from today: 0 is today.
const own = async (page, first, last) => {
  await weeks(page);
  const day = (back) => { const at = new Date(); at.setDate(at.getDate() - back); return `${at.getFullYear()}-${String(at.getMonth() + 1).padStart(2, '0')}-${String(at.getDate()).padStart(2, '0')}`; };
  await page.fill('.flow-window input >> nth=0', day(first));
  await page.fill('.flow-window input >> nth=1', day(last));
  await page.waitForSelector('.flow-window cds-button');
  await weeks(page);
};
const cases = {
  'supply-places': [site, '#flows/supply-chain/warehouse', weeks],
  'supply-stages': [site, '#flows/supply-chain/stored', weeks],
  'supply-week': [site, '#flows/supply-chain/warehouse', async (page) => {
    await weeks(page);
    await page.click('.flow-weeks button[data-week="4"]');
    await page.waitForSelector('.flow-weeks button.at[data-week="4"]');
  }],
  'by-months': [site, '#flows/supply-chain/warehouse', (page) => unit(page, 'months')],
  'by-days': [site, '#flows/supply-chain/warehouse', (page) => unit(page, 'days')],
  // Two weeks that ended ten days ago, and the seventh of the eight weeks up to them.
  'own-window': [site, '#flows/supply-chain/warehouse', async (page) => {
    await own(page, 23, 10);
    await page.click('.flow-weeks button[data-week="6"]');
    await page.waitForSelector('.flow-weeks button.at[data-week="6"]');
  }],
  'customer-places': [site, '#flows/lead-to-payment/gone', weeks],
  'held-back': [least, '#flows/supply-chain/warehouse', weeks],
  'none-certified': [none, '#flows', (page) => page.waitForSelector('.flow-notice ol')],
  // A box moved by one key, and not yet saved.
  'arranging': [site, '#flows/lead-to-payment/order', async (page) => {
    await weeks(page);
    await page.click('text=Arrange');
    await page.mouse.move(0, 0);
    await page.keyboard.press('ArrowDown');
    await page.waitForFunction(() => document.querySelector('[data-place="order"]').getAttribute('aria-label').endsWith('row 2'));
  }, 'sample-screen-admin'],
};
for (const [name, [base, hash, ready, key = 'sample-screen-reader']] of Object.entries(cases).filter(([name]) => (process.env.ONLY || '').split(',').some((part) => name.includes(part)))) {
  for (const width of [1336, 412]) {
    for (const colorScheme of ['light', 'dark']) {
      const context = await browser.newContext({ viewport: { width, height: 900 }, colorScheme, reducedMotion: 'reduce', locale: 'en-US' });
      const page = await context.newPage();
      await page.addInitScript((key) => sessionStorage.setItem('truejoin-console-key', key), key); // made up, of serve.py
      await page.goto(`${base}/ui${hash}`);
      await ready(page);
      await page.waitForTimeout(1200); // the picked place's stages
      // The window as high as the page, so that the side panel, which is a window high, is too.
      const high = await page.evaluate(() => document.documentElement.scrollHeight);
      await page.setViewportSize({ width, height: Math.max(width > 720 ? 700 : 900, high) });
      await page.waitForTimeout(300);
      const file = `${name}-${width}-${colorScheme}.png`;
      await page.screenshot({ path: `${out}/${file}` });
      console.log(file);
      await context.close();
    }
  }
}
await browser.close();
