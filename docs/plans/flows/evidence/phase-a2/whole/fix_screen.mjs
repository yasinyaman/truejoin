// The screen's findings of phase A2, before and after their fix: the customer world's flow is
// certified anew by command while its page is open.
//   node fix_screen.mjs <port> <folder of serve.py>/<port> <truejoin of the checkout> <checkout>
// Made-up sample keys of serve.py.
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
const { chromium } = await import('/opt/npm-tools/node_modules/playwright/index.mjs');
const [port, folder, truejoin, checkout] = process.argv.slice(2);
const site = `http://127.0.0.1:${port}`, first = readFileSync(`${folder}/customer-0.yaml`, 'utf8');
let wrong = 0;
const said = (ok, what) => { wrong += !ok; console.log(`${ok ? 'right' : 'WRONG'}  ${what}`); };
function certify(text) {
  writeFileSync(`${folder}/anew.yaml`, text);
  execFileSync(truejoin, ['flow', '-c', 'config.yaml', 'certify', '-d', 'customer', '-f', `${folder}/anew.yaml`, '--by', 'mehmet'], { cwd: folder, stdio: 'pipe', env: { ...process.env, APP_ENV: 'development', PYTHONPATH: checkout, TRUEJOIN_SECRET_KEY: 'sample-secret-for-the-screen-only-0000' } });
}
// One place renamed: another definition, whose place the open page has never heard of.
const renamed = (to) => first.replaceAll(/place: cash$/gm, `place: ${to}`).replaceAll(/^( +)cash:/gm, `$1${to}:`);
const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
async function open(key) {
  const page = await (await browser.newContext({ viewport: { width: 1336, height: 960 }, locale: 'en-US' })).newPage();
  page.wrong = [];
  page.on('pageerror', (e) => page.wrong.push(String(e).slice(0, 90)));
  await page.addInitScript((k) => sessionStorage.setItem('truejoin-console-key', k), key);
  await page.goto(`${site}/ui#flows/lead-to-payment`);
  await page.waitForSelector('.flow-weeks table');
  return page;
}
const digest = async () => (await (await fetch(`${site}/api/v1/flows/lead-to-payment?database=customer`, { headers: { 'X-API-Key': 'sample-screen-admin' } })).json()).digest;
const shows = (page) => page.evaluate(() => ({ head: document.querySelector('.flow-head')?.innerText.replace(/\s+/g, ' '), boxes: [...document.querySelectorAll('.flow-place')].map((b) => b.dataset.place), rows: [...document.querySelectorAll('.flow-weeks tbody th')].map((t) => t.innerText), status: document.getElementById('flows-status').innerText, inert: [...document.querySelectorAll('#view-flows [inert], #view-flows[inert]')].length }));
// Both views were read as the page opened (the goal is the stage view's): nothing is asked, and one
// definition, the old one, goes on being shown whole.
async function whole(page, what) {
  const seen = await shows(page);
  said(seen.head.includes('562437c8085e') && seen.boxes.includes('cash') && seen.rows.join() === seen.boxes.join() && !page.wrong.length, `${what}: head "${seen.head}"; boxes ${seen.boxes}; rows ${seen.rows}; errors ${JSON.stringify(page.wrong)}`);
}
async function held(page, place, what) {
  const now = await digest(), seen = await shows(page);
  said(seen.head?.includes(now) && seen.head.includes('mehmet') && seen.boxes.includes(place) && seen.rows.join() === seen.boxes.join() && !seen.inert && !page.wrong.length, `${what}: served ${now}; head "${seen.head}"; boxes ${seen.boxes}; rows ${seen.rows}; status "${seen.status}"; inert ${seen.inert}; errors ${JSON.stringify([...new Set(page.wrong)])}`);
}
for (const [n, what, act] of [
  [1, 'another unit asked', (p) => p.click('[name="flow-unit"][value="months"]')],
  [2, 'another window asked', async (p) => { const i = p.locator('.flow-window input').first(); const d = new Date(Date.now() - 12 * 864e5).toISOString().slice(0, 10); await i.fill(d); }],
  [3, 'the stages asked, and the places again', async (p) => { await p.click('[name="flow-view"][value="stage"]'); await p.waitForTimeout(3000); await p.click('[name="flow-view"][value="place"]'); }],
  [4, 'while the weeks are played', null],
  [5, 'a box moved and saved', null],
]) {
  certify(first);
  const page = await open(n === 5 ? 'sample-screen-admin' : 'sample-screen-reader');
  if (n === 4) await page.click('text=Play the weeks');
  if (n === 5) { await page.click('text=Arrange'); await page.focus('.flow-place[data-place="gone"]').catch(() => {}); await page.keyboard.press('ArrowLeft'); }
  certify(renamed(`till${n}`));
  if (n === 5) await page.click('text=Save positions');
  else if (act) await act(page).catch((e) => page.wrong.push(String(e).slice(0, 90)));
  await page.waitForTimeout(n === 4 ? 14000 : 6000);
  if (n === 3) await whole(page, what);
  else await held(page, `till${n}`, what);
  await page.context().close();
}
certify(first);
const page = await open('sample-screen-reader');
const asked = [];
page.on('request', (r) => r.url().includes('/api/') && asked.push(new URL(r.url()).pathname));
await page.evaluate(() => { location.hash = '#flows/..'; });
await page.waitForTimeout(1500);
said(!asked.some((a) => !a.startsWith('/api/v1/flows')), `#flows/.. asked ${JSON.stringify([...new Set(asked)])}, says "${await page.evaluate(() => document.querySelector('#view-flows').innerText.replace(/\s+/g, ' ').slice(-90))}"`);
await page.evaluate(() => { location.hash = '#constructor/x'; });
await page.waitForTimeout(800);
said(!page.wrong.length, `#constructor/x: errors ${JSON.stringify(page.wrong)}`);
console.log(`${wrong} wrong`);
await browser.close();
