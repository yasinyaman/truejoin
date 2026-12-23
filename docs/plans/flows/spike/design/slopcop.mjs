// Runs Design Slop Cop (github.com/AdrianKrebs/design-slop-cop, pinned at e2fab6c, in
// /home/claude/untrusted/slopcop) on one address with the Chrome of this machine.
//   node /home/claude/tools/slopcop.mjs <url> [--json] [--shots DIR]
import { execFileSync } from 'node:child_process';
const ROOT = '/home/claude/untrusted/slopcop', PIN = 'e2fab6c';
const head = execFileSync('git', ['-C', ROOT, 'rev-parse', '--short=7', 'HEAD']).toString().trim();
const dirty = execFileSync('git', ['-C', ROOT, 'status', '--porcelain', '--untracked-files=no']).toString().trim();
if (head !== PIN || dirty) { console.error(`checkout is not the reviewed one (${head}${dirty ? ', changed' : ''})`); process.exit(2); }
const { chromium } = await import(ROOT + '/node_modules/playwright/index.mjs');
const { buildDetectorSource } = await import(ROOT + '/src/detector.js');
const { analyzePage } = await import(ROOT + '/src/run.js');
const args = process.argv.slice(2), url = args.find((a) => /^https?:\/\//.test(a));
if (!url) { console.error('usage: slopcop.mjs <http(s) url> [--json] [--shots DIR]'); process.exit(1); }
const shots = args.includes('--shots') ? args[args.indexOf('--shots') + 1] : '/tmp/slopcop-shots';
const browser = await chromium.launch({ headless: true, executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
const result = await analyzePage(browser, url, buildDetectorSource(), { screenshotDir: shots });
await browser.close();
if (result.error) { console.error('error:', result.error); process.exit(3); }
if (args.includes('--json')) {
  console.log(JSON.stringify({ url: result.url, score: result.score, tier: result.tierLabel, flagged: result.patternsFlagged, total: result.patternsTotal,
    patterns: result.patterns.map((p) => ({ id: p.id, label: p.shortLabel, triggered: p.triggered, evidence: p.evidence })) }, null, 1));
} else {
  console.log(`${result.url}\n${result.tierLabel}: score ${result.score}/100, ${result.patternsFlagged}/${result.patternsTotal} patterns`);
  for (const p of result.patterns) console.log(`  ${p.triggered ? 'FLAG ' : 'clean'} ${p.shortLabel}${p.triggered ? '  ' + JSON.stringify(p.evidence) : ''}`);
}
