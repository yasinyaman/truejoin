// Held-back figures, odd titles, a flow of today's states, one stage, a far offset, two administrators.  (serve_own.py --port 8872 --least 3)
import { execFileSync } from 'node:child_process';
import { writeFileSync, readdirSync, unlinkSync } from 'node:fs';
const { chromium } = await import('/opt/npm-tools/node_modules/playwright/index.mjs');
const site = 'http://127.0.0.1:8872', root = process.cwd(), folder = '/tmp/rev-a2/8872', here = new URL('.', import.meta.url).pathname;
readdirSync(`${folder}/flows`).forEach((f) => unlinkSync(`${folder}/flows/${f}`));
function certify(expr) {
  writeFileSync(`${folder}/s.yaml`, execFileSync(`${root}/.venv/bin/python`, ['-c', `import sys, yaml; sys.path.insert(0, ${JSON.stringify(here)}); from own_world import definition; d = definition()\n${expr}\nprint(yaml.safe_dump(d, sort_keys=False, allow_unicode=True))`]));
  try { execFileSync(`${root}/.venv/bin/truejoin`, ['flow', '-c', 'config.yaml', 'certify', '-d', 'own', '-f', `${folder}/s.yaml`, '--by', '<b>rev</b>', '--accept', 'stages_cover', '--accept', 'has_objects'], { cwd: folder, env: { ...process.env, PYTHONPATH: root, APP_ENV: 'development', TRUEJOIN_SECRET_KEY: 'sample-secret-for-the-review-only-0000' }, stdio: 'pipe' }); }
  catch (e) { console.log('NOT CERTIFIED', String(e.stdout).slice(-400), String(e.stderr).slice(-400)); }
}
const ONLY = "d['late']=[]; d['logs']={}; d['objects']={'ord':d['objects']['ord']}; d['links']={}; d['measures']={}; d.pop('goal'); ";
certify(`d['goal']='sent_back'\nfor s in d['stages']: s['title']={'en': '"><img src=x onerror=window.hit=1> & '+s['id']+' ÖÇŞ a very long title of a stage indeed'}`);
certify(ONLY + `d['name']='today'; d['stages']=[{'id':'open','object':'ord','kind':'snapshots','where':"state = 'open'",'place':'here'},{'id':'also','object':'ord','kind':'snapshots','where':"amount > 500",'place':'here'},{'id':'gone','object':'ord','kind':'snapshots','where':"state = 'cancelled'"}]`);
certify(ONLY + `d['name']='Tek aşama. v-1'; d['stages']=d['stages'][:1]; d['stages'][0].pop('place')`);
certify(`d['name']='shifted'; d['goal']='stored'; d['layout']={'place_positions':{'vendor':[200000,0],'warehouse':[200240,0],'delivered':[200480,0]}}`);
certify(`d['name']='two'; d['goal']='approved'`);
const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
async function visit(flow) {
  const page = await (await browser.newContext({ viewport: { width: 1336, height: 1100 }, locale: 'en-US' })).newPage(); page.errors = [];
  page.on('pageerror', (e) => page.errors.push(String(e)));
  await page.addInitScript(() => sessionStorage.setItem('truejoin-console-key', 'sample-screen-admin'));
  await page.goto(`${site}/ui#flows/${encodeURIComponent(flow)}`); await page.waitForTimeout(4500); return page;
}
const text = (page) => page.evaluate(() => ({ tiles: [...document.querySelectorAll('.flow-tile')].map((t) => [...t.querySelectorAll('h3, .big, .of')].map((e) => e.textContent).join(' : ')), boxes: [...document.querySelectorAll('.flow-place')].map((g) => g.getAttribute('aria-label')), ribbons: [...document.querySelectorAll('.flow-ribbon title')].map((t) => t.textContent), key: [...document.querySelectorAll('.flow-key li')].map((l) => l.textContent), picked: document.querySelector('.flow-picked')?.innerText?.replace(/\s+/g, ' '), status: document.querySelector('#flows-status').textContent, notice: document.querySelector('.flow-notice')?.textContent, hit: window.hit, hash: location.hash }));
const show = async (what, page) => console.log(`${what}\n`, JSON.stringify(await text(page), null, 1), page.errors);
let page = await visit('own');
for (const d of ['2026-06-01', '2026-06-30']) await page.fill(`[aria-label="${d.endsWith('01') ? 'First' : 'Last'} day"]`, d);
await page.waitForTimeout(3000); await show('least 3, June 2026, places', page); await page.screenshot({ path: `${here}screen-held.png` });
await page.click('text=Months'); await page.waitForTimeout(2500); console.log('months:', await page.evaluate(() => [...document.querySelectorAll('.flow-weeks thead th')].map((t) => t.textContent.trim()).join(' ')));
await page.fill('[aria-label="First day"]', '2026-07-15').catch(() => {}); await page.waitForTimeout(1500); console.log('first after last:', await page.inputValue('[aria-label="First day"]'), JSON.stringify((await text(page)).tiles)); 
await page.focus('[aria-label="Last day"]'); await page.focus('[data-place="vendor"]'); await page.waitForTimeout(500); console.log('left:', await page.inputValue('[aria-label="First day"]'), await page.inputValue('[aria-label="Last day"]'));
await page.fill('[aria-label="Last day"]', '2099-01-01'); await page.waitForTimeout(1500); console.log('future:', await page.inputValue('[aria-label="Last day"]'), (await text(page)).status); await page.context().close();
page = await visit('today'); await show('today\'s states', page); await page.context().close();
page = await visit('Tek aşama. v-1'); await show('one stage', page); await page.context().close();
page = await visit('shifted'); console.log('shifted: boxes', (await text(page)).boxes.length, page.errors);
await page.click('cds-button:has-text("Arrange")'); await page.focus('[data-place="delivered"]'); await page.keyboard.press('ArrowDown'); await page.click('cds-button:has-text("Save positions")'); await page.waitForTimeout(1500); console.log('shifted, saved:', (await text(page)).status); await page.context().close();
const [one, two] = [await visit('two'), await visit('two')];
for (const [p, box, key] of [[one, 'delivered', 'ArrowDown'], [two, 'warehouse', 'ArrowDown']]) { await p.click('cds-button:has-text("Arrange")'); await p.focus(`[data-place="${box}"]`); await p.keyboard.press(key); if (box === 'warehouse') await p.keyboard.press('ArrowRight'); console.log(await p.getAttribute(`[data-place="${box}"]`, 'aria-label')); await p.click('cds-button:has-text("Save positions")'); await p.waitForTimeout(1500); console.log('  saved:', (await text(p)).status || 'yes', p.errors); }
await browser.close(); process.exit(0);
