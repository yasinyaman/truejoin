"use strict";
// Dashboards: find a dashboard in a database, certify it, publish it to Superset.
// From /dashboards, which needs the admin permission. Uses el, api, $, page, ask
// and sidePanel from console.js and carbon.js. The server keeps no conversation:
// every step sends all the answers given so far, and each answer names the
// question it answers, so a database that changed between two steps is caught.
// Everything the server sends (tables, columns, choices, checks) is shown as
// text, never translated.

const dashPanel = sidePanel();
let dashData = null; // what GET /dashboards said
let dashWalk = null; // { database, answers, last, taken: the answers `last` was given for }

function dashSay(text, error = false) {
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
  return el("span", { class: `badge ${kind}` }, source);
}

const DASH_OUTCOMES = { pass: "status-approved", info: "status-pending", warn: "status-modified", stop: "tag-red" };

function dashChecks(checks) {
  return dashTable(
    [tr("Check"), tr("Result"), tr("What it says")],
    checks.map((c) => el("tr", {}, el("td", {}, c.subject ? `${c.name} [${c.subject}]` : c.name), el("td", {}, el("span", { class: `badge ${DASH_OUTCOMES[c.outcome] || "status-pending"}` }, c.outcome)), el("td", {}, c.message))),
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
    dashWalk = { database: database.value, answers: [], last: null, taken: [] };
    dashStep();
  });
  if (!usable.length) return el("p", { class: "muted" }, tr("No database here is of a kind a dashboard can be found in (PostgreSQL, MySQL, SQL Server, Oracle)."));
  return form;
}

function openFinder() {
  dashWalk = null;
  dashPanel.open(tr("Find a dashboard"), dashStartForm());
}

// Whether the panel was closed, or used for something else, while a step ran.
function dashLeft(walk) {
  return dashWalk !== walk || !dashPanel.isOpen;
}

async function dashStep() {
  const walk = dashWalk;
  dashPanel.open(tr`Find a dashboard in ${walk.database}`, el("p", { class: "muted" }, tr("Asking the database…")));
  try {
    walk.last = await api("POST", `${API_PREFIX}/dashboards/discover`, { database: walk.database, answers: walk.answers });
    walk.taken = [...walk.answers];
  } catch (e) {
    if (dashLeft(walk)) return;
    walk.answers = [...walk.taken]; // the step not taken, forward or back
    dashPanel.open(tr`Find a dashboard in ${walk.database}`, dashWalkView(walk));
    return dashSay(e.message, true);
  }
  if (dashLeft(walk)) return;
  dashPanel.open(tr`Find a dashboard in ${walk.database}`, dashWalkView(walk));
}

function dashSurvey(s) {
  return el(
    "div",
    {},
    el("p", {}, tr`${s.tables_seen} tables, ${s.tables_with_rows} with rows. What a dashboard could be made from:`),
    el("ul", {}, ...s.candidates.map((c) => el("li", {}, el("strong", {}, c.table), el("div", { class: "muted" }, c.reasons.join("; "))))),
    ...s.notes.map((n) => el("p", { class: "muted" }, n)),
  );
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
        el("span", { class: "muted" }, a.question.ask),
        " ",
        el("strong", {}, a.picked.length ? a.picked.map((p) => a.question.choices[p].label).join(", ") : tr("None")),
        " ",
        el("button", { type: "button", class: "link", onclick: () => ((walk.answers = walk.answers.slice(0, i)), dashStep()) }, tr("Change")),
      ),
    ),
  );
}

// What comes ticked: the draft's own breakdowns, the assumed answer of a one-answer
// question, and of several values the first, as the command line offers them.
function dashTicked(q, i) {
  if (q.several) return q.assumed.includes(i);
  if (q.one_or_more) return i === 0;
  return (q.assumed.length ? q.assumed[0] : 0) === i;
}

function dashQuestion(walk, q) {
  const multiple = q.several || q.one_or_more;
  const name = "choice";
  const form = el(
    "form",
    { class: "question", "aria-label": q.ask },
    el(
      "fieldset",
      {},
      el("legend", {}, q.ask),
      ...q.choices.map((c, i) =>
        el(
          "label",
          { class: "check choice" },
          el("input", { type: multiple ? "checkbox" : "radio", name, value: String(i), checked: dashTicked(q, i) }),
          el("span", {}, c.label, c.effect ? el("span", { class: "muted" }, ` (${c.effect})`) : null),
        ),
      ),
    ),
    q.about === "breakdowns" ? el("p", { class: "muted" }, tr("At most four. The ticked ones are the draft's own.")) : null,
    el(
      "div",
      { class: "bar" },
      el("button", { type: "submit" }, tr("Next")),
      walk.answers.length ? el("button", { type: "button", class: "secondary", onclick: () => ((walk.answers = walk.answers.slice(0, -1)), dashStep()) }, tr("Back")) : null,
    ),
  );
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const picked = [...form.querySelectorAll(`input[name="${name}"]:checked`)].map((i) => Number(i.value));
    if (!q.several && !picked.length) return dashSay(tr("Pick one."), true);
    if (q.about === "breakdowns" && picked.length > 4) return dashSay(tr("At most four."), true);
    walk.answers.push({ about: q.about, choices: q.choices.length, picked, labels: picked.map((p) => q.choices[p].label) });
    dashStep();
  });
  return form;
}

function dashDone(walk, d) {
  const certify = el("button", { type: "button", disabled: !d.can_certify || !dashData?.may_change }, tr("Certify and keep"));
  certify.addEventListener("click", async () => {
    certify.disabled = true;
    dashSay(tr("Certifying…"));
    try {
      const kept = await api("POST", `${API_PREFIX}/dashboards/certify`, { database: walk.database, answers: walk.answers, digest: d.profile.digest });
      dashPanel.close();
      dashLast = walk.database;
      await loadDashboards(false);
      dashSay(tr`Certified and kept as ${kept.name}. Publish it from the list.`);
    } catch (e) {
      certify.disabled = false;
      dashSay(e.message, true);
    }
  });
  const why = !d.can_certify ? el("p", { class: "error" }, tr`Checks say stop: ${d.stops.join(", ")}. It cannot be certified as it reads.`) : null;
  return el(
    "div",
    {},
    el("h3", {}, tr`Profile for ${d.table}`),
    dashProfile(d.profile),
    ...d.notes.map((n) => el("p", { class: "muted" }, n)),
    d.others.length ? el("p", { class: "muted" }, tr`Other breakdowns found: ${d.others.join(", ")}`) : null,
    el("h3", {}, tr("Checks")),
    dashChecks(d.checks),
    why,
    el("p", { class: "muted" }, tr("Only a certified profile is published. A certification is of what the profile reads: it is kept here, so a database with the same tables is recognised.")),
    el("div", { class: "bar" }, certify, el("button", { type: "button", class: "link", onclick: () => dashPanel.close() }, tr("Cancel"))),
  );
}

function dashWalkView(walk) {
  const last = walk.last;
  if (!last) return dashStartForm();
  return el(
    "div",
    { class: "walk" },
    last.survey ? dashSurvey(last.survey) : null,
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

function dashStatusView(s) {
  if (!s.published) return el("div", {}, el("p", {}, tr("In Superset: not published yet.")), dashGrants(s));
  const url = safeUrl(s.url);
  return el(
    "div",
    {},
    el("p", {}, s.differences.length ? tr("In Superset: published, and changed there since:") : tr("In Superset: published, as it was left."), " ", url ? el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, tr("Open in Superset")) : null),
    s.differences.length ? el("ul", {}, ...s.differences.map((x) => el("li", {}, x))) : null,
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
      Object.entries(r.figures).map(([name, value]) => el("tr", {}, el("td", {}, name), el("td", { class: "num" }, typeof value === "number" ? value.toLocaleString() : String(value)))),
    ),
    ...Object.entries(r.dropped).map(([chart, lacking]) => el("p", { class: "muted" }, tr`Not drawn: ${chart} (no ${lacking.join(", ")})`)),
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
      state.replaceChildren(dashStatusView(await api("POST", `${API_PREFIX}/dashboards/status`, which())));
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

function dashRow(p) {
  const databases = dashDatabases(p);
  const publish = el("button", { type: "button", class: "small", disabled: !databases.length || !dashData.may_change, onclick: () => openPublish(p) }, tr("Publish"));
  const unpublish = el(
    "button",
    {
      type: "button",
      class: "link",
      hidden: !dashData.superset || !dashData.may_change || !databases.length,
      onclick: () => (databases.length > 1 ? openRemove(p, databases) : dashRemove(p, databases[0].name)),
    },
    tr("Remove from Superset"),
  );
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
    el("td", {}, el("strong", {}, p.table), el("div", { class: "muted" }, p.name)),
    el("td", {}, p.dialect),
    el("td", {}, c.by || "", el("div", { class: "muted" }, (c.at || "").slice(0, 10))),
    el("td", { class: "num" }, String(c.questions_asked ?? "")),
    el("td", { class: "nowrap" }, publish, " ", unpublish, " ", forget),
  );
}

async function loadDashboards(clearStatus = true) {
  if (clearStatus) dashSay(tr("Loading…"));
  try {
    dashData = await api("GET", `${API_PREFIX}/dashboards`);
    $("dashboards-actions").hidden = !dashData.may_change;
    const superset = dashData.superset
      ? el("p", { class: "muted" }, tr`Published to the Superset at ${dashData.superset_url}.`)
      : el("p", { class: "muted" }, tr("No Superset is configured: profiles can be found and certified here, and published once superset.url is set in the configuration file."));
    $("dashboards-body").replaceChildren(
      superset,
      el("h3", {}, tr("Certified profiles")),
      dashData.profiles.length
        ? dashTable([tr("Table"), tr("Dialect"), tr("Certified by"), tr("Questions"), ""], dashData.profiles.map(dashRow))
        : el("p", { class: "muted empty" }, tr("No profile is certified here yet: press Find a dashboard.")),
    );
    if (clearStatus) dashSay(dashData.may_change ? "" : tr("Authentication is off: turn it on to certify and publish here."));
  } catch (e) {
    $("dashboards-actions").hidden = true;
    $("dashboards-body").replaceChildren();
    dashSay(e.status === 403 ? tr("This key cannot make dashboards: that needs the admin permission, and no row rules or masked columns.") : e.message, true);
  }
}

$("dashboards-actions").replaceChildren(el("button", { type: "button", onclick: () => openFinder() }, tr("Find a dashboard")));

page("dashboards", { needs: "admin", area: "admin", open: () => loadDashboards() });
