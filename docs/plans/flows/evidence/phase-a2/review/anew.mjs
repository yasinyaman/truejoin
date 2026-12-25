// A flow certified anew while its screen is open; a stage called `constructor`; a position far away.
//   node anew.mjs [ABCDEF]   (serve_own.py --port 8871 --extra has to be running, from the checkout)
import { execFileSync } from 'node:child_process';
import { writeFileSync, readdirSync, unlinkSync } from 'node:fs';
const { chromium } = await import('/opt/npm-tools/node_modules/playwright/index.mjs');
const site = 'http://127.0.0.1:8871', root = process.cwd(), folder = '/tmp/rev-a2/8871';
const here = new URL('.', import.meta.url).pathname;
function certify(expr) {
  const file = `${folder}/anew.yaml`;
  writeFileSync(file, execFileSync(`${root}/.venv/bin/python`, ['-c', `import sys, yaml; sys.path.insert(0, ${JSON.stringify(here)}); from own_world import definition; d = definition(); ${expr}; print(yaml.safe_dump(d, sort_keys=False))`]));
  execFileSync(`${root}/.venv/bin/truejoin`, ['flow', '-c', 'config.yaml', 'certify', '-d', 'own', '-f', file, '--by', 'reviewer', '--accept', 'order_holds'], { cwd: folder, env: { ...process.env, PYTHONPATH: root, APP_ENV: 'development', TRUEJOIN_SECRET_KEY: 'sample-secret-for-the-review-only-0000' } });
}
const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
async function visit(flow = 'own') {
  const page = await (await browser.newContext({ viewport: { width: 1336, height: 960 }, locale: 'en-US' })).newPage();
  page.errors = []; page.asked = [];
  page.on('pageerror', (e) => page.errors.push(String(e)));
  page.on('response', async (r) => { if (/flows\/.*(metrics|history|layout)/.test(r.url())) { try { page.asked.push(`${r.request().method()} ${r.status()} ${(await r.json()).digest}`); } catch {} } });
  await page.addInitScript(() => sessionStorage.setItem('truejoin-console-key', 'sample-screen-admin'));
  await page.goto(`${site}/ui#flows/${encodeURIComponent(flow)}`);
  await page.waitForSelector('.flow-weeks table, .flow-notice strong:not(:text("Loading…"))', { timeout: 20000 }).catch(() => {});
  await page.waitForTimeout(1500);
  return page;
}
const seen = (page) => page.evaluate(() => ({ digest: document.querySelector('.flow-facts code')?.textContent, boxes: [...document.querySelectorAll('.flow-place')].map((g) => `${g.dataset.place}=${g.querySelector('.flow-stock')?.textContent}`).join(' '), arranging: document.querySelector('.flow-canvas')?.classList.contains('arranging'), actions: [...document.querySelectorAll('.flow-head cds-button')].map((b) => b.textContent).join('|'), inert: document.querySelector('#flows-nav').inert, status: document.querySelector('#flows-status').textContent, busy: document.querySelector('.flow-canvas')?.getAttribute('aria-busy'), notice: document.querySelector('.flow-notice')?.textContent }));
const MORE = `d['stages'].insert(5, {'id':'settled','object':'pay','kind':'chain','at':'paid_at','evidence':'human'})`;
const LESS = `d['objects']['ord']['counts'].append({'expr':'amount > 500','evidence':'human'})`;
const dates = async (page, a, b) => { await page.fill('[aria-label="First day"]', a); await page.fill('[aria-label="Last day"]', b); await page.waitForTimeout(2500); };

const only = process.argv[2] || 'ABCDEF';
// The server reads the folder at each request, so each part starts from no flow and no position.
const clean = () => readdirSync(`${folder}/flows`).forEach((f) => unlinkSync(`${folder}/flows/${f}`));
let page;
if (only.includes('A')) {
clean();
console.log('A. the same stages, another condition: which figures and which digest are shown');
certify('pass');
page = await visit(); await dates(page, '2026-06-01', '2026-06-30');
console.log('  before  ', JSON.stringify(await seen(page)));
certify(LESS);
await dates(page, '2026-05-01', '2026-06-30'); await dates(page, '2026-05-02', '2026-06-30');
console.log('  after   ', JSON.stringify(await seen(page)), page.errors);
console.log('  answers ', page.asked.join('; '));
await page.context().close();
}
if (only.includes('B')) {
clean();
console.log('B. another stage: the screen after a turn');
certify('pass'); page = await visit(); certify(MORE);
await dates(page, '2026-06-01', '2026-07-31'); console.log('  1st turn', JSON.stringify(await seen(page)), page.errors);
await page.click('text=Stages'); await page.waitForTimeout(2500);
console.log('  ', JSON.stringify(await seen(page)), page.errors); await page.context().close();
}
if (only.includes('C')) {
clean();
console.log('C. another stage, certified while the boxes are being moved, then saved');
certify('pass'); page = await visit();
await page.click('cds-button:has-text("Arrange")'); await page.focus('[data-place="delivered"]'); await page.keyboard.press('ArrowDown'); await page.waitForTimeout(300);
certify(MORE);
await page.click('cds-button:has-text("Save positions")'); await page.waitForTimeout(4000);
console.log('  ', JSON.stringify(await seen(page)), page.errors, page.asked.at(-1)); await page.click('cds-button:has-text("Arrange")').catch(() => {}); await page.waitForTimeout(500); console.log('   pressing Arrange next:', page.errors.at(-1), JSON.stringify(await seen(page))); await page.screenshot({ path: `${here}anew-c.png` }); await page.context().close();
}
if (only.includes('D')) {
clean();
console.log('D. a stage taken away meanwhile');
certify(MORE); page = await visit(); await page.click('text=Stages'); await page.waitForTimeout(2000);
await page.click('cds-button:has-text("Arrange")'); await page.focus('[data-place="requested"]'); await page.keyboard.press('ArrowDown'); await page.waitForTimeout(300);
console.log('  moved   ', await page.getAttribute('[data-place="requested"]', 'aria-label')); certify('pass'); await page.click('cds-button:has-text("Save positions")'); await page.waitForTimeout(4000);
console.log('  ', JSON.stringify(await seen(page)), page.errors, page.asked.at(-1)); await page.context().close();
}
if (only.includes('E')) {
clean();
console.log('E. a stage called constructor');
certify(`d['stages'][4]['id']='constructor'; d['goal']='constructor'; d['late']=[]`); page = await visit();
console.log('  ', JSON.stringify(await seen(page)), page.errors); await page.context().close();
}
if (only.includes('F')) {
clean();
console.log('F. a position the certification accepts: 1e13');
certify(`d['name']='far'; d['layout']={'place_positions':{'vendor':[0,0],'warehouse':[240,1e13]}}`); page = await Promise.race([visit('far'), new Promise((r) => setTimeout(() => r(null), 25000))]);
const late = page && await Promise.race([seen(page).then(JSON.stringify), new Promise((r) => setTimeout(() => r('no answer from the page in 20 s'), 20000))]);
console.log('  ', late ?? 'the page did not come up in 25 s', page?.errors);
}
clean(); certify('pass');
process.exit(0);
