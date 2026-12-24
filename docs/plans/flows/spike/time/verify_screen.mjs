// The planner's check of windows and units on the screen, in a browser on the real server, with
// inputs of its own: what the page shows is asked of the routes apart, for windows worked out here.
//   node verify_screen.mjs http://127.0.0.1:8851        (serve.py running there, PostgreSQL)
import { chromium } from '/opt/npm-tools/node_modules/playwright/index.mjs';
const BASE = process.argv[2], KEY = 'sample-screen-reader'; // made up, of serve.py
let ok = true;
const say = (what, good, more = '') => { ok &&= good; console.log((good ? 'ok   ' : 'FAIL ') + what + (more ? ' ' + more : '')); };
const browser = await chromium.launch({ headless: true, executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-background-networking'] });
const route = async (path) => (await fetch(`${BASE}/api/v1${path}`, { headers: { 'X-API-Key': KEY } })).json();
const pad = (n) => String(n).padStart(2, '0');
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const at = (d) => `${iso(d)}T00:00:00`;
const days = (d, n) => { const c = new Date(d); c.setDate(c.getDate() + n); return c; };
// a month back: the same day, or the month's last where it has none (the trial's rule, written here again)
const monthsBack = (d, n) => { const m = d.getFullYear() * 12 + d.getMonth() - n, y = Math.floor(m / 12), mo = m - y * 12; return new Date(y, mo, Math.min(d.getDate(), new Date(y, mo + 1, 0).getDate())); };

const context = await browser.newContext({ viewport: { width: 1336, height: 960 }, locale: 'en-US' });
await context.addInitScript((k) => sessionStorage.setItem('truejoin-console-key', k), KEY);
const page = await context.newPage();
const wrong = [], asked = [];
page.on('pageerror', (e) => wrong.push(String(e)));
page.on('request', (r) => r.url().includes('/flows/') && asked.push(r.url().split('/api/v1')[1]));
const FLOW = 'supply-chain', DB = 'supply';
await page.goto(`${BASE}/ui#flows/${FLOW}`);
await page.waitForSelector('.flow-weeks tbody tr', { timeout: 20000 });
await page.waitForTimeout(1500);
const table = () => page.evaluate(() => Object.fromEntries([...document.querySelectorAll('.flow-weeks tbody tr')].map((tr) => [tr.querySelector('th, td').textContent.trim(), [...tr.querySelectorAll('td[data-week]')].map((b) => b.textContent.trim())])));
const tiles = () => page.evaluate(() => [...document.querySelectorAll('.flow-tile')].map((t) => `${t.querySelector('h3').textContent} | ${t.querySelector('.big').textContent} | ${t.querySelector('.of')?.textContent || ''}`));
const settled = () => page.waitForFunction(() => document.querySelectorAll('.flow-weeks tbody tr').length > 0 && document.querySelectorAll('.flow-weeks tbody td[data-week]').length > 0 && ![...document.querySelectorAll('.flow-weeks tbody td[data-week]')].some((b) => b.textContent.trim() === ''), null, { timeout: 20000 }).then(() => page.waitForTimeout(700));

// the default: thirty days that end with today
const today = new Date(); today.setHours(0, 0, 0, 0);
const end = days(today, 1), start = days(end, -30);
const first = asked.find((u) => u.includes('/metrics'));
say('the default window ends with today and is thirty days', first.includes(`from=${encodeURIComponent(at(start))}`) || first.includes(`from=${at(start)}`), first.slice(0, 130));

async function held(unit, windows, label) {
  const shown = await table();
  let differ = 0, cells = 0;
  for (const [n, [from, to]] of windows.entries()) {
    const apart = await route(`/flows/${FLOW}/metrics?database=${DB}&by=place&from=${at(from)}&to=${at(to)}`);
    for (const [place, row] of Object.entries(shown)) { cells++; if (String(apart.stock[place]?.value ?? 0) !== row[n]) differ++; }
  }
  say(`${label}: the table's ${cells} cells are /metrics' standing at each bucket's end, asked apart`, differ === 0 && cells === 8 * Object.keys(shown).length, `${differ} differ`);
}
await held('weeks', [...Array(8)].map((_, k) => [days(end, -7 * (8 - k)), days(end, -7 * (7 - k))]), 'weeks, the last 30 days');

await page.check('[name="flow-unit"][value="days"]');
await settled();
await held('days', [...Array(8)].map((_, k) => [days(end, -(8 - k)), days(end, -(7 - k))]), 'days');

await page.check('[name="flow-unit"][value="months"]');
await settled();
await held('months', [...Array(8)].map((_, k) => [monthsBack(end, 8 - k), monthsBack(end, 7 - k)]), 'months, counted back from tomorrow');
say('the title and the play control follow the unit', await page.evaluate(() => /month/i.test(document.querySelector('.flow-weeks').textContent)));

// a window of my own, typed by the keyboard: the whole of last month
const lastEnd = new Date(today.getFullYear(), today.getMonth(), 0), lastStart = new Date(lastEnd.getFullYear(), lastEnd.getMonth(), 1);
const dates = page.locator('.flow-window input[type="date"]');
await dates.nth(0).fill(iso(lastStart));
await dates.nth(1).fill(iso(lastEnd));
await dates.nth(1).press('Tab');
await settled();
const monthEnd = days(lastEnd, 1);
const whole = await route(`/flows/${FLOW}/metrics?database=${DB}&by=place&from=${at(lastStart)}&to=${at(monthEnd)}`);
const stage = await route(`/flows/${FLOW}/metrics?database=${DB}&by=stage&from=${at(lastStart)}&to=${at(monthEnd)}`);
const shownTiles = await tiles();
const number = (t) => Number(t.split(' | ')[1].replace(/[^\d.-]/g, ''));
say('last month set by typing: the first tile is /metrics\' count for it, the goal tiles the stage view\'s', number(shownTiles[0]) === whole.counted.value && number(shownTiles[1]) === stage.goal.reached.value && number(shownTiles[3]) === stage.goal.waiting.amount.value, shownTiles.join('  ·  '));
await held('months', [...Array(8)].map((_, k) => [monthsBack(monthEnd, 8 - k), monthsBack(monthEnd, 7 - k)]), 'months, the window ending with a month: whole calendar months');
const names = await page.evaluate(() => [...document.querySelectorAll('.flow-weeks thead th')].map((th) => th.textContent.trim()).filter(Boolean));
say('whole calendar months are named by the month', names.slice(-8).every((n) => /^[A-Z][a-z]{2}$/.test(n)), names.slice(-8).join(' '));

// back, and nothing asked twice
await page.click('text=Last 30 days');
await settled();
await page.check('[name="flow-unit"][value="weeks"]');
await settled();
const twice = asked.filter((u, i) => asked.indexOf(u) !== i);
say('back to the last 30 days and to weeks: no address was asked twice', twice.length === 0, `${asked.length} asked; twice: ${twice.slice(0, 2).join(' ')}`);
await held('weeks', [...Array(8)].map((_, k) => [days(end, -7 * (8 - k)), days(end, -7 * (7 - k))]), 'weeks again');

// a window that is none
const before = asked.length;
await dates.nth(0).fill(iso(days(today, 3)));
await dates.nth(0).press('Tab');
await page.waitForTimeout(800);
say('a start after the end, or after today, asks nothing', asked.length === before, `${asked.length - before} asked`);
say('no page error', wrong.length === 0, wrong.slice(0, 2).join(' | '));
await browser.close();
console.log(ok ? 'all held' : 'NOT ALL HELD');
