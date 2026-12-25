// Point 7: the flow whose last stage stands 3.6e10 down (a finite number: a definition may say it).  node b2_far.mjs > b2.txt
const { chromium } = await import('/opt/npm-tools/node_modules/playwright/index.mjs');
const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-background-networking', '--disable-component-update'] });
const page = await (await browser.newContext()).newPage(); let crashed = false; const wrong = []; page.on('crash', () => (crashed = true)); page.on('pageerror', (e) => wrong.push(String(e)));
await page.addInitScript(() => sessionStorage.setItem('truejoin-console-key', 'sample-sec-a2-reader')); await page.goto('http://127.0.0.1:8885/ui#flows/d-far', { waitUntil: 'commit' });
const t = Date.now(); await page.waitForTimeout(3000);
for (let i = 0; i < 12 && !crashed; i++) { const a = Date.now(); const r = await Promise.race([page.evaluate(() => document.querySelectorAll('.flow-place').length).catch((e) => 'gone: ' + String(e).slice(0, 60)), new Promise((ok) => setTimeout(ok, 4000, 'the page does not answer'))]); console.log(((Date.now() - t) / 1000).toFixed(0) + ' s:', r, `(${Date.now() - a} ms)`); await new Promise((ok) => setTimeout(ok, 1000)); }
console.log('tab crashed:', crashed, 'errors:', wrong); setTimeout(() => process.exit(0), 3000); await browser.close(); process.exit(0);
