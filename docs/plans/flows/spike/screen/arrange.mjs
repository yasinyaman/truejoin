// Measures arranging on the flow screen against `arranging` in bench/flows/thresholds.yaml, and
// tries what the four thresholds do not say: cancelling, taking back, refusals, a finger, leaving.
// serve.py has to be running; it writes and takes back saved positions there.
//   node arrange.mjs [http://127.0.0.1:8811]
// Playwright from PLAYWRIGHT (a node_modules/playwright folder), Chrome from CHROME.
import { readFileSync } from 'node:fs';
import os from 'node:os';
const { chromium } = await import(`${process.env.PLAYWRIGHT || '/opt/npm-tools/node_modules/playwright'}/index.mjs`);
const [site = 'http://127.0.0.1:8811'] = process.argv.slice(2);
const READER = 'sample-screen-reader', ADMIN = 'sample-screen-admin'; // made up, of serve.py
const part = readFileSync(new URL('../../../../../bench/flows/thresholds.yaml', import.meta.url), 'utf8').split(/^arranging:$/m)[1];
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

// flow, database, view, and how the route names that view's positions
const DRAWINGS = [
  ['supply-chain', 'supply', 'Places', 'place_positions'],
  ['supply-chain', 'supply', 'Stages', 'positions'],
  ['lead-to-payment', 'customer', 'Places', 'place_positions'],
  ['fifty-steps', 'fifty', null, 'positions'],
];
const route = async (method, [flow, database], tail = '', body) => {
  const answer = await fetch(`${site}/api/v1/flows/${flow}${tail}?database=${database}`, { method, headers: { 'X-API-Key': ADMIN, 'Content-Type': 'application/json' }, body: body && JSON.stringify(body) });
  if (!answer.ok) throw new Error(`${method} ${flow}: ${answer.status} ${await answer.text()}`);
  return answer.json();
};
const positionsOf = async (drawing) => (await route('GET', drawing))[drawing[3]];
const reset = (drawing) => route('DELETE', drawing, '/layout');
// The cells of a set of positions, from the first column and row, worked out here.
function cellsOf(positions) {
  const all = Object.values(positions), left = Math.min(...all.map((p) => p[0])), top = Math.min(...all.map((p) => p[1]));
  return Object.fromEntries(Object.entries(positions).map(([name, [x, y]]) => [name, [(x - left) / 240, (y - top) / 120]]));
}

const wrong = [];
async function visit([flow, , view], { key = ADMIN, ...options } = {}) {
  const context = await browser.newContext({ viewport: { width: 1336, height: 960 }, locale: 'en-US', ...options });
  const page = await context.newPage();
  page.sent = [];
  page.on('request', (r) => r.url().includes('/layout') && page.sent.push(`${r.method()} ${r.postData() || ''}`.trim()));
  page.on('pageerror', (e) => wrong.push(String(e)));
  await page.addInitScript((key) => {
    sessionStorage.setItem('truejoin-console-key', key);
    document.addEventListener('securitypolicyviolation', (e) => console.error(`violation ${e.violatedDirective}`));
  }, key);
  page.on('console', (m) => m.text().startsWith('violation') && wrong.push(m.text()));
  await page.goto(`${site}/ui#flows/${flow}`);
  await page.waitForSelector('.flow-weeks table');
  if (view === 'Stages') {
    await page.click('text=Stages');
    await page.waitForFunction(() => document.querySelector('[name="flow-view"][value="stage"]').checked && document.querySelectorAll('.flow-place').length === document.querySelectorAll('.flow-weeks tbody tr').length && document.querySelector('.flow-weeks').dataset.shown === 'stage');
  }
  return page;
}
const boxes = (page) => page.evaluate(() => Object.fromEntries([...document.querySelectorAll('.flow-place')].map((g) => { const r = g.querySelector('.flow-box').getBoundingClientRect(); return [g.dataset.place, [r.x, r.y, r.width, r.height]]; })));
// Where the boxes are on the drawing, however the page is scrolled.
const drawnAt = (page) => page.evaluate(() => [...document.querySelectorAll('.flow-place')].map((g) => `${g.dataset.place} ${g.getAttribute('transform')}`).join());
const arranging = (page) => page.evaluate(() => document.querySelector('.flow-canvas').classList.contains('arranging'));
const status = (page) => page.textContent('#flows-status');
const over = (all) => {
  const rects = Object.entries(all), found = [];
  rects.forEach(([a, p], i) => rects.slice(i + 1).forEach(([b, q]) => p[0] < q[0] + q[2] - 0.5 && q[0] < p[0] + p[2] - 0.5 && p[1] < q[1] + q[3] - 0.5 && q[1] < p[1] + p[3] - 0.5 && found.push(`${a} ${b}`)));
  return found;
};
// Whether the boxes stand to each other on the page as their cells do.
function agrees(all, cells) {
  const names = Object.keys(cells), side = (n) => (Math.abs(n) < 0.01 ? 0 : Math.sign(n));
  return names.length === Object.keys(all).length && names.every((a) => names.every((b) => side(all[a][0] - all[b][0]) === side(cells[a][0] - cells[b][0]) && side(all[a][1] - all[b][1]) === side(cells[a][1] - cells[b][1])));
}
// Tab (or back) until what is focused is the wanted one: no pointer and no script's focus.
async function tabTo(page, wanted, key = 'Tab') {
  for (let i = 0; i < 200; i++) {
    if ((await page.evaluate(() => { const e = document.activeElement; return e?.dataset?.place || (e?.tagName === 'CDS-BUTTON' ? e.textContent : ''); })) === wanted) return i;
    await page.keyboard.press(key);
  }
  throw new Error(`the keyboard does not reach ${wanted}`);
}
const drag = async (page, name, to, steps = 6) => {
  const [x, y, w, h] = (await boxes(page))[name];
  await page.mouse.move(x + w / 2, y + 20);
  await page.mouse.down();
  await page.mouse.move(to[0], to[1], { steps });
  await page.mouse.up();
  return h;
};
const ended = (page) => page.waitForFunction(() => !document.querySelector('.flow-canvas').classList.contains('arranging'), null, { timeout: 10000 });

// 1. Every box, each on a page of its own: moved a cell, saved, looked for on another page.
{
  const missed = [];
  let all = 0;
  for (const drawing of DRAWINGS) {
    await reset(drawing);
    const before = cellsOf(await positionsOf(drawing));
    for (const name of Object.keys(before)) {
      all++;
      const page = await visit(drawing);
      try {
        await tabTo(page, 'Arrange');
        await page.keyboard.press('Enter');
        await tabTo(page, name);
        let to = null;
        for (const [key, by] of [['ArrowRight', [1, 0]], ['ArrowDown', [0, 1]], ['ArrowUp', [0, -1]], ['ArrowLeft', [-1, 0]]]) {
          const was = await page.getAttribute(`[data-place="${name}"]`, 'aria-label');
          await page.keyboard.press(key);
          if ((await page.getAttribute(`[data-place="${name}"]`, 'aria-label')) === was) continue;
          to = [before[name][0] + by[0], before[name][1] + by[1]];
          break;
        }
        if (!to) throw new Error('no arrow moves it');
        if ((await page.evaluate(() => document.activeElement.dataset.place)) !== name) throw new Error('the focus was lost');
        await tabTo(page, 'Save positions', 'Shift+Tab');
        await page.keyboard.press('Enter');
        await ended(page);
        if (page.sent.length !== 1 || Object.keys(JSON.parse(page.sent[0].slice(4))[drawing[3]]).join() !== name) throw new Error(`sent ${page.sent}`);
        const again = await visit(drawing);
        const expected = cellsOf(Object.fromEntries(Object.entries({ ...before, [name]: to }).map(([n, [c, r]]) => [n, [c * 240, r * 120]])));
        const kept = cellsOf(await positionsOf(drawing));
        if (JSON.stringify(kept) !== JSON.stringify(expected)) throw new Error('the route has another cell');
        if (!agrees(await boxes(again), expected)) throw new Error('the page shows another cell');
        await again.context().close();
      } catch (error) {
        missed.push(`${drawing[0]} ${name}: ${error.message}`);
      }
      await page.context().close();
      await reset(drawing);
    }
  }
  said('boxes_not_moved_by_keyboard', missed.length, `of ${all} boxes on four drawings, each saved and looked for on a page opened anew`);
  for (const line of missed) console.log('   ', line);
}

// 2. What a reader has of it, in both languages and views; and that nothing moves for one.
{
  const words = ['Arrange', 'Save positions', 'As certified', 'Cancel', 'Düzenle', 'Konumları kaydet', 'Onaylandığı gibi', 'Vazgeç'];
  const look = (page) => page.evaluate((words) => [...document.querySelectorAll('#view-flows *')].filter((e) => !e.children.length || e.tagName === 'CDS-BUTTON').map((e) => e.textContent.trim()).filter((t) => words.includes(t)), words);
  let shown = 0, moved = 0;
  for (const locale of ['en-US', 'tr-TR']) {
    const page = await visit(DRAWINGS[0], { key: READER, locale });
    for (const view of ['place', 'stage']) {
      await page.click(`[name="flow-view"][value="${view}"]`);
      await page.waitForFunction((view) => document.querySelector('.flow-weeks').dataset.shown === view, view);
      shown += (await look(page)).length;
      const was = await drawnAt(page), [first] = Object.keys(await boxes(page));
      await page.focus(`[data-place="${first}"]`);
      await page.keyboard.press('ArrowDown');
      const [x, y] = (await boxes(page))[first];
      await drag(page, first, [x + 60, y + 200]);
      moved += (await drawnAt(page)) === was ? 0 : 1;
    }
    moved += page.sent.length;
    await page.context().close();
  }
  said('controls_shown_to_a_reader', shown, 'two views in two languages');
  tried('nothing a reader does moves a box or is sent', moved === 0);
  const page = await visit(DRAWINGS[0]);
  tried('the same search finds the control an administrator has', (await look(page)).length === 1, (await look(page)).join());
  await page.context().close();
}

// 3. Fifty random moves a drawing, by keys and pointer in turns of chance; saved every ten.
{
  let seed = 20261224;
  const chance = (n) => { seed = (seed * 1103515245 + 12345) % 2147483648; return Math.floor((seed / 2147483648) * n); };
  const found = [];
  const did = { keys: 0, pointer: 0, moved: 0, refused: 0, saved: 0 };
  for (const drawing of DRAWINGS) {
    await reset(drawing);
    const page = await visit(drawing);
    const names = Object.keys(await boxes(page));
    await page.click('text=Arrange');
    for (let n = 1; n <= 50; n++) {
      const name = names[chance(names.length)], label = () => page.getAttribute(`[data-place="${name}"]`, 'aria-label'), was = await label();
      await page.evaluate((name) => document.querySelector(`[data-place="${name}"]`).scrollIntoView({ block: 'center', inline: 'center' }), name);
      if (chance(2)) {
        did.keys++;
        await page.focus(`[data-place="${name}"]`);
        await page.keyboard.press(['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'][chance(4)]);
      } else {
        did.pointer++;
        const seen = await page.evaluate(() => { const r = document.querySelector('.flow-canvas').getBoundingClientRect(); return [r.x, Math.max(60, r.y), r.right, Math.min(innerHeight, r.bottom)]; });
        // One drop in three is aimed at another box.
        const all = await boxes(page), near = Object.keys(all).filter((o) => o !== name && all[o][0] > seen[0] && all[o][0] + 80 < seen[2] && all[o][1] > 60 && all[o][1] < 860);
        const aim = chance(3) || !near.length ? [seen[0] + chance(seen[2] - seen[0]), seen[1] + chance(seen[3] - seen[1])] : all[near[chance(near.length)]].slice(0, 2).map((v) => v + 40);
        await drag(page, name, aim, 3);
      }
      did[(await label()) === was ? 'refused' : 'moved']++;
      for (const pair of over(await boxes(page))) found.push(`${drawing[0]} move ${n}: ${pair}`);
      if (n % 10) continue;
      await page.click('text=Save positions');
      await ended(page);
      did.saved++;
      for (const pair of over(await boxes(page))) found.push(`${drawing[0]} saved after ${n}: ${pair}`);
      const cells = cellsOf(await positionsOf(drawing));
      if (new Set(Object.values(cells).map(String)).size !== names.length) found.push(`${drawing[0]} saved after ${n}: the route has two in a cell`);
      if (!agrees(await boxes(page), cells)) found.push(`${drawing[0]} saved after ${n}: the page is not as the route has it`);
      if (n < 50) await page.click('text=Arrange');
    }
    await page.context().close();
    await reset(drawing);
  }
  said('boxes_left_over_another', found.length, `fifty moves on each of four drawings: ${JSON.stringify(did)}`);
  for (const line of found) console.log('   ', line);
}

// 4. From pressing save to the frame that has what the server answered, on fifty stages.
{
  const drawing = DRAWINGS[3], took = [];
  await reset(drawing);
  const page = await visit(drawing);
  for (let i = 0; i < 9; i++) {
    await page.click('text=Arrange');
    await page.focus('[data-place="step_02"]');
    await page.keyboard.press(i % 2 ? 'ArrowUp' : 'ArrowDown');
    await page.evaluate(() => {
      window.took = null;
      const save = [...document.querySelectorAll('.flow-head cds-button')].find((b) => b.textContent === 'Save positions');
      save.addEventListener('click', () => {
        const from = performance.now(), map = document.querySelector('.flow-canvas');
        const look = () => (map.classList.contains('arranging') ? requestAnimationFrame(look) : requestAnimationFrame(() => (window.took = performance.now() - from)));
        requestAnimationFrame(look);
      }, { capture: true, once: true });
    });
    await page.click('text=Save positions');
    await page.waitForFunction(() => window.took);
    const all = await boxes(page);
    if (Object.keys(all).length !== 50 || all.step_02[1] > all.step_01[1] === Boolean(i % 2)) throw new Error('not what was saved');
    took.push((await page.evaluate(() => window.took)) / 1000);
  }
  said('save_seconds', Number(Math.max(...took).toFixed(2)), `the slowest of ${took.length}: ${took.map((t) => t.toFixed(2)).join(' ')}`);
  await page.context().close();
  await reset(drawing);
}

// 5. What the thresholds do not say.
{
  const drawing = DRAWINGS[0];
  let page = await visit(drawing);
  const was = await drawnAt(page), names = Object.keys(await boxes(page)), first = names[1];
  const arrange = async () => { await page.click('text=Arrange'); await page.focus(`[data-place="${first}"]`); await page.keyboard.press('ArrowDown'); };
  const spot = () => page.getAttribute(`[data-place="${first}"]`, 'aria-label');
  await arrange();
  tried('the move is told: the box and its cell', (await page.textContent('.flow-head [role="status"]')) === (await spot()), await spot());
  const inert = await page.evaluate(() => [...document.querySelectorAll('#view-flows [inert]')].map((e) => e.id || e.className));
  tried('the list, the dates and the weeks are out of reach, and the views are not there', inert.join() === 'flows-nav,flow-window,flow-weeks' && !(await page.locator('[name="flow-view"]').count()), inert.join());
  const dots = () => page.evaluate(() => [...document.querySelectorAll('.flow-dot')].map((d) => d.getAttribute('cx')).join());
  const still = await dots();
  await page.waitForTimeout(500);
  tried('the dots stand still', still.length > 0 && (await dots()) === still);
  await page.click('text=Cancel');
  tried('Cancel puts every box back and sends nothing', (await drawnAt(page)) === was && !page.sent.length && !(await arranging(page)));
  tried('and the dots move again', await (async () => { const a = await dots(); await page.waitForTimeout(500); return a !== (await dots()); })());

  // Refusals, answered in the server's place; then the server's own.
  for (const [code, detail] of [[422, 'made up: over another'], [403, 'made up: not yours'], [409, 'made up: certified anew'], [429, 'made up: busy'], [0, '']]) {
    await arrange();
    const at = await spot();
    await page.route('**/layout?**', (r) => (code ? r.fulfill({ status: code, contentType: 'application/json', body: JSON.stringify({ detail }) }) : r.abort()));
    await page.click('text=Save positions');
    await page.waitForFunction(() => document.querySelector('#flows-status.error')?.textContent);
    tried(`a save that ends in ${code || 'no answer'} is said, and nothing is lost`, (await arranging(page)) && (await spot()) === at && (!detail || (await status(page)) === detail), await status(page));
    await page.unroute('**/layout?**');
    await page.click('text=Cancel');
  }
  await arrange();
  const there = (await positionsOf(drawing))[first], other = names[0];
  await route('PUT', drawing, '/layout', { place_positions: { [other]: [there[0], there[1] + 120] } });
  await page.click('text=Save positions');
  await page.waitForFunction(() => document.querySelector('#flows-status.error')?.textContent);
  tried("somebody else's box is there by now: the server's sentence", await arranging(page), await status(page));
  await page.click('text=Cancel');
  await reset(drawing);

  // Another address waits; another screen and back keeps what was moved.
  await arrange();
  const at = await spot();
  await page.evaluate(() => (location.hash = '#flows/lead-to-payment'));
  await page.waitForFunction(() => location.hash.startsWith('#flows/supply-chain'));
  await page.evaluate(() => (location.hash = '#docs'));
  await page.waitForSelector('#view-flows', { state: 'hidden' });
  await page.evaluate(() => (location.hash = '#flows'));
  await page.waitForSelector('.flow-place');
  tried('another address or screen in between loses nothing', (await arranging(page)) && (await spot()) === at);
  await page.click('text=Save positions');
  await ended(page);

  // As certified: asked, refused once, then done.
  await page.click('text=Arrange');
  const sent = page.sent.length;
  await page.click('text=As certified');
  await page.waitForSelector('cds-modal[open]');
  await page.click('cds-modal-footer-button:has-text("Cancel")');
  await page.waitForSelector('cds-modal', { state: 'detached' });
  tried('As certified asks, and Cancel there leaves the mode as it was', page.sent.length === sent && (await arranging(page)));
  await page.click('text=As certified');
  await page.waitForSelector('cds-modal[open]');
  await page.click('cds-modal-footer-button:has-text("Continue")');
  await ended(page);
  tried('then draws it as it was certified', (await drawnAt(page)) === was && page.sent.at(-1) === 'DELETE', page.sent.at(-1));

  // A press without moving picks; a drag picks nothing.
  await page.click('text=Arrange');
  await page.click(`[data-place="${other}"]`);
  await page.click(`[data-place="${first}"]`);
  const picked = () => page.textContent('.flow-picked h3');
  const pressed = await picked();
  const [x, y] = (await boxes(page))[other];
  await drag(page, other, [x + 66, y + 260]);
  tried('a press picks the box, a drag only moves it', pressed === first && (await picked()) === first && (await page.getAttribute(`[data-place="${other}"]`, 'aria-label')).endsWith('row 2'));
  // Clicking away from the page with something moved is asked about by the browser.
  let warned = false;
  page.once('dialog', (d) => { warned = d.type() === 'beforeunload'; d.accept(); });
  await page.close({ runBeforeUnload: true });
  await new Promise((done) => setTimeout(done, 500));
  tried('closing the page with something moved is asked about', warned);
  await page.context().close();

  // A finger, on a narrow screen: on a box it moves the box, beside it the drawing.
  page = await visit(drawing, { viewport: { width: 412, height: 900 }, hasTouch: true, isMobile: true });
  await page.tap('text=Arrange');
  const cdp = await page.context().newCDPSession(page);
  const swipe = async (from, by) => {
    const point = (n) => [{ x: from[0] + (by[0] * n) / 8, y: from[1] + (by[1] * n) / 8 }];
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: point(0) });
    for (let n = 1; n <= 8; n++) await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: point(n) });
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    await page.waitForTimeout(300);
  };
  await page.evaluate(() => document.querySelector('.flow-canvas').scrollIntoView({ block: 'center' }));
  const box = (await boxes(page))[other];
  await swipe([box[0] + 60, box[1] + 30], [0, 190]);
  tried('a finger drags a box', (await page.getAttribute(`[data-place="${other}"]`, 'aria-label')).endsWith('row 2'), await page.getAttribute(`[data-place="${other}"]`, 'aria-label'));
  const scrolled = () => page.evaluate(() => document.querySelector('.flow-canvas').scrollLeft);
  const frame = await page.evaluate(() => { const r = document.querySelector('.flow-canvas').getBoundingClientRect(); return [r.right, r.bottom]; });
  const from = await scrolled();
  await swipe([frame[0] - 30, frame[1] - 12], [-200, 0]);
  tried('and beside the boxes it moves the drawing', (await scrolled()) > from, `${from} to ${await scrolled()}`);
  await page.context().close();
}
tried('no error on any page, and no content policy violation', !wrong.length, wrong.join('; '));
for (const drawing of DRAWINGS) await reset(drawing);
await browser.close();
process.exit(kept ? 0 : 1);
