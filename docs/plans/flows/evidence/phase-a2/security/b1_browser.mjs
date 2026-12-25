// Point 7: the hostile flows of e1_hostile.py (8885) and crafted addresses in a real Chrome.
//   node b1_browser.mjs > b1.txt
const { chromium } = await import(`${process.env.PLAYWRIGHT || '/opt/npm-tools/node_modules/playwright'}/index.mjs`);
const EVIL = 'http://127.0.0.1:8885', PLAIN = 'http://127.0.0.1:8881';
const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-background-networking', '--disable-component-update', '--disable-sync', '--no-first-run'] });
console.log('Chrome', browser.version());
async function open(base, hash, key = 'sample-sec-a2-admin', locale = 'en-US') {
  const context = await browser.newContext({ viewport: { width: 1336, height: 960 }, locale });
  const page = await context.newPage(); page.wrong = []; page.dialogs = []; page.asked = []; page.bad = [];
  page.on('dialog', (d) => { page.dialogs.push(d.message()); d.dismiss(); }); page.on('pageerror', (e) => page.wrong.push(String(e).slice(0, 160)));
  page.on('request', (r) => page.asked.push(`${r.method()} ${r.url().replace(base, '')}`));
  page.on('response', (r) => { const h = r.headers(), p = new URL(r.url()).pathname; if (p.startsWith('/ui') && (h['x-content-type-options'] !== 'nosniff' || (!p.startsWith('/ui/access') && !/script-src 'self'/.test(h['content-security-policy'] || '')))) page.bad.push(`${r.status()} ${p} ${h['content-type']}`); });
  await page.addInitScript((k) => { sessionStorage.setItem('truejoin-console-key', k); window.violations = []; document.addEventListener('securitypolicyviolation', (e) => window.violations.push(`${e.violatedDirective} ${e.blockedURI}`)); }, key);
  await page.goto(`${base}/ui${hash}`, { waitUntil: 'commit' });
  return page;
}
const within = (ms, p) => Promise.race([p, new Promise((r) => setTimeout(r, ms, 'NO ANSWER'))]);
const state = (page) => within(6000, page.evaluate(() => ({
  shown: (document.querySelector('.flow-head h2') || document.querySelector('.flow-notice') || document.querySelector('#gate') || {}).textContent?.slice(0, 90), boxes: document.querySelectorAll('.flow-place').length,
  img: document.querySelectorAll('#view-flows img, #view-gate img').length, scripts: document.querySelectorAll('#view-flows script, svg script').length, handlers: [...document.querySelectorAll('#view-flows *')].filter((e) => [...e.attributes].some((a) => a.name.startsWith('on'))).length,
  styles: document.querySelectorAll('#view-flows [style]').length, hrefs: [...document.querySelectorAll('#view-flows [href]')].map((e) => e.getAttribute('href')).filter((h) => !h.startsWith('#flows/')), violations: window.violations })));
async function report(label, page, wait = 700) {
  await within(25000, page.waitForFunction(() => { const v = document.querySelector('#view-flows'), n = document.querySelector('.flow-notice'); return (v?.hidden && document.querySelector('#view-gate')?.hidden === false) || document.querySelectorAll('.flow-place').length || (n && !/Loading|Yükleniyor/.test(n.textContent)); }, null, { timeout: 12000 }).catch(() => {}));
  await page.waitForTimeout(wait);
  console.log(`\n${label}\n  `, JSON.stringify(await state(page)), '\n   page errors', JSON.stringify([...new Set(page.wrong)]), 'dialogs', JSON.stringify(page.dialogs), 'served without the policy or nosniff', JSON.stringify(page.bad));
}
console.log('\n== hostile flows');
for (const [name, locale] of [['a-markup', 'en-US'], ['a-markup', 'tr-TR'], ['b-constructor', 'en-US'], ['c-long', 'en-US'], ['e-newline', 'en-US']]) {
  const page = await open(EVIL, `#flows/${name}`, 'sample-sec-a2-admin', locale); await report(`${name} (${locale})`, page);
  if (name === 'a-markup') {
    for (const press of ['.flow-place >> nth=0', '.flow-weeks button[data-week="3"]', 'input[value="stage"]', 'text=/^(Months|Aylar)$/', 'text=/^(Arrange|Düzenle)/']) try { await page.click(press, { timeout: 2500 }); await page.waitForTimeout(500); } catch (e) { console.log('   not pressed:', press, String(e).split('\n')[0].slice(0, 80)); }
    await report(`${name} (${locale}) after pressing a box, a bucket, the stages, months, Arrange`, page, 800);
  }
  await page.context().close();
}
{ const page = await open(EVIL, '#flows/d-far'); await page.waitForTimeout(12000); const s = await state(page); console.log('\nd-far, a stage 1e300 down, after 12 s:', JSON.stringify(s), JSON.stringify(page.wrong)); page.context().close().catch(() => {}); }
console.log('\n== crafted addresses');
for (const hash of ['#flows/<img src=x onerror=alert(1)>', '#flows/%3Cimg%20src%3Dx%20onerror%3Dalert(1)%3E/%22%3E%3Cscript%3E', '#flows/..', '#flows/.', '#flows/%2e%2e%2f%2e%2e%2fui%2faccess', '#flows/..%5C..%5Cui', '#flows/supply-chain/constructor', '#flows/supply-chain/__proto__', '#flows/supply-chain/%22%5D%2C%5Bx', '#flows/evil.test:supply-chain', '#flows/supply:..', '#flows/customer%26by%3Dx:supply-chain%3Fx%3D1%23', '#flows/javascript:alert(1)', '#flows/%E0%A4%A', '#flows/' + 'a'.repeat(20000), '#flows/supply-chain?database=evil&x=1', '#flows/%00', '#constructor/x', '#__proto__/flows', '#flows//x', '#flows/supply-chain/vendor/extra/' + '/'.repeat(50)]) {
  const page = await open(PLAIN, hash); await report(hash.slice(0, 80), page, 300);
  console.log('   asked:', [...new Set(page.asked.filter((u) => /\/api\/|test/.test(u) && !/\/flows\?database/.test(u) && !/(metrics|history)\?/.test(u)).map((u) => u.slice(0, 130)))].slice(0, 5).join('  ;  ')); await page.context().close();
}
console.log('\n== the masked and the ruled caller');
for (const [key, hash] of [['masked', '#flows/supply-chain'], ['ruled', '#flows'], ['noread', '#flows']]) { const page = await open(PLAIN, hash, `sample-sec-a2-${key}`); await report(`${key} ${hash}`, page); await page.context().close(); }
await within(4000, browser.close()); process.exit(0);
