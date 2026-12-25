// The planner's check of the goal's tiles on the screen: what the page shows against the stage
// view's answer, asked apart, and how long a flow with places and a goal takes to its first figures.
//   node verify_screen.mjs http://127.0.0.1:8831      (serve.py running there)
import { chromium } from '/opt/npm-tools/node_modules/playwright/index.mjs';
const BASE = process.argv[2], KEY = 'sample-screen-reader'; // made up, of serve.py
let ok = true;
const say = (what, good, more = '') => { ok &&= good; console.log((good ? 'ok   ' : 'FAIL ') + what + (more ? ' ' + more : '')); };
const browser = await chromium.launch({ headless: true, executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-background-networking'] });
const route = async (url) => (await fetch(url, { headers: { 'X-API-Key': KEY } })).json();
const number = (text) => Number(text.replace(/[^\d.-]/g, ''));

async function opened(hash) {
  const context = await browser.newContext({ viewport: { width: 1336, height: 960 }, locale: 'en-US' });
  await context.addInitScript((key) => sessionStorage.setItem('truejoin-console-key', key), KEY);
  const page = await context.newPage();
  page.asked = []; page.wrong = [];
  page.on('request', (r) => r.url().includes('/flows/') && page.asked.push(r.url()));
  page.on('pageerror', (e) => page.wrong.push(String(e)));
  const start = Date.now();
  await page.goto(`${BASE}/ui${hash}`);
  await page.waitForFunction(() => [...document.querySelectorAll('.flow-tile h3')].some((h) => /^(Reached|New in)/.test(h.textContent)) && [...document.querySelectorAll('.flow-tile .big')].every((b) => b.textContent.trim() !== ''), null, { timeout: 20000 });
  page.took = (Date.now() - start) / 1000;
  return page;
}
const tiles = (page) => page.evaluate(() => [...document.querySelectorAll('.flow-tile')].map((t) => ({ title: t.querySelector('h3').textContent, big: t.querySelector('.big').textContent, of: t.querySelector('.of')?.textContent || '', line: !!t.querySelector('svg') })));

for (const [flow, goal, measure] of [['supply-chain', 'delivered', 'amount'], ['lead-to-payment', 'paid', 'amount']]) {
  const page = await opened(`#flows/${flow}`);
  const shown = await tiles(page);
  const asked = page.asked.find((u) => u.includes('/metrics') && u.includes('by=stage'));
  say(`${flow} by place: the stage view is read too`, !!asked && page.asked.some((u) => u.includes('/metrics') && u.includes('by=place')));
  const told = (await route(asked)).goal;
  const reached = shown.find((t) => t.title === `Reached ${goal}`), before = shown.find((t) => t.title === `Before ${goal}: ${measure}`);
  say(`${flow}: the tile "Reached ${goal}" shows the route's reached`, !!reached && number(reached.big) === told.reached.value && reached.of.includes('30 days'), `${reached?.big} ${reached?.of} | route ${JSON.stringify(told.reached)}`);
  say(`${flow}: the tile "Before ${goal}: ${measure}" shows the route's waiting`, !!before && number(before.big) === told.waiting[measure].value && !before.line, `${before?.big} | route ${JSON.stringify(told.waiting[measure])}`);
  say(`${flow}: four tiles, the old two gone`, shown.length === 4 && !shown.some((t) => /^New in|whole flow/.test(t.title)), shown.map((t) => t.title).join(' · '));
  // a week picked: the tile is that week's
  await page.waitForSelector('.flow-weeks button[data-week="4"]', { timeout: 20000 });
  const before_week = page.asked.length;
  await page.click('.flow-weeks button[data-week="4"]');
  await page.waitForFunction(() => [...document.querySelectorAll('.flow-tile .of')].some((o) => o.textContent.includes('week')), null, { timeout: 15000 });
  const week = page.asked.slice(before_week).find((u) => u.includes('/metrics') && u.includes('by=stage'));
  const then = (await tiles(page)).find((t) => t.title === `Reached ${goal}`);
  const at = week ? (await route(week)).goal : null;
  say(`${flow}: a week picked, the tile is that week's reached`, !!at && number(then.big) === at.reached.value, `${then?.big} ${then?.of} | route ${JSON.stringify(at?.reached)}`);
  await page.click('input[name="flow-view"][value="stage"]');
  await page.waitForTimeout(1500);
  const by_stage = (await tiles(page)).find((t) => t.title === `Reached ${goal}`);
  say(`${flow}: the same tile by stages`, by_stage?.big === then.big, `${by_stage?.big}`);
  const twice = page.asked.filter((u, i) => page.asked.indexOf(u) !== i);
  say(`${flow}: no address asked twice, no page error`, twice.length === 0 && page.wrong.length === 0, `${page.asked.length} requests; ${twice.length} twice`);
  await page.context().close();
}
const none = await opened('#flows/fifty-steps');
const plain = await tiles(none);
say('fifty-steps (no goal): the tiles it had', plain.some((t) => /^New in/.test(t.title)) && !plain.some((t) => /^Reached|^Before/.test(t.title)), plain.map((t) => t.title).join(' · '));
await none.context().close();
const took = [];
for (let i = 0; i < 7; i++) { const page = await opened('#flows/supply-chain'); took.push(page.took); await page.context().close(); }
console.log(`first figures of supply-chain by place with its goal (two reads), seven visits: ${took.map((s) => s.toFixed(2)).join(' ')} s; slowest ${Math.max(...took).toFixed(2)} s`);
console.log('   (measured, not a threshold written before: the written one is for fifty stages, 2 s)');
await browser.close();
console.log(ok ? 'all held' : 'NOT ALL HELD');
