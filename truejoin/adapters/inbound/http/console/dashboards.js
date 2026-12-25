"use strict";
// Dashboards: find a dashboard in a database, certify it, publish it to Superset.
// From /dashboards, which needs the admin permission. Uses el, api, $, page, ask
// and sidePanel from console.js and carbon.js. The server keeps no conversation:
// every step sends all the answers given so far, and each answer names the
// question it answers, so a database that changed between two steps is caught.
// Everything the server sends is shown as text. Its own sentences go through said()
// (i18n.js); tables, columns and values never do.

const dashPanel = sidePanel();
let dashData = null; // what GET /dashboards said
let dashPublished = null; // where each profile is published, by its name; null while Superset is asked
let dashKept = null; // the walk to go on with when the panel was closed in the middle of it
let dashChange = null; // the walk that changes a kept dashboard, apart from the one that finds a new one
let dashWalk = null; // { database, answers, last, taken: the answers `last` was given for; changing a dashboard: change, shows }

function dashSay(text, error = false) {
  text = said(text); // a refusal is the server's sentence
  if (dashPanel.isOpen) return dashPanel.say(text, error); // the panel's own answer
  $("dashboards-status").className = error ? "error" : "muted";
  $("dashboards-status").textContent = text;
}

function dashTable(head, rows) {
  return el("div", { class: "scroll" }, el("table", { class: "review" }, el("thead", {}, el("tr", {}, ...head.map((h) => el("th", {}, h)))), el("tbody", {}, ...rows)));
}

// What a part of the profile rests on, as the CLI writes it: schema, data, human…
function dashEvidence(source) {
  // A person's word, Truejoin's approved catalog's, or the database's and the data's own.
  const kind = source === "human" ? "tag-blue" : source === "catalog" ? "tag-purple" : source === "unstated" ? "status-pending" : "status-approved";
  return el("span", { class: `badge ${kind}` }, said(source, "badge"));
}

const DASH_OUTCOMES = { pass: "status-approved", info: "status-pending", warn: "status-modified", stop: "tag-red" };

function dashChecks(checks) {
  return dashTable(
    [tr("Check"), tr("Result"), tr("What it says")],
    checks.map((c) => el("tr", {}, el("td", {}, c.subject ? `${c.name} [${c.subject}]` : c.name), el("td", {}, el("span", { class: `badge ${DASH_OUTCOMES[c.outcome] || "status-pending"}` }, said(c.outcome, "badge"))), el("td", {}, said(c.message)))),
  );
}

function dashProfile(profile) {
  const rows = [
    ...profile.joins.map((j) => el("tr", {}, el("td", {}, tr("Join")), el("td", {}, `${j.table} as ${j.alias} on ${j.on}`), el("td", {}, dashEvidence(j.evidence)))),
    ...profile.filters.map((f) => el("tr", {}, el("td", {}, tr("Rows")), el("td", {}, f.expr), el("td", {}, dashEvidence(f.evidence)))),
    ...profile.roles.map((r) => el("tr", {}, el("td", {}, r.name), el("td", {}, r.unit ? `${r.expr} (${r.unit})` : r.expr), el("td", {}, dashEvidence(r.evidence)))),
  ];
  return dashTable([tr("Part"), tr("Reads"), tr("Rests on")], rows);
}

// -- finding: one question at a time ------------------------------------------

function dashStartForm() {
  const usable = (dashData?.databases || []).filter((d) => d.dialect);
  const database = el("select", { class: "field", name: "database", required: true }, ...usable.map((d) => el("option", { value: d.name }, `${d.name} (${d.type})`)));
  const form = el(
    "form",
    { class: "filters", "aria-label": tr("Find a dashboard") },
    el("label", {}, tr("Database"), database),
    el("p", { class: "muted" }, tr("Its catalog is read and it is asked for counts and sums; no rows are copied. What the data cannot say is asked here, one question at a time, each choice with what it comes to.")),
    el("div", { class: "bar" }, el("button", { type: "submit" }, tr("Start")), el("button", { type: "button", class: "link", onclick: () => dashPanel.close() }, tr("Cancel"))),
  );
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    dashKept = dashWalk = { database: database.value, answers: [], last: null, taken: [] };
    dashStep();
  });
  if (!usable.length) return el("p", { class: "muted" }, tr("No database here is of a kind a dashboard can be found in (PostgreSQL, MySQL, SQL Server, Oracle)."));
  return form;
}

// Closing the panel (Esc, ×) loses no answer: it opens again where it was left.
function openFinder() {
  dashWalk = dashKept;
  if (dashWalk?.busy) return dashAsking(dashWalk);
  if (dashWalk?.view) return dashShow(dashWalk);
  dashPanel.open(tr("Find a dashboard"), dashStartForm());
}

function dashStartOver() {
  if (dashWalk?.change) return dashChangeFrom(dashWalk.change, dashWalk.database);
  dashKept = null;
  openFinder();
}

// A kept dashboard's charts: the answers it was made with are given again by the server,
// and the menu opens with what it shows now ticked.
function openChange(p) {
  if (dashChange?.change.name === p.name && (dashChange.busy || dashChange.last)) {
    dashWalk = dashChange;
    return dashWalk.busy ? dashAsking(dashWalk) : dashShow(dashWalk);
  }
  const held = (dashPublished?.[p.name] || []).map((h) => h.database);
  const all = dashDatabases(p);
  const choices = held.length ? all.filter((d) => held.includes(d.name)) : all;
  if (choices.length === 1) return dashChangeFrom(p, choices[0].name);
  dashWalk = null;
  const database = el("select", { class: "field", name: "database" }, ...choices.map((d) => el("option", { value: d.name, selected: d.name === dashLast }, d.name)));
  const form = el(
    "form",
    { class: "filters", "aria-label": tr("Change charts") },
    el("label", {}, tr("Database"), database),
    el("p", { class: "muted" }, tr("What it can show is worked out from this database.")),
    el("div", { class: "bar" }, el("button", { type: "submit" }, tr("Start")), el("button", { type: "button", class: "link", onclick: () => dashPanel.close() }, tr("Cancel"))),
  );
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    dashChangeFrom(p, database.value);
  });
  dashPanel.open(tr("Change charts"), form);
}

function dashChangeFrom(p, database) {
  dashChange = dashWalk = { change: p, database, answers: [], last: null, taken: [], shows: null };
  dashStep();
}

function dashHeading(walk) {
  return walk.change ? tr`Change ${walk.change.plan || walk.change.table} on ${walk.database}` : tr`Find a dashboard in ${walk.database}`;
}

function dashAsking(walk) {
  dashPanel.open(dashHeading(walk), el("p", { class: "muted" }, tr("Asking the database…")));
}

// The same view each time it is shown, so what is ticked or typed and not sent stays.
// The step's own heading is where a reader goes on from, not the panel's × button.
function dashShow(walk) {
  dashPanel.open(dashHeading(walk), walk.view);
  dashSay(walk.error || "", true);
  document.querySelector("dialog.side-panel[open] .walk .step")?.focus();
}

// Whether the panel was closed, or used for something else, while a step ran.
function dashLeft(walk) {
  return dashWalk !== walk || !dashPanel.isOpen;
}

async function dashStep() {
  const walk = dashWalk;
  dashAsking(walk);
  walk.busy = true;
  try {
    const from = walk.change && !walk.last ? { change: walk.change.name } : {};
    walk.last = await api("POST", `${API_PREFIX}/dashboards/discover`, { database: walk.database, answers: walk.answers, ...from });
    if (walk.last.shows) {
      walk.shows = walk.last.shows;
      walk.need = walk.last.need;
      walk.answers = walk.last.asked.map((a) => dashAnswer(a.question, a.picked));
    }
    walk.taken = [...walk.answers];
    walk.refused = null;
    walk.error = "";
  } catch (e) {
    walk.error = e.message;
    // The step not taken, forward or back; what was ticked for it is kept.
    walk.refused = walk.answers.length > walk.taken.length ? walk.answers.at(-1) : null;
    walk.answers = [...walk.taken];
  }
  walk.busy = false;
  walk.view = dashWalkView(walk);
  if (!dashLeft(walk)) dashShow(walk);
}

// A profile certified on tables like these: published from here, with nothing asked again.
function dashKnown(walk) {
  const known = walk.last.known || [];
  if (!known.length) return null;
  return el(
    "div",
    { class: "known" },
    el("p", {}, el("strong", {}, tr("Certified already for tables like these:"))),
    el(
      "ul",
      {},
      ...known.map((p) =>
        el(
          "li",
          {},
          el("strong", {}, p.plan || p.table),
          el("span", { class: "muted" }, " ", `${p.certified.by}, ${p.certified.at.slice(0, 10)}. `, p.match === "exact" ? tr("The tables it reads are the same here.") : tr("Every column it reads is here; these tables have others that differ.")),
          " ",
          el("button", { type: "button", class: "link", onclick: () => ((dashLast = walk.database), openPublish(p)) }, tr("Publish")),
        ),
      ),
    ),
    el("p", { class: "muted" }, tr("Or answer below to make another.")),
  );
}

function dashSurvey(s) {
  return el(
    "div",
    {},
    el("p", {}, tr`${s.tables_seen} tables, ${s.tables_with_rows} with rows. What a dashboard could be made from:`),
    el("ul", {}, ...s.candidates.map((c) => el("li", {}, el("strong", {}, c.table), el("div", { class: "muted" }, c.reasons.map((r) => said(r)).join("; "))))),
    ...s.notes.map((n) => el("p", { class: "muted" }, said(n))),
  );
}

// A choice as its question calls it; a column's own values are shown as they are.
function dashLabel(q, c) {
  return q.one_or_more ? c.label : said(c.label, q.about);
}

// Why a table could be the one comes as one line of several reasons.
function dashEffect(c) {
  return c.effect.split("; ").map((e) => said(e)).join("; ");
}

// The answers so far, each with a way back to it.
function dashAsked(walk) {
  const asked = walk.last?.asked || [];
  if (!asked.length) return null;
  return el(
    "ol",
    { class: "asked" },
    ...asked.map((a, i) =>
      el(
        "li",
        {},
        el("span", { class: "muted" }, said(a.question.ask)),
        " ",
        el("strong", {}, a.picked.length ? a.picked.map((p) => dashLabel(a.question, a.question.choices[p])).join(" · ") : tr("None")),
        " ",
        el("button", { type: "button", class: "link", onclick: () => ((walk.answers = walk.answers.slice(0, i)), dashStep()) }, tr("Change")),
      ),
    ),
  );
}

// What comes ticked: the draft's own breakdowns, the assumed answer of a one-answer
// question, and of several values the first, as the command line offers them. An
// answer the server refused comes back as it was given.
function dashTicked(walk, q, i) {
  if (walk.refused?.about === q.about) return walk.refused.picked.includes(i);
  if (q.about === "menu" && q.choices.some((c) => walk.shows?.includes(c.label))) return walk.shows.includes(q.choices[i].label);
  if (q.several) return q.assumed.includes(i);
  if (q.one_or_more) return i === 0;
  return (q.assumed.length ? q.assumed[0] : 0) === i;
}

// A long list by subject. A breakdown's lines come folded, how many are ticked beside
// its name: the menu of an ordinary table has some seventy.
function dashGroups(walk, q, choice) {
  return [...new Set(q.choices.map((c) => c.group))].map((group) => {
    const own = q.choices.map((c, i) => [c, i]).filter(([c]) => c.group === group);
    return el("details", { class: "try", open: !own[0][0].of }, el("summary", {}, said(group, q.about), " ", el("span", { class: "muted ticked" })), ...own.map(([c, i]) => choice(c, i)));
  });
}

// The menu's limits as it is ticked, not once it is sent: what is ticked of how many, by
// group and in all. Next waits while it makes no dashboard.
function dashCount(form, q, count, next) {
  const ticked = [...form.querySelectorAll("input[name=choice]:checked")].map((i) => q.choices[Number(i.value)]);
  const picked = ticked.filter((c) => c.chart);
  const breakdowns = new Set(ticked.map((c) => c.of).filter(Boolean)).size;
  const over = picked.length > q.limits.charts || breakdowns > q.limits.breakdowns;
  count.className = over ? "count error" : "count";
  count.textContent = [
    tr`${picked.length} of ${q.limits.charts} charts, ${breakdowns} of ${q.limits.breakdowns} breakdowns.`,
    over ? tr("Too many: untick some.") : picked.length ? "" : tr("Tick at least one."),
  ].join(" ");
  next.disabled = over || !picked.length;
  form.querySelectorAll("details").forEach((d) => {
    const n = d.querySelectorAll("input:checked").length;
    d.querySelector(".ticked").textContent = n ? tr`· ${n} ticked` : "";
  });
}

function dashAnswer(q, picked) {
  return { about: q.about, choices: q.choices.length, picked, labels: picked.map((p) => q.choices[p].label) };
}

// Why a part of what was asked for is not on the dashboard. The part and the question
// about it are the person's and the model's words: shown as text.
function dashWhy(p) {
  if (p.define) return tr`it needs a definition: ${p.define}`;
  return {
    not_in_database: tr("the database does not hold it"),
    excluded_rows: tr("it counts rows this dashboard leaves out"),
    other_table: tr("it is in a table this dashboard does not read"),
    calculation: tr("no line of the menu works it out"),
  }[p.why || "calculation"];
}

function dashOpenParts(parts) {
  if (!parts?.length) return null;
  return el(
    "div",
    { class: "open-parts" },
    el("p", {}, el("strong", {}, tr("Not on this dashboard:"))),
    el("ul", {}, ...parts.map((p) => el("li", {}, p.part, el("span", { class: "muted" }, ": ", dashWhy(p))))),
  );
}

// What the dashboard should tell, in the person's own words: a model ticks the menu's
// lines that say it, and the person goes on from there. Nothing is sent before the button.
function dashNeed(walk, q, form) {
  const model = dashData?.matching;
  if (!model) return null;
  const text = el("textarea", { class: "field", name: "need", rows: 3, maxlength: 2000, placeholder: tr("e.g. How do sales run month by month, and which customers buy most?") }, walk.need?.text || "");
  const out = el("div", { class: "matched", role: "status" });
  const button = el("button", { type: "button", class: "secondary" }, tr("Tick what answers it"));
  const show = (parts) => {
    const met = parts.filter((p) => p.lines?.length);
    out.replaceChildren(
      ...[
        met.length ? el("ul", {}, ...met.map((p) => el("li", {}, p.part, el("span", { class: "muted" }, ": ", p.lines.map((i) => dashLabel(q, q.choices[i])).join(" · "))))) : null,
        dashOpenParts(parts.filter((p) => !p.lines?.length)),
        parts.some((p) => p.define) ? el("p", { class: "muted" }, tr("Write what it means above and match again, or leave it out.")) : null,
      ].filter(Boolean),
    );
  };
  button.addEventListener("click", async () => {
    const asked = text.value.trim();
    if (!asked) return text.focus();
    button.disabled = true;
    out.replaceChildren(el("p", { class: "muted" }, tr("Asking the model…")));
    try {
      const found = await api("POST", `${API_PREFIX}/dashboards/match`, { database: walk.database, answers: walk.answers, text: asked });
      if (found.choices !== q.choices.length) throw new Error(tr("The menu has changed since: go back and forward again."));
      walk.need = { text: asked, unanswered: found.parts.filter((p) => !p.lines.length).map(({ part, why, define }) => ({ part, why, define })) };
      // With no line found, what was ticked stays.
      if (found.picked.length) {
        form.querySelectorAll("input[name=choice]").forEach((i) => (i.checked = found.picked.includes(Number(i.value))));
        form.querySelectorAll("details").forEach((d) => (d.open = !!d.querySelector("input:checked")));
        form.dispatchEvent(new Event("change"));
      }
      show(found.parts);
    } catch (e) {
      out.replaceChildren(el("p", { class: "error" }, e.message));
    }
    button.disabled = false;
  });
  if (walk.need) show(walk.need.unanswered);
  return el(
    "div",
    { class: "need" },
    el("label", {}, tr("What should it tell you? In your own words"), text),
    el("p", { class: "muted" }, model.cloud ? tr`The text and the names of tables and columns go to ${model.provider} (${model.model}), outside your own servers; no row does.` : tr`The text and the names of tables and columns go to ${model.model} on your own server (${model.provider}); no row does.`),
    el("div", { class: "bar" }, button),
    out,
  );
}

// Changing a dashboard: what of it could not be taken over, said before the question.
function dashTaken(walk, q) {
  if (!walk.change) return null;
  if (!walk.shows.length) return el("p", { class: "muted" }, tr("This profile was kept without its answers, so they are asked again."));
  if (q.about !== "menu") return el("p", { class: "muted" }, tr("The answers it was made with do not fit this database as it is now: from here on it is asked again."));
  const gone = walk.shows.filter((label) => !q.choices.some((c) => c.label === label));
  return gone.length ? el("p", { class: "error" }, tr`It shows these now, and they are no longer offered: ${gone.map((label) => said(label, "menu")).join(", ")}`) : null;
}

function dashQuestion(walk, q) {
  const multiple = q.several || q.one_or_more;
  const name = "choice";
  const choice = (c, i) =>
    el(
      "label",
      { class: "check choice" },
      el("input", { type: multiple ? "checkbox" : "radio", name, value: String(i), checked: dashTicked(walk, q, i) }),
      el("span", {}, dashLabel(q, c), c.effect ? el("span", { class: "muted" }, ` (${dashEffect(c)})`) : null),
    );
  const next = el("button", { type: "submit" }, tr("Next"));
  const count = q.limits ? el("p", { class: "count", role: "status" }) : null;
  const form = el(
    "form",
    { class: "question", "aria-label": said(q.ask) },
    el(
      "fieldset",
      {},
      el("legend", { class: "step", tabindex: "-1" }, said(q.ask)),
      ...(q.choices.some((c) => c.group) ? dashGroups(walk, q, choice) : q.choices.map(choice)),
    ),
    dashTaken(walk, q),
    q.about === "menu" ? el("p", { class: "muted" }, walk.shows?.length ? tr("The ticked ones are what it shows now; each one is a chart.") : tr("The ticked ones make the usual dashboard; each one is a chart.")) : null,
    ...q.notes.map((n) => el("p", { class: "muted" }, said(n, q.about))),
    el(
      "div",
      { class: q.limits ? "bar counted" : "bar" },
      count,
      next,
      walk.answers.length ? el("button", { type: "button", class: "secondary", onclick: () => ((walk.answers = walk.answers.slice(0, -1)), dashStep()) }, tr("Back")) : null,
      el("button", { type: "button", class: "link", onclick: dashStartOver }, tr("Start over")),
    ),
  );
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const picked = [...form.querySelectorAll(`input[name="${name}"]:checked`)].map((i) => Number(i.value));
    if (next.disabled) return; // Enter in a menu over its limits: the count says why
    if (!q.several && !picked.length) return dashSay(tr("Pick one."), true);
    const need = q.about === "menu" && walk.need ? { need: walk.need.text, unanswered: walk.need.unanswered } : {};
    walk.answers.push({ ...dashAnswer(q, picked), ...need });
    dashStep();
  });
  if (q.limits) {
    const need = dashNeed(walk, q, form);
    if (need) form.querySelector("legend").after(need); // a heading first, then either way to answer it
    form.addEventListener("change", () => dashCount(form, q, count, next));
    dashCount(form, q, count, next);
  }
  return form;
}

// The dashboard as it is laid out in Superset, drawn with this console's own charts.
function dashPreview(p) {
  return el(
    "div",
    { class: "preview" },
    ...p.rows.map((row) => el("div", { class: row.every((c) => c.type === "big_number") ? "tiles" : "" }, ...row.map(dashShownChart))),
    el("p", { class: "muted" }, tr("Worked out from the database now. Superset draws it in its own style; shares are bars here and a pie there.")),
  );
}

function dashShownChart(c) {
  const [figure] = c.figures;
  const name = (of) => of ?? tr("(no value)");
  let body;
  if (!c.read) body = el("p", { class: "muted" }, tr("The database did not answer this one in time; the dashboard still has it."));
  else if (c.type === "big_number") body = el("strong", { class: "figure" }, [figure.currency, fmt(c.points[0][1][0])].filter(Boolean).join(" "));
  else if (!c.points.length) body = el("p", { class: "muted" }, tr("No rows"));
  else if (c.type === "change" && c.points.length === 1 && c.points[0][0] === null) {
    body = dashTable(["", ""], c.figures.map((f, i) => el("tr", {}, el("td", {}, f.title), el("td", { class: "num" }, [f.currency, fmt(c.points[0][1][i])].filter(Boolean).join(" ")))));
  } else if (c.type === "table" || c.type === "change") {
    body = dashTable(["", ...c.figures.map((f) => (f.currency ? `${f.title} (${f.currency})` : f.title))], c.points.map(([of, values]) => el("tr", {}, el("td", {}, name(of)), ...values.map((v) => el("td", { class: "num" }, fmt(v))))));
  } else {
    const sum = c.points.reduce((a, [, [v]]) => a + (v || 0), 0);
    const share = c.type === "pie" && sum;
    const values = new Map(c.points.filter(([, [v]]) => v !== null).map(([of, [v]]) => [name(of), share ? (100 * v) / sum : v]));
    const data = { xs: c.points.map(([of]) => name(of)), series: [{ name: figure.title, values }] };
    body = (c.type === "line" ? lineChart : barChart)(data, c.title);
  }
  const unit = c.type === "pie" ? "%" : ["line", "bar"].includes(c.type) ? figure.currency : "";
  return el(
    "figure",
    {},
    el("figcaption", {}, c.title, unit ? el("span", { class: "muted" }, ` · ${unit}`) : null),
    body,
    c.more ? el("p", { class: "muted" }, tr`The first ${c.points.length} here; the dashboard has more.`) : null,
  );
}

function dashDone(walk, d) {
  const title = el("input", { class: "field", name: "name", maxlength: 60, placeholder: tr("as the pattern names it"), value: walk.change?.plan || "" });
  const certify = el("button", { type: "button", disabled: !d.can_certify || !dashData?.may_change }, tr("Certify and keep"));
  certify.addEventListener("click", async () => {
    certify.disabled = true;
    dashSay(tr("Certifying…"));
    try {
      const kept = await api("POST", `${API_PREFIX}/dashboards/certify`, { database: walk.database, answers: walk.answers, digest: d.profile.digest, name: title.value.trim(), replaces: walk.change?.name || null });
      if (walk.change) dashChange = null;
      else dashKept = null;
      dashPanel.close();
      dashLast = walk.database;
      await loadDashboards(false);
      const listed = dashData.superset && dashData.profiles.find((p) => p.name === kept.name);
      if (!listed) return dashSay(tr`Certified and kept as ${kept.name}.`);
      openPublish(listed); // what it was certified for, without looking for it in the list
      dashSay(tr`Certified and kept as ${kept.name}. Publish it now, or later from the list.`);
    } catch (e) {
      certify.disabled = false;
      dashSay(e.message, true);
    }
  });
  const why = !d.can_certify ? el("p", { class: "error" }, tr`Checks say stop: ${d.stops.join(", ")}. It cannot be certified as it reads.`) : null;
  const loud = d.checks.filter((c) => c.outcome === "stop" || c.outcome === "warn");
  const [first, last] = d.dates[0] || [];
  return el(
    "div",
    {},
    el("h3", { class: "step", tabindex: "-1" }, tr("What the dashboard will show")),
    el("p", {}, el("strong", {}, walk.change?.plan || d.preview.title), " ", el("span", { class: "muted" }, first ? tr`${fmt(d.rows)} rows count, from ${first} to ${last}.` : tr`${fmt(d.rows)} rows count.`)),
    dashPreview(d.preview),
    dashOpenParts(walk.answers.at(-1)?.unanswered),
    loud.length ? dashChecks(loud) : el("p", { class: "muted" }, tr`${d.checks.length} checks were made on the data; none asks for a look.`),
    why,
    el("details", { class: "try detail" }, el("summary", {}, tr("What it reads: tables, conditions and expressions")), dashProfile(d.profile), ...d.notes.map((n) => el("p", { class: "muted" }, said(n))), d.others.length ? el("p", { class: "muted" }, tr`Other breakdowns found: ${d.others.join(", ")}`) : null),
    el("details", { class: "try checks" }, el("summary", {}, tr("Every check and what it says")), dashChecks(d.checks)),
    el("p", { class: "muted" }, tr("Only a certified profile is published. A certification is of what the profile reads: it is kept here, so a database with the same tables is recognised.")),
    el("label", {}, tr("Name of the dashboard"), title),
    el("p", { class: "muted" }, walk.change ? tr("With the name it has, this takes the place of the profile it was changed from. Another name keeps both.") : tr("Name it to keep it beside another dashboard over the same table; without a name it takes the place of the one that has none.")),
    el("div", { class: "bar" }, certify, el("button", { type: "button", class: "link", onclick: dashStartOver }, tr("Start over"))),
  );
}

function dashWalkView(walk) {
  const last = walk.last;
  if (!last) return walk.change ? el("div", { class: "walk" }) : dashStartForm(); // why is said above it
  return el(
    "div",
    { class: "walk" },
    last.survey && last.question && !walk.change ? dashSurvey(last.survey) : null,
    dashKnown(walk),
    dashAsked(walk),
    last.question ? dashQuestion(walk, last.question) : dashDone(walk, last),
  );
}

// -- publishing ---------------------------------------------------------------

let dashLast = null; // the database a profile was last found in: the one to publish from

function dashDatabases(profile) {
  return (dashData?.databases || []).filter((d) => d.dialect === profile.dialect);
}

function safeUrl(url) {
  return /^https?:\/\//i.test(url || "") ? url : null;
}

// What Superset's own account must be granted to read what the dashboard reads.
function dashGrants(s) {
  if (!s.grants?.length) return null;
  return el(
    "details",
    { class: "try grants" },
    el("summary", {}, tr`Superset's account (${s.account || "?"}) needs`),
    el("pre", {}, s.grants.join("\n")),
  );
}

// Lines of the plan this database's rows do not bear out.
function dashLeftOut(r) {
  return r.left_out?.length ? el("p", { class: "muted" }, tr`Not drawn from this database, too few periods or values: ${r.left_out.join(", ")}`) : null;
}

function dashStatusView(s) {
  if (!s.published) return el("div", {}, el("p", {}, tr("In Superset: not published yet.")), dashLeftOut(s), dashGrants(s));
  const url = safeUrl(s.url);
  return el(
    "div",
    {},
    el("p", {}, s.differences.length ? tr("In Superset: published, and changed there since:") : tr("In Superset: published, as it was left."), " ", url ? el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, tr("Open in Superset")) : null),
    s.differences.length ? el("ul", {}, ...s.differences.map((x) => el("li", {}, x))) : null,
    s.changes.length || s.removes.length ? el("p", {}, tr("It does not show this profile as it is now: publish to bring it up to date.")) : null,
    dashLeftOut(s),
    dashGrants(s),
  );
}

function dashReport(r) {
  const url = safeUrl(r.url);
  return el(
    "div",
    { class: "published" },
    el("p", {}, el("strong", {}, r.created ? tr("Published.") : tr("Updated.")), " ", url ? el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, tr("Open in Superset")) : null),
    el("p", { class: "muted" }, tr`${r.charts} charts. The totals as at the source; the dashboard's must match them:`),
    dashTable(
      [tr("Total"), tr("Value")],
      Object.entries(r.figures).map(([name, value]) => el("tr", {}, el("td", {}, name), el("td", { class: "num" }, typeof value === "number" ? figure(value) : String(value)))),
    ),
    ...Object.entries(r.dropped).map(([chart, lacking]) => el("p", { class: "muted" }, tr`Not drawn: ${chart} (no ${lacking.join(", ")})`)),
    dashLeftOut(r),
    ...r.warnings.map((w) => el("p", { class: "error" }, w)),
  );
}

function openPublish(p) {
  dashWalk = null; // a walk still running must not take the panel back
  const choices = dashDatabases(p);
  const preferred = choices.find((d) => d.name === dashLast) || choices[0];
  const database = el("select", { class: "field", name: "database" }, ...choices.map((d) => el("option", { value: d.name, selected: d === preferred }, d.name)));
  const title = el("input", { class: "field", name: "title", maxlength: 255, placeholder: tr("as the pattern names it") });
  const state = el("div", {});
  const result = el("div", {});
  const which = () => ({ name: p.name, database: database.value, title: title.value.trim() || null });
  const check = async () => {
    state.replaceChildren(el("p", { class: "muted" }, tr("Asking Superset…")));
    try {
      const asked = database.value;
      const s = await api("POST", `${API_PREFIX}/dashboards/status`, which());
      if (asked !== database.value) return; // another database was picked meanwhile
      state.replaceChildren(dashStatusView(s));
      if (s.published && !title.value) title.value = s.title; // the name it has: kept unless changed
    } catch (e) {
      state.replaceChildren(el("p", { class: "error" }, e.message));
    }
  };
  // `request` is kept with the changes it was refused for: writing over is for those only.
  const go = async (request, force) => {
    database.disabled = true;
    form.querySelectorAll("cds-button, button").forEach((b) => (b.disabled = true));
    dashSay(tr("Publishing: the dashboard is tried first, its totals compared with the source's…"));
    try {
      const report = await api("POST", `${API_PREFIX}/dashboards/publish`, { ...request, force });
      dashSay("");
      result.replaceChildren(dashReport(report));
      dashWhere();
      await check();
    } catch (e) {
      const drift = e.status === 409 && e.detail && typeof e.detail === "object";
      dashSay(drift ? e.detail.message : e.message, true);
      if (drift) {
        result.replaceChildren(
          el("ul", {}, ...e.detail.differences.map((x) => el("li", {}, x))),
          el("button", { type: "button", class: "danger", onclick: () => go(request, true) }, tr("Write over it")),
        );
      }
    } finally {
      database.disabled = false;
      form.querySelectorAll("cds-button, button").forEach((b) => (b.disabled = false));
    }
  };
  const form = el(
    "form",
    { class: "filters", "aria-label": tr("Publish to Superset") },
    el("p", {}, el("strong", {}, p.table), el("span", { class: "muted" }, ` ${p.name}`)),
    el("label", {}, tr("Publish from"), database),
    el("label", {}, tr("Title"), title),
    state,
    el("p", { class: "muted" }, tr("Superset reads the dashboard's data with its own database account: the row rules, masks and audit of this server do not apply to what it shows.")),
    el("div", { class: "bar" }, el("button", { type: "submit" }, tr("Publish")), el("button", { type: "button", class: "link", onclick: () => dashPanel.close() }, tr("Close"))),
    result,
  );
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    go(which(), false);
  });
  database.addEventListener("change", () => {
    result.replaceChildren(); // what was said of the other database
    title.value = ""; // and the name its dashboard has
    dashSay("");
    check();
  });
  dashPanel.open(tr("Publish to Superset"), form);
  if (!dashData?.superset) {
    form.querySelectorAll("cds-button, button").forEach((b) => (b.disabled = !b.classList.contains("link")));
    return dashSay(tr("No Superset is configured: set superset.url, superset.username and superset.password in the configuration file."), true);
  }
  check();
}

async function dashRemove(p, database) {
  if (!(await ask(tr("The dashboard, its charts and its dataset are removed from Superset. The profile is kept."), { title: tr`Remove ${p.table} of ${database} from Superset?`, yes: tr("Remove") }))) return;
  try {
    const done = await api("POST", `${API_PREFIX}/dashboards/unpublish`, { name: p.name, database });
    dashSay(done.removed ? tr("Removed from Superset.") : tr("Nothing to remove: it is not published."));
    dashWhere();
  } catch (e) {
    dashSay(e.message, true);
  }
}

// One profile may be published from several databases: which one's dashboard goes is picked.
function openRemove(p, databases) {
  dashWalk = null;
  const database = el("select", { class: "field", name: "database" }, ...databases.map((d) => el("option", { value: d.name }, d.name)));
  const form = el(
    "form",
    { class: "filters", "aria-label": tr("Remove from Superset") },
    el("p", {}, el("strong", {}, p.table), el("span", { class: "muted" }, ` ${p.name}`)),
    el("label", {}, tr("Published from"), database),
    el("div", { class: "bar" }, el("button", { type: "submit", class: "danger" }, tr("Remove")), el("button", { type: "button", class: "link", onclick: () => dashPanel.close() }, tr("Cancel"))),
  );
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const picked = database.value;
    dashPanel.close(); // the confirmation would open behind it
    dashRemove(p, picked);
  });
  dashPanel.open(tr("Remove from Superset"), form);
}

// What Superset holds of a profile: each dashboard with its way there.
function dashHeld(p) {
  if (!dashData.superset) return tr("Not published");
  if (!dashPublished) return dashPublished === null ? tr("Asking Superset…") : tr("Not known");
  const held = dashPublished[p.name] || [];
  if (!held.length) return tr("Not published");
  return el(
    "div",
    {},
    ...held.map((h) => {
      const url = safeUrl(h.url);
      return el("div", {}, url ? el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, h.title) : h.title, el("div", { class: "muted" }, h.database));
    }),
  );
}

// Asks Superset where the profiles are published, and shows it in the list.
async function dashWhere() {
  if (!dashData?.superset || !dashData.profiles.length) return;
  const asked = dashData;
  try {
    const found = await api("GET", `${API_PREFIX}/dashboards/published`);
    if (asked !== dashData) return; // the list was read again meanwhile, and asks for itself
    dashPublished = found;
  } catch (e) {
    if (asked !== dashData) return;
    dashPublished = undefined;
    if (!dashPanel.isOpen) dashSay(e.message, true);
  }
  dashList();
}

function dashList() {
  $("dashboards-list").replaceChildren(
    dashData.profiles.length
      ? listTable([tr("Dashboard"), tr("In Superset"), tr("Certified by"), tr("Questions"), ""], dashData.profiles.map(dashRow))
      : el("p", { class: "muted empty" }, tr("No profile is certified here yet: press Find a dashboard.")),
  );
}

function dashRow(p) {
  const databases = dashDatabases(p);
  const held = dashPublished?.[p.name];
  // Not known where: any database it could have been published from.
  const removable = dashPublished === undefined ? databases : databases.filter((d) => held?.some((h) => h.database === d.name));
  const publish = el("button", { type: "button", class: "small", disabled: !databases.length || !dashData.may_change, onclick: () => openPublish(p) }, held?.length ? tr("Publish again") : tr("Publish"));
  const unpublish = el(
    "button",
    {
      type: "button",
      class: "link",
      hidden: !dashData.superset || !dashData.may_change || !removable.length,
      onclick: () => (removable.length > 1 ? openRemove(p, removable) : dashRemove(p, removable[0].name)),
    },
    tr("Remove from Superset"),
  );
  const change = el("button", { type: "button", class: "link", hidden: !databases.length || !dashData.may_change, onclick: () => openChange(p) }, tr("Change charts"));
  const forget = el("button", { type: "button", class: "link", hidden: !dashData.may_change }, tr("Forget"));
  forget.addEventListener("click", async () => {
    if (!(await ask(tr("It is no longer kept here. A dashboard already published is not touched."), { title: tr`Forget ${p.name}?`, yes: tr("Forget") }))) return;
    try {
      await api("DELETE", `${API_PREFIX}/dashboards/profiles/${encodeURIComponent(p.name)}`);
      await loadDashboards(false);
      dashSay(tr`${p.name} is forgotten.`);
    } catch (e) {
      dashSay(e.message, true);
    }
  });
  const c = p.certified || {};
  return el(
    "tr",
    {},
    el("td", {}, el("strong", {}, p.plan || p.table), el("div", { class: "muted" }, p.plan ? `${p.table} · ${p.name}` : p.name)),
    el("td", {}, dashHeld(p)),
    el("td", { class: "nowrap" }, c.by || "", el("div", { class: "muted" }, (c.at || "").slice(0, 10))),
    el("td", { class: "num" }, String(c.questions_asked ?? "")),
    el("td", { class: "nowrap" }, publish, el("div", {}, change, " ", unpublish, " ", forget)),
  );
}

async function loadDashboards(clearStatus = true) {
  if (clearStatus) dashSay(tr("Loading…"));
  try {
    dashData = await api("GET", `${API_PREFIX}/dashboards`);
    dashPublished = null;
    $("dashboards-actions").hidden = !dashData.may_change;
    const superset = dashData.superset
      ? el("p", { class: "muted" }, tr`Published to the Superset at ${dashData.superset_url}.`)
      : el("p", { class: "muted" }, tr("No Superset is configured: profiles can be found and certified here, and published once superset.url is set in the configuration file."));
    $("dashboards-body").replaceChildren(
      superset,
      el("h3", {}, tr("Certified profiles")),
      el("div", { id: "dashboards-list" }),
    );
    dashList();
    dashWhere();
    if (clearStatus) dashSay(dashData.may_change ? "" : tr("Authentication is off: turn it on to certify and publish here."));
  } catch (e) {
    $("dashboards-actions").hidden = true;
    $("dashboards-body").replaceChildren();
    dashSay(e.status === 403 ? tr("This key cannot make dashboards: that needs the admin permission, and no row rules or masked columns.") : e.message, true);
  }
}

$("dashboards-actions").replaceChildren(el("button", { type: "button", onclick: () => openFinder() }, tr("Find a dashboard")));

page("dashboards", { needs: "admin", area: "admin", open: () => loadDashboards(), stale: () => (dashKept = dashChange = dashWalk = null) });
