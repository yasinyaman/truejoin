// Measures windows and buckets on the flow screen against `time` in bench/flows/thresholds.yaml,
// and tries what the four thresholds do not say. serve.py has to be running (and one with
// --least 3 on the second port, for the figures held back).
//   node time.mjs [http://127.0.0.1:8811] [http://127.0.0.1:8812]
// Every window is worked out here, a month's too, and each figure is asked of /metrics for its
// own window: neither the page's requests nor /history are what the page is held to.
// Playwright from PLAYWRIGHT (a node_modules/playwright folder), Chrome from CHROME.
import { readFileSync } from 'node:fs';
import os from 'node:os';
const { chromium } = await import(`${process.env.PLAYWRIGHT || '/opt/npm-tools/node_modules/playwright'}/index.mjs`);
const [site = 'http://127.0.0.1:8811', least = 'http://127.0.0.1:8812'] = process.argv.slice(2);
const READER = 'sample-screen-reader', ADMIN = 'sample-screen-admin'; // made up, of serve.py
const part = readFileSync(new URL('../../../../../bench/flows/thresholds.yaml', import.meta.url), 'utf8').split(/^time:$/m)[1];
const limits = Object.fromEntries([...part.matchAll(/^ {2}(\w+):\n {4}most: ([\d.]+)/gm)].map((m) => [m[1], Number(m[2])]));
const browser = await chromium.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-background-networking'] });
console.log(`Chrome ${browser.version()}, headless, 1336 x 960, no GPU; ${os.cpus().length} cores (${os.cpus()[0].model}); not the owner's machine`);
let kept = true;
function said(name, value, how) {
  const held = value <= limits[name];
  kept &&= held;
  console.log(`${held ? 'held    ' : 'NOT HELD'} ${name}: ${value} (at most ${limits[name]}) ${how}`);
}
function tried(what, good, more = '') {
  kept &&= good;
  console.log(`${good ? 'ok      ' : 'FAILED  '} ${what}${more ? `: ${more}` : ''}`);
}

// -- days and months, worked out here

const now = new Date(), two = (n) => String(n).padStart(2, '0');
const TODAY = `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
const later = (day, by) => new Date(Date.parse(`${day}T00:00:00Z`) + by * 864e5).toISOString().slice(0, 10);
function monthsBack(day, n) {
  const [y, m, d] = day.split('-').map(Number), at = y * 12 + m - 1 - n, year = Math.floor(at / 12), month = at % 12;
  return `${year}-${two(month + 1)}-${two(Math.min(d, new Date(Date.UTC(year, month + 1, 0)).getUTCDate()))}`;
}
const back = { days: (end, n) => later(end, -n), weeks: (end, n) => later(end, -7 * n), months: monthsBack };
const windowOf = (first, last) => ({ from: first, to: later(last, 1) });
const bucketsOf = (unit, end) => Array.from({ length: 8 }, (_, i) => ({ from: back[unit](end, 8 - i), to: back[unit](end, 7 - i) }));
const UTC = (day, options) => new Date(`${day}T12:00:00Z`).toLocaleDateString('en-US', { timeZone: 'UTC', ...options });
const shortDay = (day) => UTC(day, { day: 'numeric', month: 'short' });
const nameOf = (unit, { from, to }) => (unit === 'months' && from.endsWith('-01') && to.endsWith('-01') ? UTC(from, { month: 'short' }) : shortDay(later(to, -1)));
const THIRTY = [later(TODAY, -29), TODAY];
// The month before last, whole: its eight buckets are calendar months. And 17 days that end at the
// start of a 31st, the last one passed: counted back from it, a month ends on its own last day.
const firstOf = `${TODAY.slice(0, 7)}-01`, CALENDAR = [monthsBack(firstOf, 2), later(monthsBack(firstOf, 1), -1)];
const the30th = Array.from({ length: 12 }, (_, n) => later(monthsBack(firstOf, n), -1)).find((last) => last.endsWith('-31')).replace(/31$/, '30');
const ODD = [later(the30th, -16), the30th];

// -- the page

const wrong = [];
async function visit(base, hash, { key = READER, ...options } = {}) {
  const context = await browser.newContext({ viewport: { width: 1336, height: 960 }, locale: 'en-US', ...options });
  const page = await context.newPage();
  page.asked = [];
  page.open = 0;
  const counts = (r) => r.url().includes('/api/v1/flows/');
  page.on('request', (r) => counts(r) && (page.open++, page.asked.push(r.url())));
  for (const end of ['requestfinished', 'requestfailed']) page.on(end, (r) => counts(r) && page.open--);
  page.on('pageerror', (e) => wrong.push(String(e)));
  page.on('console', (m) => m.text().startsWith('violation') && wrong.push(m.text()));
  await page.addInitScript((key) => {
    sessionStorage.setItem('truejoin-console-key', key);
    document.addEventListener('securitypolicyviolation', (e) => console.error(`violation ${e.violatedDirective}`));
  }, key);
  await page.goto(`${base}/ui${hash}`);
  await page.waitForSelector('.flow-place');
  await settled(page);
  return page;
}
// Nothing asked, and nothing about to be: longer than dates are waited for.
async function settled(page) {
  for (let quiet = 0; quiet < 7; quiet++) {
    await page.waitForTimeout(80);
    if (page.open) quiet = -1;
  }
}
const [FIRST, LAST] = [0, 1].map((n) => `.flow-window input >> nth=${n}`);
async function chooseWindow(page, [first, last]) {
  await page.fill(FIRST, first);
  await page.fill(LAST, last);
  await settled(page);
}
async function chooseUnit(page, unit) {
  await page.click(`[name="flow-unit"][value="${unit}"]`);
  await settled(page);
}
async function chooseView(page, view) {
  await page.click(`[name="flow-view"][value="${view}"]`);
  await settled(page);
}

// -- the routes, asked apart and each window once

const known = new Map();
function figures(base, [flow, database], by, { from, to }) {
  const url = `${base}/api/v1/flows/${flow}/metrics?database=${database}&by=${by}&from=${from}T00:00:00&to=${to}T00:00:00`;
  if (!known.has(url)) known.set(url, fetch(url, { headers: { 'X-API-Key': READER } }).then(async (r) => (r.ok ? r.json() : Promise.reject(new Error(`${r.status} ${await r.text()}`)))));
  return known.get(url);
}
const text = (f, percent) => (f.below ? `< ${f.below}` : f.value === null ? '–' : percent ? f.value.toLocaleString('en-US', { style: 'percent', maximumFractionDigits: 0 }) : f.value.toLocaleString('en-US', { maximumFractionDigits: 0 }));

const shownOn = (page) => page.evaluate(() => {
  const texts = (at, q) => [...at.querySelectorAll(q)].map((e) => e.textContent);
  return {
    stock: Object.fromEntries([...document.querySelectorAll('.flow-place')].map((g) => [g.dataset.place, g.querySelector('.flow-stock').textContent])),
    bars: Object.fromEntries([...document.querySelectorAll('.flow-place')].map((g) => [g.dataset.place, [g.querySelectorAll('.flow-bar').length, [...g.querySelectorAll('.flow-bar')].findIndex((b) => b.classList.contains('at')), g.querySelector('title').textContent.split('\n').find((l) => l.startsWith('Eight '))]])),
    moves: Object.fromEntries([...document.querySelectorAll('.flow-map .flow-count')].map((t) => [t.dataset.move, (t.querySelector('tspan') || t).textContent])),
    tiles: [...document.querySelectorAll('.flow-tile')].map((t) => [t.querySelector('.big').textContent, t.querySelector('.of')?.textContent || '', t.querySelector('svg')?.getAttribute('aria-label')]),
    heads: texts(document, '.flow-weeks thead button'),
    cells: [...document.querySelectorAll('.flow-weeks tbody tr')].map((r) => texts(r, 'td')),
    title: document.querySelector('.flow-weeks h3').textContent,
    picked: [document.querySelector('.flow-picked h3').textContent, ...texts(document, '.flow-picked dl dd').slice(0, 3)],
    dates: [...document.querySelectorAll('.flow-window input')].map((i) => i.value),
  };
});
const WORDS = { days: ['Eight days', 'on the day', 'Standing at the end of each day'], weeks: ['Eight weeks', 'in the week', 'Standing at the end of each week'], months: ['Eight months', 'in the month', 'Standing at the end of each month'] };

let compared = 0;
const differ = [];
async function hold(page, base, about, by, unit, [first, last], bucket = null) {
  const same = (what, shown, given) => {
    compared++;
    if (JSON.stringify(shown) !== JSON.stringify(given)) differ.push(`${about[0]} by ${by}, ${unit} up to ${last}${bucket === null ? '' : `, bucket ${bucket + 1}`}: ${what}: ${JSON.stringify(shown)} shown, ${JSON.stringify(given)} given`);
  };
  const windows = bucketsOf(unit, later(last, 1)), of = (window, view = by) => figures(base, about, view, window);
  const at = bucket === null ? windowOf(first, last) : windows[bucket];
  const given = await of(at), goal = (await of(at, 'stage')).goal, past = [], pastStage = [];
  for (const window of windows) {
    past.push(await of(window));
    pastStage.push(await of(window, 'stage'));
  }
  const shown = await shownOn(page), [eight, during, title] = WORDS[unit];
  const series = (list) => `${eight}: ${list.map((f) => text(f)).join(', ')}`;
  same('the dates', shown.dates, [first, last]);
  same('the title', shown.title, title);
  same('the heads', shown.heads, windows.map((w) => nameOf(unit, w)));
  same('the boxes', Object.keys(shown.stock), Object.keys(given.stock));
  Object.entries(given.stock).forEach(([name, figure], row) => {
    same(`stock of ${name}`, shown.stock[name], text(figure));
    same(`bars of ${name}`, shown.bars[name], [8, bucket ?? 7, series(past.map((p) => p.stock[name]))]);
    past.forEach((p, i) => same(`cell ${name} ${i + 1}`, shown.cells[row][i], text(p.stock[name])));
  });
  const moved = given.transitions.filter((t) => t.objects.below || t.objects.value);
  same('how many ribbons', Object.keys(shown.moves).length, moved.length);
  for (const t of moved) same(`${t.from} > ${t.to}`, shown.moves[`${t.from} ${t.to}`], text(t.objects));
  const [name] = shown.picked, long = Math.round((Date.parse(later(last, 1)) - Date.parse(first)) / 864e5);
  same('the picked', shown.picked, [name, text(given.stock[name]), text(given.inflow[name]), text(given.outflow[name])]);
  same('tile counted', shown.tiles[0], [text(given.counted), '', known2(series, past.map((p) => p.counted))]);
  same('tile reached', shown.tiles[1], [text(goal.reached), bucket === null ? `in ${long} days` : during, known2(series, pastStage.map((p) => p.goal.reached))]);
  const late = Object.values(given.late)[0];
  same('tile late', shown.tiles[2].slice(0, 2), [text(late.share, true), late.share.below ? 'judged' : `of ${text(late.judged)} judged`]);
  same('tile before the goal', shown.tiles[3][0], text(Object.values(goal.waiting)[0]));
}
// A line is drawn where two or more of the eight are given.
const known2 = (series, list) => (list.filter((f) => f.value !== null).length > 1 ? series(list) : undefined);

// 1. Every figure, after each change.
{
  let states = 0;
  for (const [base, about, views] of [[site, ['supply-chain', 'supply'], ['place', 'stage']], [site, ['lead-to-payment', 'customer'], ['place', 'stage']], [least, ['supply-chain', 'supply'], ['place']]]) {
    const page = await visit(base, `#flows/${about[0]}`);
    for (const view of views) {
      if (view === 'stage') await chooseView(page, view);
      for (const window of [THIRTY, CALENDAR, ODD]) {
        if (window === THIRTY && view === 'stage') await page.click('.flow-window cds-button').then(() => settled(page));
        else if (window !== THIRTY) await chooseWindow(page, window);
        for (const unit of ['days', 'months', 'weeks']) {
          await chooseUnit(page, unit);
          await hold(page, base, about, view, unit, window);
          await page.click('.flow-weeks button[data-week="5"]');
          await settled(page);
          await hold(page, base, about, view, unit, window, 5);
          states += 2;
          if (unit === 'months') continue; // the next unit is chosen with a bucket shown, too
          await page.click('.flow-all');
          await settled(page);
        }
      }
    }
    await page.context().close();
  }
  said('figures_differing_after_a_change', differ.length, `of ${compared} in ${states} states: days, months and weeks, each whole and with a bucket picked, for ${[THIRTY, CALENDAR, ODD].map((w) => w.join(' to ')).join(', ')}`);
  for (const line of differ.slice(0, 40)) console.log('   ', line);
}

// 2. The keyboard alone: Tab to each control, and set it.
{
  const page = await visit(site, '#flows/supply-chain'), missed = [];
  const here = () => page.evaluate(() => { const e = document.activeElement; return e?.name === 'flow-unit' ? 'unit' : e?.type === 'date' ? e.getAttribute('aria-label') : e?.tagName === 'CDS-BUTTON' ? e.textContent : ''; });
  const tabTo = async (wanted) => {
    for (let i = 0; i < 80; i++) {
      if ((await here()) === wanted) return true;
      await page.keyboard.press('Tab');
    }
    return false;
  };
  const typed = (day) => day.slice(5, 7) + day.slice(8, 10) + day.slice(0, 4);
  await page.evaluate(() => document.querySelector('#flows-nav a').focus());
  const window = [...THIRTY];
  for (const [label, day, i] of [['First day', later(TODAY, -49), 0], ['Last day', later(TODAY, -12), 1]]) {
    const reached = await tabTo(label);
    await page.keyboard.type(typed(day), { delay: 60 });
    await settled(page);
    window[i] = day;
    if (!reached || (await page.textContent('.flow-all')) !== rangeSaid(window)) missed.push(`${label}: ${await page.textContent('.flow-all')}`);
  }
  const reached = await tabTo('unit');
  for (const unit of ['months', 'days', 'weeks']) {
    await page.keyboard.press('ArrowRight');
    await settled(page);
    if (!reached || (await here()) !== 'unit' || (await page.evaluate(() => document.querySelector('.flow-weeks').dataset.unit)) !== unit) missed.push(unit);
  }
  said('controls_not_worked_by_keyboard', missed.length, 'the two dates typed, the three units by the arrow keys, the focus kept');
  for (const line of missed) console.log('   ', line);
  await page.evaluate(() => document.querySelector('#flows-nav a').focus());
  const found = await tabTo('Last 30 days');
  await page.keyboard.press('Enter');
  await settled(page);
  tried('so is the way back, which goes and leaves the focus on the first date', found && (await here()) === 'First day' && !(await page.locator('.flow-window cds-button').count()) && (await page.textContent('.flow-all')) === 'Last 30 days');
  await page.context().close();
}
function rangeSaid([first, last]) {
  const full = { day: 'numeric', month: 'short', year: 'numeric' };
  if (first === last) return UTC(last, full);
  return `${first.slice(0, 4) === last.slice(0, 4) ? shortDay(first) : UTC(first, full)} – ${UTC(last, full)}`;
}

// 3. From the change of a control to the frame that has all of it, on fifty stages; what is
// chosen was never asked for before.
{
  const took = [], page = await visit(site, '#flows/fifty-steps');
  const time = async (what, first, change) => {
    // The first bucket's own days, as its button says them: the last thing that is drawn.
    await page.evaluate((title) => {
      window.took = null;
      document.querySelector('#flows-body').addEventListener('change', () => {
        const from = performance.now();
        const look = () => (document.querySelector('.flow-weeks button[data-week="0"]')?.title === title && document.querySelectorAll('.flow-place .flow-bar').length === 400 && !document.querySelector('[aria-busy]') ? requestAnimationFrame(() => (window.took = performance.now() - from)) : requestAnimationFrame(look));
        look();
      }, { capture: true, once: true });
    }, rangeSaid([first.from, later(first.to, -1)]));
    await change();
    await page.waitForFunction(() => window.took, null, { timeout: 20000 });
    took.push([what, (await page.evaluate(() => window.took)) / 1000]);
    await settled(page);
  };
  const eighth = (unit, last) => bucketsOf(unit, later(last, 1))[0];
  for (const unit of ['days', 'months']) await time(unit, eighth(unit, TODAY), () => page.click(`[name="flow-unit"][value="${unit}"]`));
  for (const [n, unit] of [[3, 'months'], [8, 'days'], [15, 'weeks'], [25, 'months']]) {
    await page.click(`[name="flow-unit"][value="${unit}"]`);
    await settled(page);
    const last = later(TODAY, -n);
    await time(`a window by ${unit}`, eighth(unit, last), () => page.fill(LAST, last));
    await page.click('.flow-window cds-button');
    await settled(page);
  }
  said('change_seconds', Number(Math.max(...took.map(([, t]) => t)).toFixed(2)), `the slowest of ${took.length}: ${took.map(([what, t]) => `${what} ${t.toFixed(2)}`).join(', ')}; a window's has the 0.4 s a typed date is waited for`);
  await page.context().close();
}

// 4. There and back: every address once.
{
  let again = 0, all = 0;
  for (const view of ['place', 'stage']) {
    const page = await visit(site, '#flows/supply-chain');
    if (view === 'stage') await chooseView(page, view);
    const round = async () => { for (const unit of ['days', 'months', 'weeks']) await chooseUnit(page, unit); };
    await round();
    await chooseWindow(page, ODD);
    await round();
    await page.click('.flow-window cds-button');
    await settled(page);
    await round();
    await chooseWindow(page, ODD);
    all += page.asked.length;
    again += page.asked.length - new Set(page.asked).size;
    await page.context().close();
  }
  said('addresses_asked_again', again, `of ${all} asked, by places and by stages: weeks, days, months, weeks; another window, the same there; the last 30 days, the same; that window again`);
}

// 5. What the thresholds do not say.
{
  let page = await visit(site, '#flows/supply-chain');
  const count = () => page.asked.length;
  const all = () => page.textContent('.flow-all');
  let before = count();
  await page.fill(FIRST, later(TODAY, 1));
  await settled(page);
  await page.fill(FIRST, '');
  await settled(page);
  await page.fill(FIRST, THIRTY[0]);
  await page.fill(LAST, later(TODAY, 3));
  await settled(page);
  tried('a first day after the last, none at all, or a last day after today is not asked for', count() === before && (await all()) === 'Last 30 days');
  await page.focus('.flow-weeks button[data-week="0"]');
  tried('and once the dates are left they say what is shown', (await shownOn(page)).dates.join() === THIRTY.join());

  await chooseWindow(page, ODD);
  await chooseUnit(page, 'months');
  await page.click('.flow-weeks button[data-week="6"]');
  await settled(page);
  await chooseView(page, 'stage');
  tried('the picked bucket is kept by the other view', (await page.getAttribute('.flow-weeks button[data-week="6"]', 'aria-pressed')) === 'true' && (await page.locator('[data-place="requested"]').count()) === 1);
  await page.click('#flows-nav a:has-text("lead-to-payment")');
  await page.waitForFunction(() => document.querySelector('.flow-head h2')?.textContent === 'lead-to-payment');
  await settled(page);
  tried('the window and the unit stay when another flow is opened', (await all()) === rangeSaid(ODD) && (await page.evaluate(() => document.querySelector('.flow-weeks').dataset.unit)) === 'months');
  await page.click('#flows-nav a:has-text("work-orders")');
  await page.waitForFunction(() => document.querySelector('.flow-head h2')?.textContent === 'work-orders');
  await settled(page);
  tried("a flow of today's states has no dates, no units and no buckets", !(await page.locator('.flow-window').count()) && !(await page.isVisible('[name="flow-unit"]')) && !(await page.isVisible('.flow-play')), await page.textContent('.flow-weeks p'));

  // Chosen faster than answered: only the last is drawn, with what was asked beside it.
  await page.context().close();
  page = await visit(site, '#flows/supply-chain');
  await page.route('**/api/v1/flows/**', async (r) => { await new Promise((done) => setTimeout(done, 300)); await r.continue(); });
  await page.click('[name="flow-unit"][value="days"]');
  await page.click('[name="flow-view"][value="stage"]');
  await page.click('[name="flow-unit"][value="months"]');
  await page.click('.flow-weeks button[data-week="2"]');
  await settled(page);
  const was = differ.length;
  await hold(page, site, ['supply-chain', 'supply'], 'stage', 'months', THIRTY);
  tried('three changes and a bucket before any answer: the last unit in the last view', differ.length === was, differ.slice(was).join('; '));
  await page.unroute('**/api/v1/flows/**');

  // Typed slower than answered: what is half typed is not written over by what arrives.
  await page.focus(FIRST);
  await page.keyboard.type(`${ODD[0].slice(5, 7)}${ODD[0].slice(8, 10)}`, { delay: 60 }); // the year as it was: a window
  await page.waitForTimeout(500);
  await page.keyboard.press('Backspace');
  await settled(page);
  const half = await page.inputValue(FIRST), drawn = await all();
  await page.keyboard.type(ODD[0].slice(0, 4), { delay: 60 });
  await settled(page);
  tried('a date that is being typed is not written over by an answer', half === '' && drawn === rangeSaid([ODD[0], TODAY]) && (await all()) === drawn, drawn);
  await page.click('.flow-window cds-button');
  await settled(page);

  // Played: the eight of the unit, and it stops when another is chosen.
  await page.click('text=Play the months');
  await page.waitForSelector('.flow-weeks button[data-week="1"][aria-pressed="true"]');
  await chooseUnit(page, 'days');
  tried('playing goes through the buckets and another unit ends it', (await page.textContent('.flow-play')) === 'Play the days' && !(await page.locator('.flow-weeks button[aria-pressed="true"]').count()));

  // A read that fails leaves the screen as it was, the controls too.
  await page.route('**/metrics?**', (r) => r.fulfill({ status: 502, contentType: 'application/json', body: '{"detail": "made up: no answer"}' }));
  await chooseWindow(page, CALENDAR);
  tried('a window that cannot be read is said, and the dates go back', (await page.textContent('#flows-status')) === 'made up: no answer' && (await shownOn(page)).dates.join() === THIRTY.join());
  await page.unroute('**/metrics?**');
  await page.route('**/history?**', (r) => r.fulfill({ status: 502, contentType: 'application/json', body: '{"detail": "made up: no answer"}' }));
  await chooseWindow(page, CALENDAR);
  const refused = await page.textContent('.flow-weeks .error');
  await page.unroute('**/history?**');
  await page.click('.flow-weeks cds-button:has-text("Try again")');
  await settled(page);
  tried('buckets that cannot be read say so in their place, and can be asked again', refused === 'made up: no answer' && (await page.locator('.flow-weeks tbody tr').count()) > 0 && (await all()) === rangeSaid(CALENDAR));
  await page.context().close();

  page = await visit(site, '#flows/supply-chain', { key: ADMIN });
  await page.click('text=Arrange');
  const inert = await page.evaluate(() => [...document.querySelectorAll('.flow-window input, [name="flow-unit"]')].map((e) => Boolean(e.closest('[inert]'))));
  await page.click('text=Cancel');
  tried('while arranging the dates and the units are out of reach, and after it they are not', inert.length === 5 && inert.every(Boolean) && !(await page.evaluate(() => document.querySelector('#view-flows [inert]'))));
  await page.context().close();

  page = await visit(site, '#flows/supply-chain', { locale: 'tr-TR' });
  const turkish = await page.evaluate(() => [...document.querySelectorAll('[name="flow-unit"]')].map((e) => e.parentNode.textContent).join());
  await chooseUnit(page, 'months');
  tried('in Turkish', turkish === 'Günler,Haftalar,Aylar', `${turkish}; ${(await shownOn(page)).title}; ${await page.textContent('.flow-play')}; ${await all()}`);
  await page.context().close();
}
tried('no error on any page, and no content policy violation', !wrong.length, wrong.join('; '));
await browser.close();
process.exit(kept ? 0 : 1);
