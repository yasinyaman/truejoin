// Draws random flows (routes.py) with the console's own flowmap.js and counts what lies over what.
//   node routes.mjs flows.json [http://127.0.0.1:8811] [out.png number]
import { readFileSync } from 'node:fs';
const { chromium } = await import(`${process.env.PLAYWRIGHT || '/opt/npm-tools/node_modules/playwright'}/index.mjs`);
const [file, site = 'http://127.0.0.1:8811', out, which] = process.argv.slice(2);
const flows = JSON.parse(readFileSync(file, 'utf8'));
const browser = await chromium.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-background-networking'] });
const page = await browser.newPage({ viewport: { width: 1336, height: 900 } });
page.on('pageerror', (e) => console.log('error', String(e)));
await page.goto(`${site}/ui`);
await page.waitForFunction(() => typeof flowDrawing === 'function');
const found = await page.evaluate((flows) => {
  document.body.replaceChildren();
  const holder = document.createElement('div');
  holder.id = 'view-flows';
  document.body.append(holder);
  const all = { flows: 0, moves: 0, boxesOverBoxes: 0, ribbonsThroughBoxes: 0, wordsOverBoxes: 0, wordsOverWords: 0, where: [] };
  flows.forEach((flow, number) => {
    const order = Object.fromEntries(flow.names.map((n, i) => [n, i]));
    const drawing = flowDrawing({ names: flow.names, positions: flow.positions, boxHigh: 162, most: 0, label: '', box() {}, moves: flow.moves.map(([from, to, n]) => ({ from, to, objects: n, count: String(n), days: '14.3 days', title: '', back: order[from] > order[to], crossing: 14 })) }, 980);
    holder.replaceChildren(drawing.root);
    const rect = (e) => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; };
    const meet = (p, q, by = 1) => p[0] + by < q[2] && q[0] + by < p[2] && p[1] + by < q[3] && q[1] + by < p[3];
    const boxes = Object.entries(drawing.nodes).map(([name, g]) => [name, rect(g.querySelector('rect'))]);
    all.flows++;
    boxes.forEach(([, p], i) => boxes.slice(i + 1).forEach(([, q]) => meet(p, q) && all.boxesOverBoxes++));
    const origin = drawing.root.getBoundingClientRect();
    for (const path of drawing.root.querySelectorAll('.flow-ribbon')) {
      all.moves++;
      const [from, to] = path.dataset.move.split(' '), length = path.getTotalLength(), half = Number(path.getAttribute('stroke-width')) / 2;
      const through = new Set();
      for (let s = 0; s <= length; s += 4) {
        const p = path.getPointAtLength(s), x = p.x + origin.left, y = p.y + origin.top;
        for (const [name, b] of boxes) if (x > b[0] - half + 1 && x < b[2] + half - 1 && y > b[1] - half + 1 && y < b[3] + half - 1 && ((name !== from && name !== to) || (x > b[0] + 1 && x < b[2] - 1 && y > b[1] + 1 && y < b[3] - 1))) through.add(name);
      }
      if (through.size) { all.ribbonsThroughBoxes++; all.where.push(`${number}: ${from} > ${to} through ${[...through]}`); }
    }
    const words = [...drawing.root.querySelectorAll('.flow-count, text.flow-days')].map((t) => rect(t));
    for (const w of words) if (boxes.some(([, b]) => meet(w, b, 2))) { all.wordsOverBoxes++; all.where.push(`${number}: words`); }
    words.forEach((p, i) => words.slice(i + 1).forEach((q) => meet(p, q, 3) && all.wordsOverWords++));
  });
  return all;
}, flows);
const { where, ...counts } = found;
console.log(JSON.stringify(counts));
for (const line of where.slice(0, 40)) console.log('  ', line);
if (out) {
  await page.evaluate(({ flow }) => {
    const order = Object.fromEntries(flow.names.map((n, i) => [n, i]));
    const drawing = flowDrawing({ names: flow.names, positions: flow.positions, boxHigh: 162, most: 0, label: '', box(name, g) { g.append(svg('text', { x: 14, y: 40 }, name)); }, moves: flow.moves.map(([from, to, n]) => ({ from, to, objects: n, count: String(n), days: '14.3 days', title: '', back: order[from] > order[to], crossing: 14 })) }, 980);
    document.getElementById('view-flows').replaceChildren(drawing.root);
  }, { flow: flows[Number(which)] });
  await page.locator('svg.flow-map').screenshot({ path: out });
}
await browser.close();
