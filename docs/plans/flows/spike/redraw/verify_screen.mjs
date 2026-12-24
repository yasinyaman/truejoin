// The planner's check of arranging, in a browser on the real server, with inputs of its own:
// what the screen saves is asked of the route apart; a reader is shown the result and no control.
//   node verify_screen.mjs http://127.0.0.1:8841        (serve.py running there, PostgreSQL)
import { chromium } from '/opt/npm-tools/node_modules/playwright/index.mjs';
const BASE = process.argv[2], READER = 'sample-screen-reader', ADMIN = 'sample-screen-admin'; // made up, of serve.py
let ok = true;
const say = (what, good, more = '') => { ok &&= good; console.log((good ? 'ok   ' : 'FAIL ') + what + (more ? ' ' + more : '')); };
const browser = await chromium.launch({ headless: true, executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-background-networking'] });
const root = '/api/v1';
const route = async (path, key = ADMIN, init = {}) => {
  const answer = await fetch(`${BASE}${root}${path}`, { ...init, headers: { 'X-API-Key': key, 'Content-Type': 'application/json' } });
  return [answer.status, await answer.json().catch(() => null)];
};
async function opened(key, hash) {
  const context = await browser.newContext({ viewport: { width: 1336, height: 960 }, locale: 'en-US' });
  await context.addInitScript((k) => sessionStorage.setItem('truejoin-console-key', k), key);
  const page = await context.newPage();
  page.wrong = []; page.sent = [];
  page.on('pageerror', (e) => page.wrong.push(String(e)));
  page.on('request', (r) => ['PUT', 'DELETE'].includes(r.method()) && page.sent.push(`${r.method()} ${r.postData() || ''}`));
  await page.goto(`${BASE}/ui${hash}`);
  await page.waitForSelector('.flow-place', { timeout: 20000 });
  await page.waitForTimeout(1500);
  return page;
}
const cells = (page) => page.evaluate(() => Object.fromEntries([...document.querySelectorAll('.flow-place')].map((g) => { const r = g.querySelector('.flow-box').getBoundingClientRect(); return [g.dataset.place, [Math.round(r.x), Math.round(r.y)]]; })));
const over = (at) => { const seen = new Set(); let n = 0; for (const xy of Object.values(at)) { const k = xy.join(); if (seen.has(k)) n++; seen.add(k); } return n; };
const controls = (page) => page.evaluate(() => [...document.querySelectorAll('cds-button, button')].map((b) => b.textContent.trim()).filter((t) => ['Arrange', 'Save positions', 'As certified'].includes(t)));

const FLOW = 'lead-to-payment', DB = 'customer';
await route(`/flows/${FLOW}/layout?database=${DB}`, ADMIN, { method: 'DELETE' });
const [, certified] = await route(`/flows/${FLOW}?database=${DB}`);

// a reader
const reader = await opened(READER, `#flows/${FLOW}`);
say('a reader is shown no control for arranging', (await controls(reader)).length === 0);
const [status] = await route(`/flows/${FLOW}/layout?database=${DB}`, READER, { method: 'PUT', body: JSON.stringify({ place_positions: { offer: [0, 960] } }) });
say("and the route refuses the reader's own PUT", status === 403, String(status));
const readerBefore = await cells(reader);

// an administrator moves a place down by keys, and saves
const admin = await opened(ADMIN, `#flows/${FLOW}`);
say('an administrator is shown Arrange alone until it is pressed', (await controls(admin)).join() === 'Arrange');
await admin.click('text=Arrange');
await admin.focus('[data-place="offer"]');
const label = await admin.getAttribute('[data-place="offer"]', 'aria-label');
await admin.keyboard.press('ArrowDown');
await admin.keyboard.press('ArrowDown');
const moved = await admin.getAttribute('[data-place="offer"]', 'aria-label');
say('two presses of the down arrow move the place two rows, and its name says so', label !== moved && /row 3/.test(moved), `${label} → ${moved}`);
say('nothing is sent before Save positions', admin.sent.length === 0);
await admin.click('text=Save positions');
await admin.waitForFunction(() => ![...document.querySelectorAll('cds-button')].some((b) => b.textContent.trim() === 'Save positions'), null, { timeout: 15000 });
const sent = admin.sent.map((s) => s.slice(0, 120));
const [, saved] = await route(`/flows/${FLOW}?database=${DB}`);
const was = certified.place_positions.offer, now = saved.place_positions.offer;
say('one PUT, saying only the place that moved', admin.sent.length === 1 && Object.keys(JSON.parse(admin.sent[0].slice(4)).place_positions).join() === 'offer' && !JSON.parse(admin.sent[0].slice(4)).positions, sent.join(' | '));
say("the route, asked apart: the place is two lanes lower, the others where they were certified", now[0] === was[0] && now[1] === was[1] + 240 && Object.keys(certified.place_positions).every((p) => p === 'offer' || String(saved.place_positions[p]) === String(certified.place_positions[p])), `${was} → ${now}`);
say('the certification and the digest are what they were', saved.digest === certified.digest && JSON.stringify(saved.certified || saved.certification) === JSON.stringify(certified.certified || certified.certification));

// the reader opens the page again
const again = await opened(READER, `#flows/${FLOW}`);
const readerAfter = await cells(again);
say('the reader, opening the page again, sees the place lower and the others in their columns', readerAfter.offer[1] > readerBefore.offer[1] && readerAfter.offer[0] === readerBefore.offer[0] && over(readerAfter) === 0, `${readerBefore.offer} → ${readerAfter.offer}`);

// by pointer: onto a taken cell it goes back, onto a free one it stays
await admin.click('text=Arrange');
const at = await cells(admin);
const box = async (name) => (await admin.locator(`[data-place="${name}"] .flow-box`).boundingBox());
const names = Object.keys(at);
const from = await box(names[0]), taken = await box(names[1]);
await admin.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
await admin.mouse.down();
await admin.mouse.move(taken.x + taken.width / 2, taken.y + taken.height / 2, { steps: 8 });
await admin.mouse.up();
const back = await cells(admin);
say('dragged onto a taken cell, a box goes back; no two share a cell', String(back[names[0]]) === String(at[names[0]]) && over(back) === 0);
await admin.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
await admin.mouse.down();
await admin.mouse.move(from.x + from.width / 2, from.y + from.height / 2 + (taken.height + 60) * 3, { steps: 8 });
await admin.mouse.up();
const dropped = await cells(admin);
say('dragged down onto a free cell, it stays there', dropped[names[0]][1] > at[names[0]][1] && over(dropped) === 0, `${at[names[0]]} → ${dropped[names[0]]}`);
await admin.click('text=Cancel');
const cancelled = await cells(admin);
say('Cancel puts it back and sends nothing', String(cancelled[names[0]]) === String(at[names[0]]) && admin.sent.length === 1);

// eight savings at once on the real server
const stages = Object.keys(certified.positions);
const low = Math.max(...Object.values(certified.positions).map((p) => p[1])) + 1200;
const answers = await Promise.all(stages.map((s, n) => route(`/flows/${FLOW}/layout?database=${DB}`, ADMIN, { method: 'PUT', body: JSON.stringify({ positions: { [s]: [certified.positions[s][0], low + 120 * n] } }) })));
const [, final] = await route(`/flows/${FLOW}?database=${DB}`);
const done = answers.map(([code]) => code);
say(`${stages.length} savings at once on the real server: every one answered 200 is kept`, stages.every((s, n) => done[n] !== 200 || final.positions[s][1] === low + 120 * n) && done.every((c) => c === 200 || c === 429), done.join(' '));

// taken back
await admin.reload();
await admin.waitForSelector('.flow-place');
await admin.click('text=Arrange');
await admin.click('text=As certified');
await admin.waitForTimeout(600);
say('As certified asks first: nothing is sent yet', admin.sent.length === 1);
await admin.keyboard.press('Tab');
const confirm = admin.locator('cds-modal[open] cds-modal-footer-button, cds-modal[open] cds-button').last();
await confirm.click();
await admin.waitForFunction(() => ![...document.querySelectorAll('cds-button')].some((b) => b.textContent.trim() === 'Save positions'), null, { timeout: 15000 });
const [, restored] = await route(`/flows/${FLOW}?database=${DB}`);
say('confirmed: one DELETE, and the route gives the certified positions again', admin.sent.filter((s) => s.startsWith('DELETE')).length === 1 && JSON.stringify(restored.positions) === JSON.stringify(certified.positions) && JSON.stringify(restored.place_positions) === JSON.stringify(certified.place_positions));
say('no page error in any of it', admin.wrong.length + reader.wrong.length + again.wrong.length === 0, admin.wrong.slice(0, 2).join(' | '));
await browser.close();
console.log(ok ? 'all held' : 'NOT ALL HELD');
