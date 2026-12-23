import { chromium } from '/opt/npm-tools/node_modules/playwright/index.mjs';
const browser = await chromium.launch({ headless: true, executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
const page = await browser.newPage({ viewport: { width: 1336, height: 960 }, colorScheme: 'dark' });
const errors = []; page.on('console', (m) => m.type() === 'error' && errors.push(m.text())); page.on('pageerror', (e) => errors.push(String(e)));
await page.goto(process.argv[2]);
const where = () => page.evaluate(() => [...document.querySelectorAll('.token')].slice(0, 2).map((t) => +(+t.getAttribute('cx')).toFixed(1)));
const a = await where(); await page.waitForTimeout(700); const b = await where();
console.log('tokens move:', JSON.stringify(a), '->', JSON.stringify(b), '| tokens:', await page.locator('.token').count() - 1);
await page.locator('.place').nth(0).click();
console.log('picked:', await page.locator('#picked h2').textContent(), '| focus on:', await page.evaluate(() => document.activeElement.getAttribute('aria-label')));
await page.getByRole('button', { name: 'Haftaları oynat' }).click();
const seen = [];
for (let i = 0; i < 9; i++) { seen.push(await page.locator('#window').textContent()); await page.waitForTimeout(2200); }
console.log('played:', [...new Set(seen)].join(' | '));
console.log('button after the last week:', await page.locator('#play').textContent());
await page.keyboard.press('Tab');
console.log('errors:', errors.length ? errors : 'none');
await browser.close();
