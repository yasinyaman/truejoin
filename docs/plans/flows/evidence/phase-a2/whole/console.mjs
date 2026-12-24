// The whole console beside the Flows screen, on setup.py's server (127.0.0.1:8891), as five callers
// and in two languages: policy violations, script errors, failed requests, what each is shown.
//   node docs/plans/flows/evidence/phase-a2/whole/console.mjs
import { fileURLToPath } from 'node:url';
const { chromium } = await import(`${process.env.PLAYWRIGHT || '/opt/npm-tools/node_modules/playwright'}/index.mjs`);
const HERE = fileURLToPath(new URL('.', import.meta.url));
const KEYS = { chief: 'sys-chief-key-0000000000006', dpo: 'sys-dpo-key-000000000000002', analyst: 'sys-analyst-key-00000000003', tenant_a: 'sys-tenant-a-key-0000000001', asker: 'sys-query-only-key-00000005' }; // made up
const PLACES = ['#query', '#catalog', '#flows', '#flows/supply-chain', '#flows/lead-to-payment', '#flows/nosuch', '#admin/databases', '#admin/keys', '#admin/users', '#admin/audit', '#admin/settings', '#docs/guide-flows'];
const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
for (const [who, key] of Object.entries(KEYS)) for (const locale of who === 'chief' ? ['en-US', 'tr-TR'] : ['en-US']) {
  const page = await (await browser.newContext({ viewport: { width: 1336, height: 960 }, locale })).newPage();
  const wrong = [], failed = [];
  page.on('pageerror', (e) => wrong.push(String(e)));
  page.on('response', (r) => r.status() >= 400 && failed.push(`${r.status()} ${new URL(r.url()).pathname}`));
  await page.addInitScript((k) => { sessionStorage.setItem('truejoin-console-key', k); window.broken = []; document.addEventListener('securitypolicyviolation', (e) => window.broken.push(`${e.violatedDirective} ${e.blockedURI}`)); }, key);
  await page.goto('http://127.0.0.1:8891/ui'); await page.waitForTimeout(2500);
  console.log(`# ${who} ${locale}`);
  for (const place of PLACES) {
    failed.length = 0;
    await page.evaluate((h) => { location.hash = h; }, place);
    await page.waitForTimeout(2200);
    const seen = await page.evaluate(() => { const v = [...document.querySelectorAll('[id^="view-"]')].filter((e) => e.getClientRects().length); return v.map((e) => `${e.id}: ${e.innerText.replace(/\s+/g, ' ').trim().slice(0, 130)}`).join(' | '); });
    console.log(`  ${place} -> ${await page.evaluate(() => location.hash)} ${seen}${failed.length ? `  [${[...new Set(failed)].join(', ')}]` : ''}`);
    if (who === 'chief' && place === '#flows/supply-chain') await page.screenshot({ path: `${HERE}flows-${locale.slice(0, 2)}.png` });
  }
  console.log(`  policy violations ${JSON.stringify(await page.evaluate(() => window.broken))}; script errors ${JSON.stringify(wrong)}`);
  await page.context().close();
}
await browser.close();
