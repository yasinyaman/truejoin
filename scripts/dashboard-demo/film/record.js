// Films one part of the dashboard demo against the running setup
// (scripts/dashboard-demo, `make dashboard-demo-up`). The parts follow one
// another: each starts where the one before left the console and Superset.
//
//   node scripts/dashboard-demo/film/record.js setup        # plays demo-out/film/setup.cast (terminal.py)
//   node scripts/dashboard-demo/film/record.js database     # ... catalog, superset, discovery, publishing, dashboard, updates
//   node scripts/dashboard-demo/film/record.js cards        # the title card of each part, as PNG
//
// Each writes demo-out/film/NN-<part>.webm and NN-<part>.json (when each caption
// was shown); join.sh encodes and joins them, tr_md.js writes the Turkish.
// The README beside this file has the whole sequence. Nothing is drawn: every
// screen is the console's or Superset's own, answering for real. The pointer
// and the caption are overlay.js's, for the film only.
"use strict";
const fs = require("fs");
const path = require("path");
const { spawn } = require("child_process");
const { chromium } = require("playwright");
const { drawOverlay } = require("../../demo/overlay");
const { PARTS } = require("./captions");

const CONSOLE = process.env.TRUEJOIN_URL || "http://localhost:8000";
const SUPERSET = process.env.SUPERSET_URL || "http://localhost:8088";
// The sample key of console.yaml, and Superset's sample account: both public.
const KEY = "demo-dashboards-admin-7d2c5e91";
const OUT = path.resolve(process.env.OUT || "demo-out", "film");
const SIZE = { width: 1280, height: 720 };
const TITLE = "Satış (demo)";
const ROOT = path.resolve(__dirname, "../../..");
// The chart renamed by hand in part `updates`, and its name after.
const CHART = "Ürün grubu kırılımında Tutar";
const RENAMED = "Ürün grubuna göre ciro";
// The README's four breakdowns: product group, customer segment, city, sales rep.
const BREAKDOWNS = ["t2.ad", "t3.segment", "t4.ad", "t6.ad_soyad"];

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
const which = process.argv[2];
const index = PARTS.findIndex((p) => p.slug === which);
if (which !== "cards" && index < 0) {
  console.error(`usage: record.js <${PARTS.map((p) => p.slug).join("|")}|cards>`);
  process.exit(2);
}

async function film(browser, part, body, { storage } = {}) {
  const name = `${String(index + 1).padStart(2, "0")}-${part.slug}`;
  const context = await browser.newContext({
    viewport: SIZE,
    recordVideo: { dir: OUT, size: SIZE },
    colorScheme: "light",
    storageState: storage && fs.existsSync(storage) ? storage : undefined,
  });
  const page = await context.newPage();
  const started = Date.now();
  const shown = [];
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.addInitScript(() => {
    try {
      localStorage.setItem("truejoin-console-lang", "en");
    } catch {}
  });
  await page.addInitScript(drawOverlay);

  const say = async (key, hold = 0) => {
    const line = key ? part.lines[key] : null;
    if (key && !line) throw new Error(`no caption ${part.slug}.${key}`);
    shown.push({ key, at: (Date.now() - started) / 1000 });
    // A dialog opened since sits in the top layer too: the caption is put back above it.
    await page.evaluate((t) => {
      if (!window.__demo) return;
      window.__demo.raise();
      window.__demo.say(t);
    }, line ? line.en : "");
    if (hold) await sleep(hold);
  };
  const point = async (target, steps = 22) => {
    const locator = typeof target === "string" ? page.locator(target).first() : target;
    await locator.scrollIntoViewIfNeeded();
    const box = await locator.boundingBox();
    await page.mouse.move(box.x + box.width / 2, box.y + Math.min(box.height / 2, 24), { steps });
    await sleep(140);
  };
  const click = async (target) => {
    await point(target);
    await page.mouse.down();
    await sleep(70);
    await page.mouse.up();
    await sleep(300);
  };
  const type = async (target, text, delay = 40) => {
    await click(target);
    await page.keyboard.type(text, { delay });
  };
  // Scrolls an element up the page, clear of the caption at its foot.
  const bring = async (target, offset = 90) => {
    const locator = typeof target === "string" ? page.locator(target).first() : target;
    await locator.evaluate((at, off) => {
      const scroller = at.closest(".side-panel .body, dialog .body, dialog") || null;
      const box = at.getBoundingClientRect();
      if (scroller && scroller.scrollHeight > scroller.clientHeight) scroller.scrollBy({ top: box.top - off, behavior: "smooth" });
      else window.scrollBy({ top: box.top - off, behavior: "smooth" });
    }, offset);
    await sleep(800);
  };
  const raise = () => page.evaluate(() => window.__demo && window.__demo.raise());

  await body({ page, say, point, click, type, bring, raise, context });
  await say("");
  await sleep(600);
  const video = page.video();
  await context.close();
  fs.renameSync(await video.path(), path.join(OUT, `${name}.webm`));
  fs.writeFileSync(path.join(OUT, `${name}.json`), JSON.stringify({ part: part.slug, length: (Date.now() - started) / 1000, shown }, null, 1));
  if (errors.length) console.error("page errors:", errors);
  console.log(`${name}: ${((Date.now() - started) / 1000).toFixed(1)} s, ${shown.length} captions`);
}

// The side panel the console opens forms in.
const panel = (page) => page.locator("dialog.side-panel[open]");
const signedIn = async (page) => {
  await page.addInitScript((key) => sessionStorage.setItem("truejoin-console-key", key), KEY);
};
const supersetLogin = path.join(OUT, "superset-session.json");

// Superset's page is shown only once it is drawn: something of `ready` on it and
// no loading indicator for a moment. The caption waits for it, not the other way.
const settled = async (page, ready = "[data-test=chart-container]") => {
  await page.waitForFunction((sel) => {
    const now = Date.now();
    const busy = [...document.querySelectorAll("[data-test=loading-indicator]")].some((e) => e.getClientRects().length);
    if (busy || !document.querySelector(sel) || window.__busyAt === undefined) {
      window.__busyAt = now;
      return false;
    }
    return now - window.__busyAt > 700;
  }, ready, { timeout: 120000, polling: 100 });
};

// A terminal on the page, the way part `setup` shows one.
const terminalPage = async (page, xterm, rows) => {
  await page.setContent(`<!doctype html><html><head><meta charset="utf-8"><style>
    html,body{margin:0;height:100%;background:#161616}
    #head{height:56px;display:flex;align-items:center;gap:14px;padding:0 28px;color:#f4f4f4;border-bottom:1px solid #393939;font:16px "IBM Plex Sans",system-ui,sans-serif}
    #head b{font-size:19px} #head span{color:#a8a8a8}
    #wrap{padding:12px 24px 0 24px}</style></head>
    <body><div id="head"><b>truejoin</b><span>scripts/dashboard-demo</span></div><div id="wrap"><div id="t"></div></div></body></html>`);
  // setContent wrote a new document: the overlay is drawn into it again.
  await page.evaluate(() => delete window.__demo);
  await page.evaluate(drawOverlay);
  await page.addStyleTag({ path: path.join(xterm, "css/xterm.css") });
  await page.addScriptTag({ path: path.join(xterm, "lib/xterm.js") });
  await page.evaluate((size) => {
    window.term = new Terminal({ cols: size.cols, rows: size.rows, fontSize: 15, lineHeight: 1.1, fontFamily: '"DejaVu Sans Mono", monospace', theme: { background: "#161616", foreground: "#e0e0e0" } });
    window.term.open(document.getElementById("t"));
  }, rows);
};
const XTERM = path.resolve(process.env.XTERM || "demo-out/node_modules/@xterm/xterm");

const parts = {
  // 1. The terminal: a session terminal.py kept, played in xterm.js.
  async setup(browser, part) {
    const cast = fs.readFileSync(path.join(OUT, "setup.cast"), "utf8").trim().split("\n");
    // [text in the output, caption, how long to hold it]
    const cues = [
      ["make dashboard-demo-down", "down", 2600],
      ["up -d --wait", "up", 3800],
      ["[+] up 5/5", "started", 3600],
      ["ps --format", null, 0],
      ["PORTS", "ps", 4200],
      ["grep -v", null, 0],
      ["database_store:", "config", 4200],
      ["superset:", "superset", 4200],
      ["connections:", "connections", 5200],
    ];
    await film(browser, part, async ({ page, say }) => {
      const head = JSON.parse(cast[0]);
      await terminalPage(page, XTERM, { cols: head.width, rows: head.height });
      await sleep(800);
      let prev = 0;
      let seen = "";
      let cue = 0;
      // The wait for the containers to be healthy is shown five times faster (the caption says so).
      let speed = 1;
      for (const line of cast.slice(1)) {
        const [at, , data] = JSON.parse(line);
        await sleep(Math.min(((at - prev) * 1000) / speed, 1500));
        prev = at;
        await page.evaluate((d) => new Promise((done) => window.term.write(d, done)), data);
        seen += data;
        while (cue < cues.length && seen.includes(cues[cue][0])) {
          const [, key, hold] = cues[cue++];
          speed = key === "up" ? 5 : 1;
          if (key) await say(key, hold);
        }
      }
      if (cue < cues.length) throw new Error(`the session never showed: ${cues[cue][0]}`);
      await sleep(2500);
    });
  },

  // 2. Sign in, add the database, see it served.
  async database(browser, part) {
    await film(browser, part, async ({ page, say, point, click, type, bring }) => {
      await page.goto(`${CONSOLE}/ui`);
      await sleep(1200);
      await say("signin");
      await type("#key", KEY, 30);
      await click("#connect");
      await page.waitForSelector("#account:not([hidden])", { timeout: 15000 });
      await sleep(1500);
      await click("#tab-admin");
      await click("#nav-databases");
      await page.waitForSelector("#pane-databases:not([hidden])");
      await say("empty", 3200);
      await click(page.locator("#databases-actions cds-button"));
      const form = panel(page).locator("form");
      await form.waitFor();
      await say("form");
      await type(form.locator("input[name=name]"), "satis");
      await form.locator("select[name=type]").selectOption("postgresql");
      await point(form.locator("select[name=type]"));
      await sleep(500);
      await page.locator("input[name=host]").fill("");
      await type(form.locator("input[name=host]"), "db");
      await form.locator("input[name=port]").fill("");
      await type(form.locator("input[name=port]"), "5432");
      await type(form.locator("input[name=database]"), "satis");
      await type(form.locator("input[name=username]"), "satis_tj");
      await say("wrong");
      await type(form.locator("input[name=password]"), "not-the-password");
      await click(form.locator("cds-button", { hasText: "Test connection" }));
      await panel(page).locator("[role=status].error:not(:empty)").waitFor({ timeout: 30000 });
      await bring(panel(page).locator("[role=status]"), 260);
      await sleep(3600);
      await say("test");
      await form.locator("input[name=password]").fill("");
      await type(form.locator("input[name=password]"), "satis_tj");
      await click(form.locator("cds-button", { hasText: "Test connection" }));
      await page.waitForFunction(() => {
        const s = document.querySelector("dialog.side-panel[open] [role=status]");
        return s && s.textContent.trim() && !s.classList.contains("error") && !/Trying/i.test(s.textContent);
      }, null, { timeout: 30000 });
      await sleep(3000);
      await say("add");
      await click(form.locator("cds-button").first());
      await page.locator("#pane-databases tbody tr", { hasText: "satis" }).waitFor({ timeout: 60000 });
      await sleep(800);
      await say("added");
      await point(page.locator("#pane-databases tbody tr", { hasText: "satis" }));
      await sleep(3800);
      await click("#tab-query");
      await page.locator("#tables", { hasText: "siparis_kalemi" }).waitFor({ timeout: 30000 });
      await say("query");
      await point(page.locator("#tables").getByText("siparis_kalemi", { exact: true }).first());
      await sleep(3600);
      await say("count");
      await type("#input", "select durum, count(*) as orders, cast(sum(toplam_tutar) as decimal(14, 2)) as amount\nfrom satis.siparis\ngroup by durum order by orders desc", 22);
      await click("#run");
      await page.waitForSelector("#result table", { timeout: 60000 });
      await sleep(600);
      await point("#result table");
      await sleep(4500);
    });
  },

  // 3. The catalog Truejoin keeps of satis, approved: names, and the link not declared.
  async catalog(browser, part) {
    await film(browser, part, async ({ page, say, point, click, bring }) => {
      await signedIn(page);
      await page.goto(`${CONSOLE}/ui#catalog/satis`);
      const nav = page.locator("#view-catalog nav");
      await nav.getByText("siparis_kalemi", { exact: true }).waitFor({ timeout: 30000 });
      await sleep(1500);
      await say("screen");
      await point(page.locator("#view-catalog .badge, #view-catalog cds-tag", { hasText: "Approved" }).first());
      await sleep(3800);
      await say("tables");
      await point(page.locator("#view-catalog", { hasText: "8 Approved" }).getByText(/8 tables/).first());
      await sleep(2400);
      await click(nav.getByText("personel", { exact: true }));
      const name = page.locator('#view-catalog input[aria-label="Table name"]');
      await name.waitFor({ timeout: 30000 });
      await sleep(1000);
      await say("name");
      await point(name);
      await sleep(3200);
      const language = page.locator("#view-catalog select[aria-label=Language]");
      await point(language);
      await language.selectOption("tr");
      await sleep(600);
      await click(nav.getByText("personel", { exact: true }));
      await page.waitForFunction(() => [...document.querySelectorAll("#view-catalog input")].some((i) => i.value === "Satış temsilcisi"), null, { timeout: 30000 });
      await sleep(800);
      await say("tr");
      await point(page.locator('#view-catalog input[aria-label="Table name"]'));
      await sleep(3600);
      await click(nav.getByText("siparis", { exact: true }));
      const link = page.locator("#view-catalog li", { hasText: "personel_id" });
      await link.waitFor({ timeout: 30000 });
      await sleep(800);
      await bring(page.locator("#view-catalog tr", { hasText: "personel_id" }), 200);
      await say("rel");
      await point(page.locator("#view-catalog tr", { hasText: "personel_id" }));
      await sleep(3800);
      await bring(link, 260);
      await say("verified");
      await point(link.locator(".badge, cds-tag").first());
      await sleep(4200);
      await say("read", 5200);
    });
  },

  // 4. The Superset settings in the console, and Superset's own connection.
  async superset(browser, part) {
    await film(browser, part, async ({ page, say, point, click, type, bring }) => {
      await signedIn(page);
      await page.goto(`${CONSOLE}/ui#admin/settings`);
      await page.waitForSelector("#pane-settings:not([hidden])");
      await sleep(1500);
      await say("settings", 3200);
      await click(page.locator("#view-admin nav a", { hasText: "Startup (file only)" }));
      await sleep(1200);
      await say("startup", 2800);
      await bring(page.locator("code, .muted, small", { hasText: "superset.url" }).first(), 140);
      await sleep(600);
      await say("superset");
      await point(page.locator("code, .muted, small", { hasText: "superset.url" }).first());
      await sleep(2200);
      await point(page.locator("code, .muted, small", { hasText: "superset.password" }).first());
      await sleep(2200);
      await bring(page.locator("code, .muted, small", { hasText: "superset.connections" }).first(), 330);
      await point(page.locator("code, .muted, small", { hasText: "superset.connections" }).first());
      await sleep(2600);

      await page.goto(`${SUPERSET}/login/`);
      await page.waitForSelector("#username");
      await sleep(800);
      await say("login");
      await type("#username", "admin", 80);
      await type("#password", "admin", 80);
      await click("[type=submit]");
      await page.waitForURL(/superset\/welcome|dashboard\/list/, { timeout: 60000 });
      await page.context().storageState({ path: supersetLogin });
      await sleep(1500);
      await click(page.locator("text=Settings").first());
      await sleep(900);
      await click(page.locator(".ant-dropdown:visible, .ant-menu-submenu-popup:visible").locator("text=Database Connections").first());
      await page.locator("tr", { hasText: TITLE }).waitFor({ timeout: 60000 });
      await sleep(1000);
      await say("list");
      await point(page.locator("tr", { hasText: TITLE }));
      await sleep(2200);
      await click(page.locator("tr", { hasText: TITLE }).locator("[data-test=database-edit]"));
      await page.locator(".ant-modal").waitFor();
      await sleep(1200);
      await say("uri");
      await point(page.locator(".ant-modal input").nth(1));
      await sleep(4200);
      await say("test");
      await click(page.locator(".ant-modal button", { hasText: "Test connection" }));
      await page.locator("text=Connection looks good!").waitFor({ timeout: 30000 });
      await sleep(3200);
      await say("own", 5200);
      await click(page.locator(".ant-modal button", { hasText: "Close" }));
      await sleep(1000);
    });
  },

  // 5. Find a dashboard, answer, change an answer, certify.
  async discovery(browser, part) {
    await film(browser, part, async ({ page, say, point, click, bring }) => {
      await signedIn(page);
      await page.goto(`${CONSOLE}/ui#admin/dashboards`);
      await page.waitForSelector("#pane-dashboards:not([hidden]) #dashboards-body h3");
      await sleep(1500);
      await say("page", 3000);
      await click(page.locator("#dashboards-actions cds-button"));
      await panel(page).locator("select[name=database]").waitFor();
      await say("start", 3200);
      await click(panel(page).locator("cds-button", { hasText: "Start" }));
      const question = panel(page).locator("form.question");
      const next = async () => {
        const before = await panel(page).innerText();
        await click(question.locator("cds-button", { hasText: "Next" }));
        await page.waitForFunction((b) => document.querySelector("dialog.side-panel[open]")?.innerText !== b, before, { timeout: 120000 });
        await sleep(900);
      };
      const choose = async (label) => {
        const choice = question.locator("label.choice", { hasText: label }).first();
        const box = choice.locator("input");
        if (!(await box.isChecked())) await click(choice);
        else await point(choice);
        await sleep(600);
      };
      await question.waitFor({ timeout: 120000 });
      await say("survey");
      await point(panel(page).locator(".walk li").first());
      await sleep(4200);
      const note = panel(page).locator(".walk p.muted", { hasText: "approved catalog was read" });
      await bring(note, 260);
      await say("catalog");
      await point(note);
      await sleep(5200);

      await bring(question, 120);
      await say("rows");
      await point(question.locator("label.choice").first());
      await sleep(2800);
      await choose("onaylandi");
      await sleep(1500);
      await next();

      await bring(question, 120);
      await say("date");
      await point(question.locator("label.choice").first());
      await sleep(2000);
      // The other date first: changed again below with Change.
      await choose("olusturma");
      await next();

      await say("change");
      const asked = panel(page).locator(".asked li").nth(1);
      await point(asked);
      await sleep(1600);
      await click(asked.locator("cds-button, button", { hasText: "Change" }));
      await question.waitFor();
      await bring(question, 120);
      await choose("siparis_tarihi");
      await say("again", 1800);
      await next();

      await bring(question, 120);
      await say("currency");
      await choose("TRY");
      await sleep(1500);
      await next();

      await bring(question, 120);
      await say("dims");
      await sleep(2600);
      await say("names");
      await point(question.locator("details summary", { hasText: "Satış temsilcisi" }).first());
      await sleep(4200);
      // Each breakdown is a group of the menu; its first line is the amount by it.
      const groups = question.locator("details", { has: page.locator("summary", { hasText: /^By / }) });
      for (let i = 0; i < (await groups.count()); i++) {
        const summary = groups.nth(i).locator("summary");
        const said = await summary.innerText();
        const want = BREAKDOWNS.some((w) => said.includes(`: ${w} (`));
        const amount = groups.nth(i).locator("label.choice").first();
        if ((await amount.locator("input").isChecked()) === want) continue;
        if (!(await groups.nth(i).evaluate((d) => d.open))) await click(summary);
        await click(amount);
      }
      await say("picked", 2600);
      await next();

      await panel(page).locator(".walk h3").first().waitFor({ timeout: 120000 });
      await bring(panel(page).locator(".walk h3").first(), 80);
      await say("preview", 4200);
      await bring(panel(page).locator(".preview figure", { has: page.locator("svg") }).first(), 80);
      await sleep(3200);
      await bring(panel(page).locator(".walk details.detail summary"), 80);
      await click(panel(page).locator(".walk details.detail summary"));
      await say("profile", 4200);
      await bring(panel(page).locator(".walk details.detail table"), 80);
      await sleep(2600);
      const joined = panel(page).locator(".walk tr", { hasText: "personel as" }).first();
      await say("joined");
      await point(joined.locator("td").last());
      await sleep(4200);
      await bring(panel(page).locator(".walk details.checks summary"), 80);
      await click(panel(page).locator(".walk details.checks summary"));
      await say("checks");
      await point(panel(page).locator(".walk tr", { hasText: "header_matches_lines" }));
      await sleep(4500);
      await say("certify");
      await click(panel(page).locator("cds-button", { hasText: "Certify and keep" }));
      await page.waitForSelector("#dashboards-body table tbody tr", { timeout: 60000 });
      await panel(page).locator("form p", { hasText: "not published yet" }).waitFor({ timeout: 60000 });
      await page.keyboard.press("Escape"); // publishing is the next part's
      await sleep(900);
      await say("kept");
      await point(page.locator("#dashboards-body tbody tr").first());
      await sleep(4200);
    });
  },

  // 6. Publish: state, grants, title, totals.
  async publishing(browser, part) {
    await film(browser, part, async ({ page, say, point, click, type, bring }) => {
      await signedIn(page);
      await page.goto(`${CONSOLE}/ui#admin/dashboards`);
      await page.waitForSelector("#dashboards-body tbody tr");
      await sleep(1200);
      await say("open");
      await click(page.locator("#dashboards-body tbody tr").first().locator("cds-button", { hasText: "Publish" }));
      const form = panel(page).locator("form");
      await form.locator("p", { hasText: "not published yet" }).waitFor({ timeout: 60000 });
      await say("state");
      await point(form.locator("p", { hasText: "not published yet" }));
      await sleep(2400);
      await say("grants");
      await click(form.locator("details.grants summary"));
      await sleep(600);
      await bring(form.locator("details.grants pre"), 120);
      await point(form.locator("details.grants pre"));
      await sleep(5200);
      await say("title");
      await type(form.locator("input[name=title]"), TITLE, 70);
      await sleep(1200);
      await say("publish");
      await click(form.locator("cds-button").first());
      await panel(page).locator(".published").waitFor({ timeout: 240000 });
      await sleep(800);
      await bring(panel(page).locator(".published"), 80);
      await say("done", 2400);
      await say("totals");
      await point(panel(page).locator(".published tr", { hasText: "total_1" }));
      await sleep(6000);
    });
  },

  // 7. The dashboard in Superset, filtered.
  async dashboard(browser, part) {
    await film(browser, part, async ({ page, say, point, click }) => {
      await signedIn(page);
      await page.goto(`${CONSOLE}/ui#admin/dashboards`);
      await page.waitForSelector("#dashboards-body tbody tr");
      await click(page.locator("#dashboards-body tbody tr").first().locator("cds-button", { hasText: "Publish" }));
      const link = panel(page).locator("form a", { hasText: "Open" }).first();
      await link.waitFor({ timeout: 60000 });
      await say("open");
      await point(link);
      await sleep(1600);
      const url = await link.getAttribute("href");
      await page.goto(url);
      await page.locator("text=Zaman içinde Tutar").waitFor({ timeout: 90000 });
      await sleep(6000);
      await say("kpis");
      await point(page.locator("text=35.5M").first());
      await sleep(2400);
      await point(page.locator("text=11,939").first());
      await sleep(2600);
      await say("filters");
      await point(page.locator("text=Filters and controls"));
      await sleep(3600);
      await say("pick");
      await click(page.locator(".ant-select", { hasText: "4 options" }));
      await sleep(900);
      await click(page.locator(".ant-select-dropdown:visible .ant-select-item", { hasText: "Horeca" }));
      await page.keyboard.press("Escape");
      await sleep(600);
      await click(page.locator("button", { hasText: "Apply filters" }));
      await sleep(6000);
      await say("applied");
      await point(page.locator("text=10.8M").first());
      await sleep(4200);
      await say("charts");
      await page.mouse.move(760, 480, { steps: 15 });
      for (let i = 0; i < 3; i++) {
        for (let s = 0; s < 12; s++) {
          await page.mouse.wheel(0, 90);
          await sleep(240);
        }
        await sleep(2600);
      }
      await page.mouse.wheel(0, -5000);
      await sleep(1200);
      await say("locked");
      await click(page.locator("[data-test=actions-trigger]").first());
      await sleep(3800);
      await page.keyboard.press("Escape");
      await sleep(800);
    }, { storage: supersetLogin });
  },

  // 8. Changed by hand, written over on purpose, audited, removed. It starts in
  // the console, as the part before did, and every move between the console,
  // Superset and the terminal is a click or a command on screen.
  async updates(browser, part) {
    await film(browser, part, async ({ page, say, point, click, bring }) => {
      page.on("dialog", (d) => d.accept());
      await signedIn(page);
      await page.goto(`${CONSOLE}/ui#admin/dashboards`);
      await page.waitForSelector("#dashboards-body tbody tr");
      await sleep(1200);
      await click(page.locator("#dashboards-body tbody tr").first().locator("cds-button", { hasText: "Publish" }));
      const link = panel(page).locator("form a", { hasText: "Open" }).first();
      await link.waitFor({ timeout: 60000 });
      await say("open");
      await point(link);
      await sleep(1800);
      const url = await link.getAttribute("href");
      // The link opens a new tab; the film follows it in this one.
      await page.goto(url);
      await settled(page);
      const title = page.getByText(CHART, { exact: true }).first();
      await title.waitFor({ timeout: 90000 });
      await sleep(1200);
      await say("edit");
      await point(title);
      await sleep(2400);
      await click(title);
      const input = page.locator("[data-test=editable-title-input]").first();
      await input.waitFor({ timeout: 90000 });
      await settled(page, "[data-test=editable-title-input]");
      await sleep(1200);
      await click(input);
      await page.keyboard.press("Control+A");
      await page.keyboard.type(RENAMED, { delay: 70 });
      await page.keyboard.press("Enter");
      await say("typed", 2200);
      await click(page.locator("button", { hasText: "Save" }).first());
      const dialog = page.locator(".ant-modal", { hasText: "Save chart" });
      await dialog.waitFor({ timeout: 30000 });
      await sleep(900);
      await say("nosave");
      await point(dialog.getByText("Save (Overwrite)"));
      await sleep(3600);
      await point(dialog.getByText("A new chart will be created."));
      await sleep(2600);
      await click(dialog.locator("button", { hasText: "Cancel" }));
      await sleep(900);

      // The terminal, written as the command runs: terminal.py, live.
      await terminalPage(page, XTERM, { cols: 100, rows: 14 });
      await sleep(900);
      await say("api");
      const cast = path.join(OUT, "rename.cast");
      fs.rmSync(cast, { force: true });
      const child = spawn("python3", [path.join(__dirname, "terminal.py"), "rename", cast], { cwd: ROOT, stdio: "inherit" });
      const exited = new Promise((done) => child.on("exit", done));
      let ended = null;
      exited.then((code) => (ended = code));
      let used = 0;
      for (;;) {
        const lines = fs.existsSync(cast) ? fs.readFileSync(cast, "utf8").split("\n").slice(0, -1) : [];
        for (; used < lines.length; used++) {
          if (used === 0) continue; // the header
          const [, , data] = JSON.parse(lines[used]);
          await page.evaluate((d) => new Promise((done) => window.term.write(d, done)), data);
        }
        if (ended !== null) break;
        await sleep(40);
      }
      if (ended !== 0) throw new Error(`terminal.py rename exited ${ended}`);
      const shown = await page.evaluate(() => {
        const b = window.term.buffer.active;
        return Array.from({ length: b.length }, (_, i) => b.getLine(i)?.translateToString() || "").join("\n");
      });
      if (!shown.includes(`'${RENAMED}'`)) throw new Error(`the rename did not show: ${shown}`);
      await sleep(3400);

      await page.goto(url);
      await settled(page);
      await page.getByText(RENAMED, { exact: true }).first().waitFor({ timeout: 90000 });
      await sleep(1000);
      await say("renamed");
      await point(page.getByText(RENAMED, { exact: true }).first());
      await sleep(3600);

      await page.goto(`${CONSOLE}/ui#admin/dashboards`);
      await page.waitForSelector("#dashboards-body tbody tr");
      await sleep(1000);
      await say("again");
      await click(page.locator("#dashboards-body tbody tr").first().locator("cds-button", { hasText: "Publish" }));
      const form = panel(page).locator("form");
      const changed = form.locator("p", { hasText: "changed there since" });
      await changed.waitFor({ timeout: 60000 });
      await sleep(800);
      await say("drift");
      await point(form.locator("li", { hasText: "was changed" }).first());
      await sleep(4200);
      await page.locator("input[name=title]").fill(TITLE);
      await click(form.locator("cds-button").first());
      const over = panel(page).locator("cds-button", { hasText: "Write over it" });
      await over.waitFor({ timeout: 120000 });
      await bring(over, 260);
      await say("refused", 3800);
      await say("over");
      await click(over);
      await panel(page).locator(".published").waitFor({ timeout: 240000 });
      await sleep(800);
      await bring(panel(page).locator(".published"), 80);
      await say("updated");
      await point(panel(page).locator(".published table"));
      await sleep(3800);

      await page.goto(url);
      await settled(page);
      await page.getByText(CHART, { exact: true }).first().waitFor({ timeout: 90000 });
      await sleep(1000);
      await say("restored");
      await point(page.getByText(CHART, { exact: true }).first());
      await sleep(3800);

      await page.goto(`${CONSOLE}/ui#admin/audit`);
      await page.waitForSelector("#pane-audit:not([hidden])");
      await sleep(1200);
      const apply = page.locator("#pane-audit cds-button", { hasText: "Apply" }).first();
      if (await apply.count()) await click(apply);
      await page.locator("#pane-audit table tbody tr").first().waitFor({ timeout: 30000 });
      await sleep(800);
      await say("audit");
      await bring(page.locator("#pane-audit table"), 120);
      const published = page.locator("#pane-audit tbody tr", { hasText: /publish/i }).first();
      if (await published.count()) await point(published);
      await sleep(5200);

      await click("#nav-dashboards");
      await page.waitForSelector("#dashboards-body tbody tr");
      await sleep(1000);
      await say("remove");
      await click(page.locator("#dashboards-body tbody tr").first().locator("cds-button, button", { hasText: "Remove from Superset" }));
      await sleep(1600);
      await click(page.locator("cds-modal[open] cds-modal-footer-button[kind=danger]"));
      await page.locator("#dashboards-status", { hasText: "Removed from Superset" }).waitFor({ timeout: 120000 });
      await say("removed");
      await point("#dashboards-status");
      await sleep(3200);

      await page.goto(`${SUPERSET}/dashboard/list/`);
      await settled(page, "[data-test=listview-table], .ant-empty, [data-test=empty-state]");
      await sleep(600);
      await say("gone");
      await point(page.locator("[data-test=listview-table], .ant-empty, [data-test=empty-state]").first());
      await sleep(3000);

      await page.goto(`${CONSOLE}/ui#admin/dashboards`);
      await page.waitForSelector("#dashboards-body tbody tr");
      await sleep(1000);
      await say("forget");
      await click(page.locator("#dashboards-body tbody tr").first().locator("cds-button, button", { hasText: "Forget" }));
      await sleep(1600);
      await click(page.locator("cds-modal[open] cds-modal-footer-button[kind=danger]"));
      await page.locator("#dashboards-body .empty").waitFor({ timeout: 60000 });
      await sleep(1200);
      await say("end", 5000);
    }, { storage: supersetLogin });
  },
};

async function cards(browser) {
  const page = await browser.newPage({ viewport: SIZE, deviceScaleFactor: 1 });
  for (const [i, part] of PARTS.entries()) {
    await page.setContent(`<!doctype html><html><head><meta charset="utf-8"><style>
      html,body{margin:0;height:100%;background:#161616;color:#f4f4f4;font-family:"IBM Plex Sans",system-ui,sans-serif}
      main{height:100%;display:flex;flex-direction:column;justify-content:center;padding:0 120px;box-sizing:border-box}
      small{color:#78a9ff;font-size:22px;letter-spacing:.08em;text-transform:uppercase}
      h1{font-weight:400;font-size:58px;margin:14px 0 22px}
      p{color:#c6c6c6;font-size:24px;line-height:1.45;max-width:980px;margin:0}
      footer{position:absolute;bottom:40px;left:120px;color:#8d8d8d;font-size:18px}</style></head>
      <body><main><small>Part ${i + 1} of ${PARTS.length}</small><h1>${part.title.en}</h1><p>${part.about.en}</p></main>
      <footer>truejoin · from a database to a Superset dashboard</footer></body></html>`);
    await page.screenshot({ path: path.join(OUT, `${String(i + 1).padStart(2, "0")}-${part.slug}.png`) });
  }
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch();
  try {
    if (which === "cards") await cards(browser);
    else await parts[which](browser, PARTS[index]);
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
