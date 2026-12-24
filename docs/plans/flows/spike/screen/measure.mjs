// Measures the flow screen against bench/flows/thresholds.yaml, and compares what it shows with
// what the routes answer. serve.py has to be running (and one with --least 3 on the second port,
// for the figures held back).
//   node measure.mjs [http://127.0.0.1:8811] [http://127.0.0.1:8812]
// Playwright from PLAYWRIGHT (a node_modules/playwright folder), Chrome from CHROME.
import { readFileSync } from 'node:fs';
import os from 'node:os';
const { chromium } = await import(`${process.env.PLAYWRIGHT || '/opt/npm-tools/node_modules/playwright'}/index.mjs`);
const [site = 'http://127.0.0.1:8811', least = 'http://127.0.0.1:8812'] = process.argv.slice(2);
const KEY = 'sample-screen-reader'; // made up, of serve.py
const limits = Object.fromEntries(
  [...readFileSync(new URL('../../../../../bench/flows/thresholds.yaml', import.meta.url), 'utf8').matchAll(/^ {2}(\w+):\n {4}most: ([\d.]+)/gm)].map((m) => [m[1], Number(m[2])]),
);
const browser = await chromium.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-background-networking'] });
console.log(`Chrome ${browser.version()}, headless, 1336 x 960, no GPU; ${os.cpus().length} cores (${os.cpus()[0].model}); not the owner's machine`);

async function visit(base, hash, options = {}) {
  const context = await browser.newContext({ viewport: { width: 1336, height: 960 }, locale: 'en-US', ...options });
  const page = await context.newPage();
  page.asked = [];
  page.wrong = [];
  page.on('request', (r) => r.url().includes('/api/v1/flows/') && page.asked.push(r.url()));
  page.on('pageerror', (e) => page.wrong.push(String(e)));
  await page.addInitScript((key) => {
    sessionStorage.setItem('truejoin-console-key', key);
    window.violations = [];
    document.addEventListener('securitypolicyviolation', (e) => window.violations.push(`${e.violatedDirective} ${e.blockedURI} ${e.sourceFile}:${e.lineNumber}`));
    // When the first figures are on screen: every box drawn with its number, and a tile.
    const look = () => {
      const drawn = document.querySelectorAll('.flow-place .flow-stock');
      if (drawn.length && document.querySelector('.flow-tile .big')?.textContent && !window.drawnAt) window.drawnAt = performance.now();
      if (!window.drawnAt) requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  }, KEY);
  await page.goto(`${base}/ui${hash}`, { waitUntil: 'commit' });
  await page.waitForFunction(() => window.drawnAt);
  return page;
}
const weeksThere = (page) => page.waitForSelector('.flow-weeks table');
let kept = true;
function said(name, value, how) {
  const held = value <= limits[name];
  kept &&= held;
  console.log(`${held ? 'held    ' : 'NOT HELD'} ${name}: ${value} (at most ${limits[name]}) ${how}`);
}

// 1. The content policy, through everything a reader does.
{
  const page = await visit(site, '#flows');
  await weeksThere(page);
  await page.click('#flows-nav a:has-text("supply-chain")');
  await page.waitForFunction(() => document.querySelector('.flow-head h2')?.textContent === 'supply-chain');
  await weeksThere(page);
  await page.click('[data-place="factory"]');
  await page.click('.flow-weeks button[data-week="3"]');
  await page.waitForSelector('.flow-weeks button[data-week="3"][aria-pressed="true"]');
  await page.click('text=Last 30 days');
  await page.waitForFunction(() => !document.querySelector('.flow-weeks button[aria-pressed="true"]'));
  await page.click('text=Play the weeks');
  const seen = new Set();
  const until = Date.now() + 40000;
  while (Date.now() < until) {
    seen.add(await page.evaluate(() => document.querySelector('.flow-weeks button[aria-pressed="true"]')?.dataset.week));
    if (seen.size > 1 && (await page.textContent('.flow-play')) === 'Play the weeks') break;
    await page.waitForTimeout(200);
  }
  await page.click('text=Stages');
  await page.waitForSelector('[data-place="requested"]');
  const violations = await page.evaluate(() => window.violations);
  said('csp_violations', violations.length, `flow opened and picked, a place, a week, the weeks played (seen: ${[...seen].join(' ')}), the view switched; page errors: ${page.wrong.length}`);
  for (const line of [...violations, ...page.wrong]) console.log('   ', line);
  await page.context().close();
}

// 2. From the address of fifty stages to its first figures, each time in a new browser context.
{
  const took = [];
  for (let i = 0; i < 7; i++) {
    const page = await visit(site, '#flows/fifty-steps');
    took.push((await page.evaluate(() => window.drawnAt)) / 1000);
    if ((await page.locator('.flow-place').count()) !== 50) throw new Error('not fifty boxes');
    await page.context().close();
  }
  said('first_figures_seconds', Number(Math.max(...took).toFixed(2)), `the slowest of ${took.length}: ${took.map((t) => t.toFixed(2)).join(' ')}`);
}

// 3. Frames while 1,000 dots move.
{
  const page = await visit(site, '#flows/fifty-steps');
  await weeksThere(page);
  await page.waitForTimeout(1000);
  const { times, dots, moved } = await page.evaluate(async () => {
    const all = [...document.querySelectorAll('.flow-map .flow-dot')], at = () => all.map((d) => `${d.getAttribute('cx')} ${d.getAttribute('cy')}`);
    const before = at(), times = [];
    let last = null;
    await new Promise((done) => {
      const start = performance.now();
      const step = (now) => {
        if (last !== null) times.push(now - last);
        last = now;
        if (now - start < 10000) requestAnimationFrame(step);
        else done();
      };
      requestAnimationFrame(step);
    });
    const after = at();
    return { times, dots: all.length, moved: after.filter((a, i) => a !== before[i]).length };
  });
  times.sort((a, b) => a - b);
  const part = (p) => times[Math.min(times.length - 1, Math.floor(times.length * p))].toFixed(1);
  said('frame_ms_p95', Number(part(0.95)), `${times.length} frames in 10 s, median ${part(0.5)}, longest ${part(1)}; ${dots} dots drawn, ${moved} of them moved`);
  if (dots < 1000 || moved < 1000) kept = false;
  await page.context().close();
}

// 4. Less motion asked for: where every element of the page is, twice, a second apart.
{
  let moving = 0, looked = 0;
  for (const hash of ['#flows/supply-chain', '#flows/lead-to-payment', '#flows/fifty-steps']) {
    const page = await visit(site, hash, { reducedMotion: 'reduce' });
    await weeksThere(page);
    await page.waitForTimeout(1500); // the picked place's stages come too
    const [n, still] = await page.evaluate(async () => {
      const all = [...document.querySelectorAll('body *')], at = () => all.map((e) => { const b = e.getBoundingClientRect(); return `${b.x} ${b.y} ${b.width} ${b.height}`; });
      const before = at();
      await new Promise((done) => setTimeout(done, 1000));
      const after = at();
      return [after.filter((a, i) => a !== before[i]).length, all.length];
    });
    moving += n;
    looked += still;
    await page.context().close();
  }
  said('moving_with_reduced_motion', moving, `of ${looked} elements on three flows`);
}

// 5. The keyboard: Tab reaches every box; Enter picks one, Space the next; the focus stays.
{
  let missed = 0, all = 0;
  for (const [hash, turn] of [['#flows/supply-chain'], ['#flows/supply-chain', 'Stages'], ['#flows/lead-to-payment'], ['#flows/fifty-steps']]) {
    const page = await visit(site, hash);
    await weeksThere(page);
    if (turn) {
      await page.click(`text=${turn}`);
      await page.waitForSelector('[data-place="requested"]');
      await weeksThere(page);
    }
    const names = await page.evaluate(() => [...document.querySelectorAll('.flow-place')].map((g) => g.dataset.place));
    const reached = new Set();
    await page.evaluate(() => document.querySelector('.flow-head').scrollIntoView());
    for (let i = 0; i < names.length + 60 && reached.size < names.length; i++) {
      await page.keyboard.press('Tab');
      const here = await page.evaluate(() => document.activeElement?.dataset?.place);
      if (!here || reached.has(here)) continue;
      await page.keyboard.press(reached.size % 2 ? 'Space' : 'Enter');
      const ok = await page.evaluate((name) => {
        const g = document.activeElement;
        return g?.dataset?.place === name && g.getAttribute('aria-pressed') === 'true' && document.querySelector('.flow-picked h3').textContent === name && location.hash.endsWith(`/${name}`);
      }, here);
      if (ok) reached.add(here);
    }
    all += names.length;
    missed += names.filter((n) => !reached.has(n)).length;
    await page.context().close();
  }
  said('stages_not_reached_by_keyboard', missed, `of ${all} boxes on four drawings (Enter and Space by turns)`);
}

// The figures on the screen are the routes': each is asked again here and read off the page.
const text = (f, percent) => (f.below ? `< ${f.below}` : f.value === null ? '–' : percent ? f.value.toLocaleString('en-US', { style: 'percent', maximumFractionDigits: 0 }) : f.value.toLocaleString('en-US', { maximumFractionDigits: 0 }));
async function compare(base, view, flow = 'supply-chain') {
  const page = await visit(base, `#flows/${flow}`);
  await weeksThere(page);
  if (view === 'stage') {
    await page.click('text=Stages');
    await page.waitForSelector('[data-place="requested"]');
    await weeksThere(page);
  }
  await page.waitForLoadState('networkidle'); // the goal's line comes with the stages' weeks
  const route = async (url) => (await fetch(url, { headers: { 'X-API-Key': KEY } })).json();
  const whole = page.asked.find((u) => u.includes('/metrics') && u.includes(`by=${view}`));
  const weeks = (by) => route(page.asked.findLast((u) => u.includes('/history') && u.includes(`by=${by}`)).replace(/by=\w+/, `by=${by}`));
  const past = await weeks(view), { definition } = await route(whole.replace('/metrics', ''));
  // The goal's two figures are the stage view's in either view.
  const reached = definition.goal && (await weeks('stage')).moments.map((m) => m.inflow[definition.goal]);
  const [measure] = Object.keys(definition.measures), counted = definition.follows;
  let compared = 0;
  const differ = [];
  const same = (what, shown, given) => {
    compared++;
    if (shown !== given) differ.push(`${what}: ${JSON.stringify(shown)} shown, ${JSON.stringify(given)} given`);
  };
  const windows = [[null, whole], ...past.moments.map((m, i) => [i, whole.replace(/from=[^&]+/, `from=${m.from}`).replace(/to=[^&]+/, `to=${m.to}`)])];
  for (const [week, url] of windows) {
    if (week !== null) {
      await page.click(`.flow-weeks button[data-week="${week}"]`);
      await page.waitForSelector(`.flow-weeks button[data-week="${week}"][aria-pressed="true"]`);
    }
    const given = await route(url);
    const shown = await page.evaluate(() => ({
      stock: Object.fromEntries([...document.querySelectorAll('.flow-place')].map((g) => [g.dataset.place, g.querySelector('.flow-stock').textContent])),
      moves: Object.fromEntries([...document.querySelectorAll('.flow-map .flow-count')].map((t) => [t.dataset.move, (t.querySelector('tspan') || t).textContent])),
      tiles: [...document.querySelectorAll('.flow-tile')].map((t) => [t.querySelector('.big').textContent, t.querySelector('.of')?.textContent || '', t.querySelector('h3').textContent, t.querySelector('svg')?.getAttribute('aria-label')]),
      cells: [...document.querySelectorAll('.flow-weeks tbody tr')].map((r) => [...r.querySelectorAll('td')].map((c) => c.textContent)),
    }));
    const at = week === null ? '30 days' : `week ${week + 1}`;
    for (const [name, figure] of Object.entries(given.stock)) same(`${at}, stock of ${name}`, shown.stock[name], text(figure));
    const moved = given.transitions.filter((t) => t.objects.below || t.objects.value);
    for (const t of moved) same(`${at}, ${t.from} > ${t.to}`, shown.moves[`${t.from} ${t.to}`], text(t.objects));
    same(`${at}, how many ribbons`, Object.keys(shown.moves).length, moved.length);
    const first = Object.keys(given.stock)[0], amounts = Object.values(given.measures[measure].amount), told = amounts.filter((a) => a.value !== null);
    same(`${at}, tile counted`, shown.tiles[0][0], text(given.counted));
    const late = given.late[definition.stages.find((s) => given.late[s.id]).id];
    same(`${at}, tile late`, shown.tiles[2]?.[0], text(late.share, true));
    same(`${at}, tile judged`, shown.tiles[2]?.[1], late.share.below ? 'judged' : `of ${text(late.judged)} judged`);
    if (definition.goal) {
      const { goal } = await route(url.replace(/by=\w+/, 'by=stage'));
      const waiting = goal.waiting[measure];
      same(`${at}, tile reached, its name`, shown.tiles[1][2], `Reached ${goal.stage}`);
      same(`${at}, tile reached`, shown.tiles[1][0], text(goal.reached));
      same(`${at}, tile reached, its line`, shown.tiles[1][3], `The last eight weeks: ${reached.map((f) => text(f)).join(', ')}`);
      same(`${at}, tile before the goal, its name`, shown.tiles[3]?.[2], `Before ${goal.stage}: ${measure}`);
      same(`${at}, tile before the goal`, shown.tiles[3]?.[0], text(waiting));
      same(`${at}, tile before the goal, of what`, shown.tiles[3]?.[1], waiting.below ? counted : '');
    } else {
      same(`${at}, tile new`, shown.tiles[1][0], text(given.inflow[first]));
      same(`${at}, tile amount`, shown.tiles[3]?.[0], told.length ? text({ value: told.reduce((sum, a) => sum + a.value, 0) }) : text(amounts[0]));
    }
    if (week === null) past.moments.forEach((m, i) => Object.entries(m.stock).forEach(([name, figure], row) => same(`cell ${name}, week ${i + 1}`, shown.cells[row][i], text(figure))));
  }
  console.log(`figures, ${flow} by ${view}${base === least ? ', least group 3' : ''}: ${compared} compared, ${differ.length} differ`);
  for (const line of differ) console.log('   ', line);
  kept &&= !differ.length;
  await page.context().close();
}
await compare(site, 'place');
await compare(site, 'stage');
await compare(site, 'place', 'lead-to-payment');
await compare(least, 'place');
await browser.close();
process.exit(kept ? 0 : 1);
