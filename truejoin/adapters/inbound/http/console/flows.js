"use strict";
// Flows: where the objects of a certified flow stand, and how they moved. Reads the four
// routes under /flows, and writes one thing: where a flow is drawn, for an administrator. Uses el, api, $, page (console.js), svg (svg.js)
// and flowDrawing, flowMotion, pictogram (flowmap.js). Names, titles and refusals from the
// server are shown as they came, never translated.
//
// Two windows: one of whole days, the last thirty up to today's end by this browser's clock or
// two dates picked in the head; and one of the eight buckets, a day, a week or a month each, that
// follow one another up to the same end. What was read is kept by its window, and asked once.

const FLOW_BUCKETS = 8;
const FLOW_DAYS = 30;
const FLOW_FIRST = "1900-01-01"; // no earlier day is asked for: a year is typed a digit at a time
const FLOW_TYPED = 400; // how long the dates stay as they are before they are asked for
const FLOW_PLAY = 2200; // how long a bucket stays while they are played
const FLOW_ANEW = 3; // how often a flow certified anew is opened again before it is said and left

// What the buckets may be: how the history is asked for them, and what they are called.
const FLOW_UNITS = {
  days: {
    asked: "unit=days&every=1",
    label: tr("Days"),
    title: tr("Standing at the end of each day"),
    play: tr("Play the days"),
    during: tr("on the day"),
    bars: tr("standing at the end of each of the eight days"),
    series: (figures) => tr`Eight days: ${figures}`,
  },
  weeks: {
    asked: "unit=days&every=7",
    label: tr("Weeks"),
    title: tr("Standing at the end of each week"),
    play: tr("Play the weeks"),
    during: tr("in the week"),
    bars: tr("standing at the end of each of the eight weeks"),
    series: (figures) => tr`Eight weeks: ${figures}`,
  },
  months: {
    asked: "unit=months&every=1",
    label: tr("Months"),
    title: tr("Standing at the end of each month"),
    play: tr("Play the months"),
    during: tr("in the month"),
    bars: tr("standing at the end of each of the eight months"),
    series: (figures) => tr`Eight months: ${figures}`,
  },
};

const board = {
  listed: null, // [{ database, flows, error }]
  open: 0, // which visit this is: an answer to an earlier one is not drawn
  key: null, // the flow's address: its name, or database:name where two databases have it
  database: null,
  look: null,
  view: "place",
  picked: null,
  days: null, // the window picked, by its first and last day; null: the last thirty days
  whole: null, // that window as the routes are asked for it
  unit: "weeks",
  week: null, // which of the eight buckets is shown; null: the whole window
  typed: 0, // the timer of dates that were just changed
  next: null, // a view, unit or window that is being read, until it is drawn
  anew: 0, // how often the flow was opened again by itself since somebody last did something
  asked: new Map(), // what was read: figures by view and window, histories by flowPastKey
  past: {}, // by flowPastKey: the history, or { error }
  playing: null,
  arrange: null, // while the boxes are being moved: where they are, and where they were
  parts: {},
};

// -- what the server gave, as text ----------------------------------------------------------

const flowNumber = (n, digits = 0) => n.toLocaleString(LANG, { maximumFractionDigits: digits });
const flowShare = (n) => n.toLocaleString(LANG, { style: "percent", maximumFractionDigits: 0 });

// A figure as the routes give one: its number, "< n" where it is about fewer than n, or a dash
// where there is none (a share of nothing).
function flowFigure(figure, write = flowNumber) {
  if (figure?.below) return `< ${figure.below}`;
  return figure?.value === null || figure?.value === undefined ? "–" : write(figure.value);
}

// What `by` has under a name of the definition. A stage may be called `constructor`, which every
// plain object seems to have.
const flowOwn = (by, name) => (by && Object.hasOwn(by, name) ? by[name] : undefined);

const flowDays = (n) => (n === 1 ? tr("1 day") : tr`${flowNumber(n, 1)} days`);
const flowDate = (text, parts = { day: "numeric", month: "short" }) => new Date(text).toLocaleDateString(LANG, parts);
const flowTitled = (title, name) => title?.[LANG] || title?.en || Object.values(title || {})[0] || name;
const flowTexts = (part) => part?.title?.texts || part?.title;

// What a stage, a place, a measure or an object of this flow is called: the definition's title
// where it gives one, else its name. A place has a name only.
function flowNameOf(name) {
  const stage = board.look.definition.stages.find((s) => s.id === name);
  return stage ? flowTitled(flowTexts(stage), name) : name;
}
const flowMeasureName = (name) => flowTitled(flowTexts(flowOwn(board.look.definition.measures, name)), name);
const flowCounted = () => flowTitled(flowTexts(board.look.definition.objects?.[board.look.definition.follows]), board.look.definition.follows);

// -- which flows there are ------------------------------------------------------------------

// The databases this server serves: the public /health names them.
async function flowDatabases() {
  try {
    const health = await (await fetch("/health", { headers: withAuth() })).json();
    return Object.keys(health.databases || {});
  } catch {
    return [];
  }
}

async function listFlows() {
  const names = await flowDatabases();
  const read = async (database) => {
    try {
      const found = await api("GET", `${API_PREFIX}/flows${database ? `?database=${encodeURIComponent(database)}` : ""}`);
      found.flows.sort((a, b) => a.name.localeCompare(b.name));
      return { database: found.database, flows: found.flows };
    } catch (error) {
      return { database: database || "", flows: [], error };
    }
  };
  return Promise.all((names.length ? names : [null]).map(read));
}

const flowsListed = () => (board.listed || []).flatMap((d) => d.flows.map((f) => ({ ...f, database: d.database })));

// A flow's address is its name. Two databases of one schema may both have it, and then the
// database stands before it: a colon is in no flow's name.
function flowKey(one) {
  const several = flowsListed().filter((f) => f.name === one.name).length > 1;
  return several ? `${one.database}:${one.name}` : one.name;
}

function flowsNav() {
  const shown = (board.listed || []).filter((d) => d.flows.length || d.error);
  $("flows-nav").hidden = !shown.length;
  $("flows-nav").replaceChildren(
    ...shown.flatMap((d) => [
      el("h3", {}, d.database),
      d.error ? el("p", { class: "error" }, d.error.message) : null,
      ...d.flows.map((f) => {
        const key = flowKey({ ...f, database: d.database }), here = key === board.key;
        return el("a", { class: here ? "item current" : "item", href: hashOf("flows", key), "aria-current": here ? "page" : null }, flowTitled(f.title, f.name));
      }),
    ]).filter(Boolean),
  );
}

// -- reading ----------------------------------------------------------------------------------

// Days are written as the routes and the date fields have them, and reckoned without a clock:
// a day the clocks change on is a day like another.
function flowToday() {
  const now = new Date(), two = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}
const flowDayFrom = (day, by) => new Date(Date.parse(`${day}T00:00:00Z`) + by * 86400000).toISOString().slice(0, 10);
const flowLastThirty = () => ({ first: flowDayFrom(flowToday(), 1 - FLOW_DAYS), last: flowToday() });

// From the first day's start up to the last one's end, which is the next day's start.
const flowWhole = ({ first, last }) => ({ from: `${first}T00:00:00`, to: `${flowDayFrom(last, 1)}T00:00:00` });

// The days of a window that begins and ends with one; the last is the one before its end.
const flowFirstDay = ({ from }) => from.slice(0, 10);
const flowLastDay = ({ to }) => flowDayFrom(to.slice(0, 10), -1);
const flowDayCount = (window) => Math.round((Date.parse(`${flowLastDay(window)}T00:00:00Z`) - Date.parse(`${flowFirstDay(window)}T00:00:00Z`)) / 86400000) + 1;

// A window in words, by its days.
function flowSpan(window) {
  const [first, last] = [flowFirstDay(window), flowLastDay(window)], day = { day: "numeric", month: "short" }, full = { ...day, year: "numeric" };
  const ends = flowDate(`${last}T12:00:00`, full);
  return first === last ? ends : `${flowDate(`${first}T12:00:00`, first.slice(0, 4) === last.slice(0, 4) ? day : full)} – ${ends}`;
}

// A bucket's name: its last day, or the month's where it is a whole one of the calendar.
function flowBucketName(moment) {
  if (board.unit === "months" && flowFirstDay(moment).endsWith("-01") && moment.to.slice(8, 10) === "01") return flowDate(moment.from, { month: "short" });
  return flowDate(`${flowLastDay(moment)}T12:00:00`);
}

const flowPath = (...parts) => `${API_PREFIX}/flows/${parts.map(encodeURIComponent).join("/")}?database=${encodeURIComponent(board.database)}`;

// A history goes by the view, the unit and where the window ends.
const flowPastKey = (view, { unit, whole } = board) => `history ${view} ${unit} ${whole.to}`;
const flowPastAt = (view = board.view) => board.past[flowPastKey(view)];

// The window shown: the whole one, or the picked bucket as the history says it.
function flowWindow(week = board.week) {
  if (week === null) return board.whole;
  const { from, to } = flowPastAt().moments[week];
  return { from, to };
}

// The answer to a read, if it is of the definition that is open. Of another one (its digest says
// so) nothing is given to be drawn: the flow is opened again, and to whoever waits this has failed.
async function flowAnswer(path) {
  const visit = board.open, { look } = board;
  try {
    const figures = await api("GET", path);
    if (figures.digest === look.digest) return figures;
  } catch (error) {
    // Refused for what the flow is: as it is now, it may keep no past.
    const now = error.status === 409 ? await api("GET", flowPath(look.name)).catch(() => look) : look;
    if (now.digest === look.digest) throw error;
  }
  flowAnew(visit);
  throw new Error(tr("This flow was certified anew."));
}

// Asked once and kept while the flow is open; a failure is asked again.
function flowKept(key, path) {
  const { asked } = board;
  if (!asked.has(key)) {
    const reading = flowAnswer(path);
    asked.set(key, reading);
    reading.then((figures) => (reading.figures = figures), () => asked.get(key) === reading && asked.delete(key));
  }
  return asked.get(key);
}

const flowFigures = (view, window) => flowKept(`${view} ${window.from} ${window.to}`, `${flowPath(board.look.name, "metrics")}&by=${view}&from=${window.from}&to=${window.to}`);

// The views read to show one: a goal is a stage, and its figures are the stage view's in either.
const flowViews = (view = board.view) => (board.look.definition.goal && view !== "stage" ? [view, "stage"] : [view]);
const flowShown = (view, window) => Promise.all(flowViews(view).map((one) => flowFigures(one, window)));

const flowRead = (view, window) => board.asked.get(`${view} ${window.from} ${window.to}`)?.figures;
const flowNames = (view = board.view) => (view === "place" ? board.look.places.map((p) => p.name) : board.look.definition.stages.map((s) => s.id));
const flowStagesOf = (name) => (board.view === "place" ? board.look.places.find((p) => p.name === name).stages : [name]);
const flowSaysPlaces = () => board.look.definition.stages.some((s) => s.place);

// -- opening ----------------------------------------------------------------------------------

function flowSay(text, error = false) {
  $("flows-status").className = error ? "error" : "";
  $("flows-status").textContent = text;
}

// Somebody did something: what was said before is over.
function flowActed() {
  board.anew = 0;
  flowSay("");
}

function flowNotice(title, ...lines) {
  flowMotion.move([]);
  board.parts = {};
  $("flows-body").replaceChildren(el("div", { class: "welcome flow-notice" }, el("p", {}, el("strong", {}, title)), ...lines));
}

const flowAgain = (then) => el("div", { class: "bar" }, el("button", { type: "button", class: "secondary small", onclick: then }, tr("Try again")));

// Every flow is closed to this caller (row rules, or masks nothing says enough about): the gate,
// with the reason as the server gives it.
function flowGate(message) {
  clearCurrent();
  $("view-gate").hidden = false;
  $("gate").replaceChildren(
    el("div", { class: "welcome" }, el("p", {}, el("strong", {}, tr("You may not read the flows here."))), el("p", {}, message), el("p", {}, tr("Flows are sums over every row. Ask an administrator for a key they are open to."))),
  );
}

async function openFlows([key, picked], moved) {
  if (board.arrange) return flowStay(key, picked, moved);
  const visit = ++board.open;
  flowStop();
  flowActed();
  if (!board.listed || !key) {
    if (!board.listed) flowNotice(tr("Loading…"));
    const listed = await listFlows();
    if (visit !== board.open) return;
    board.listed = listed;
    if (listed.length && listed.every((d) => d.error?.status === 403)) return flowGate(listed[0].error.message);
  }
  const flows = flowsListed();
  if (!key) {
    const one = flows.find((f) => flowKey(f) === board.key) || flows[0];
    if (!one) {
      flowsNav();
      return flowNone();
    }
    key = flowKey(one);
    address("flows", [key], true);
  }
  // A bare name that two databases have: the first of them, named fully.
  const named = flows.find((f) => flowKey(f) === key) ? null : flows.find((f) => f.name === key);
  if (named) {
    key = flowKey(named);
    address("flows", [key, picked], true);
  }
  // The same flow, another place: what is on screen is picked in, and nothing is asked again.
  if (!moved && key === board.key && board.parts.map && picked && picked !== board.picked) {
    if (flowNames().includes(picked)) return flowPick(picked, false);
    const other = board.view === "place" ? "stage" : "place";
    if (flowNames(other).includes(picked)) return flowTurn({ view: other, picked, say: false });
  }
  return openFlow(key, picked, visit);
}

// Which database a flow's address is about: the listed one's; else, for a flow that is not in
// a list (its tables changed, it is masked for the caller), each is asked, for its reason.
async function lookAt(key) {
  const listed = flowsListed().find((f) => flowKey(f) === key);
  const named = /^([^:]+):(.+)$/.exec(key);
  const [name, databases] = listed ? [listed.name, [listed.database]] : named ? [named[2], [named[1]]] : [key, (board.listed || []).map((d) => d.database)];
  const refused = [];
  // No flow is called so, and the browser would take them for a step in the path: nobody is asked.
  if (name === "." || name === "..") return { refused };
  for (const database of databases) {
    try {
      return { look: await api("GET", `${API_PREFIX}/flows/${encodeURIComponent(name)}${database ? `?database=${encodeURIComponent(database)}` : ""}`) };
    } catch (error) {
      refused.push({ database, error });
    }
  }
  return { refused };
}

async function openFlow(key, picked, visit, view = null) {
  Object.assign(board, { key, look: null, week: null, next: null, past: {}, picked: null, whole: flowWhole(board.days || flowLastThirty()) });
  board.asked.clear();
  board.parts = {};
  flowsNav();
  flowNotice(tr("Loading…"));
  const { look, refused } = await lookAt(key);
  if (visit !== board.open) return;
  if (!look) return flowRefused(refused);
  board.look = look;
  board.database = look.database;
  board.view = flowSaysPlaces() && view !== "stage" ? "place" : "stage";
  if (picked && !flowNames().includes(picked) && flowNames("stage").includes(picked)) board.view = "stage";
  board.picked = picked && flowNames().includes(picked) ? picked : flowNames()[0];
  try {
    await flowShown(board.view, board.whole);
  } catch (error) {
    if (visit !== board.open) return;
    if (error.status !== 429) board.days = null; // the dates are not on the page to be put right
    flowRefused([{ database: board.database, error }]);
    return;
  }
  if (visit !== board.open) return;
  flowBuild();
  if (board.anew) flowOpenedAnew();
  await flowPast(visit);
}

// Certified anew while it was open: its look and every figure are read again, and what was asked
// for or shown is kept, the window, the unit, the view and the picked place, where there still is
// one. While the boxes are being moved this waits for the end of that. It ends, too, where the
// flow and its figures go on disagreeing.
function flowAnew(visit) {
  if (visit !== board.open) return undefined;
  if (board.arrange) {
    board.arrange.anew = true;
    return undefined;
  }
  flowStop();
  flowUndated();
  flowSay("");
  if (board.anew === FLOW_ANEW) {
    board.open++;
    return flowNotice(
      tr("This flow is being certified anew again and again."),
      el("p", {}, tr("Its figures kept coming from another definition than the one just read, so none are shown. Wait a little and try again.")),
      flowAgain(() => go("flows", board.key)),
    );
  }
  board.anew++;
  const { view, unit, days, picked = flowSamePlace(view) } = { view: board.view, unit: board.unit, days: board.days, ...board.next };
  Object.assign(board, { unit, days });
  return openFlow(board.key, picked, ++board.open, view);
}

function flowOpenedAnew() {
  const { look } = board;
  for (const flow of board.listed.find((d) => d.database === look.database)?.flows || []) if (flow.name === look.name) flow.title = look.title;
  flowsNav();
  if (currentView === "flows") address("flows", [board.key, board.picked], true);
  flowSay(tr("This flow was certified anew while it was open: it is shown as it is now."));
}

// The eight buckets, after the figures: what they fill is drawn without them until then.
async function flowPast(visit = board.open) {
  if (flowPastless()) return;
  await Promise.all(flowViews().filter((view) => !flowPastAt(view)?.moments).map((view) => flowPastOf(view, visit)));
}

const flowPastRead = (view, at = board) => flowKept(flowPastKey(view, at), `${flowPath(board.look.name, "history")}&to=${at.whole.to}&${FLOW_UNITS[at.unit].asked}&count=${FLOW_BUCKETS}&by=${view}`);

async function flowPastOf(view, visit) {
  const key = flowPastKey(view), known = board.past;
  delete known[key];
  let past;
  try {
    past = await flowPastRead(view);
  } catch (error) {
    past = { error };
  }
  if (visit !== board.open || known[key] === past) return;
  known[key] = past;
  if (key === flowPastKey(board.view)) flowDraw();
  else if (key === flowPastKey("stage")) flowTiles(); // the goal's line, and nothing else
}

// -- what stands in place of the screen ---------------------------------------------------------

const flowCommand = (text) => el("code", {}, ...text.split(" ").flatMap((word) => [el("span", {}, word), " "]));

function flowNone() {
  const failed = (board.listed || []).find((d) => d.error);
  if (failed) return flowRefused(board.listed.filter((d) => d.error).map((d) => ({ database: d.database, error: d.error })));
  return flowNotice(
    tr("No flow is certified yet."),
    el("p", {}, tr("A flow says where the objects of a database stand, stage by stage. It is written in a file and certified by command, on the server:")),
    el(
      "ol",
      { class: "plain" },
      el("li", {}, tr("Write the definition: what is followed, and the stages it passes through.")),
      el("li", {}, tr("Ask the database whether it reads right:"), " ", flowCommand("truejoin flow check -d <database> -f flow.yaml")),
      el("li", {}, tr("Certify it, and it is here:"), " ", flowCommand("truejoin flow certify -d <database> -f flow.yaml --by <name>")),
    ),
  );
}

// How the server says that a flow is another database's (application/flows/service.py). Each
// database was asked for a flow that no list has: what those say is not why it is not given.
const FLOW_ELSEWHERE = "is not one the flow";

// A flow that is not given: the server's words, and what can be done about it.
function flowRefused(all) {
  const about = all.filter((r) => !r.error.message.includes(FLOW_ELSEWHERE));
  const refused = about.length ? about : all;
  const status = refused.length ? Math.max(...refused.map((r) => r.error.status || 0)) : 404;
  const what = {
    403: [tr("You may not read this flow."), tr("It reads a column that is masked for you. Ask an administrator, or pick another flow at the side.")],
    404: [tr("There is no such flow."), tr("Pick one at the side.")],
    409: [tr("This flow cannot be read as it stands."), tr("Once the reason is put right, check and certify the definition again: truejoin flow check, then truejoin flow certify.")],
    429: [tr("The server is busy with other flows."), tr("Wait a few seconds and try again.")],
    502: [tr("The database did not answer."), tr("Nothing is wrong with the flow itself. Try again; if it goes on, the database's administrator can say why.")],
  }[status] || [tr("The flow could not be read."), tr("Try again; if it goes on, the server's log says more.")];
  // The same words from every database are said once, and for none of them.
  const same = refused.every((r) => r.error.message === refused[0].error.message);
  const several = refused.length > 1 && !same;
  flowNotice(
    what[0],
    ...(same ? refused.slice(0, 1) : refused).map((r) => el("p", {}, several && r.database ? `${r.database}: ${r.error.message}` : r.error.message)),
    el("p", {}, what[1]),
    status === 403 || status === 404 ? null : flowAgain(() => {
      board.listed = null; // the lists too: a database that did not answer is missing from them
      go("flows", ...(board.key ? [board.key] : []));
    }),
  );
}

// -- the screen -----------------------------------------------------------------------------------

function flowBuild() {
  const parts = (board.parts = {
    head: el("header", { class: "page-head flow-head" }),
    tiles: el("div", { class: "flow-tiles" }),
    map: el("div", { class: "flow-canvas" }),
    key: el("ul", { class: "flow-key" }),
    weeks: el("div", { class: "flow-weeks" }),
    picked: el("div", { class: "flow-picked", "aria-live": "polite" }),
  });
  flowWeeksHead();
  $("flows-body").replaceChildren(parts.head, parts.tiles, el("div", { class: "flow-frame" }, parts.map, parts.key), el("div", { class: "flow-lower" }, parts.weeks, parts.picked));
  flowHead();
  flowDraw();
  flowSight();
  let drawnAt = parts.map.clientWidth;
  new ResizeObserver(() => {
    if (parts !== board.parts || !parts.map.clientWidth || parts.map.clientWidth === drawnAt) return;
    drawnAt = parts.map.clientWidth;
    flowMap();
  }).observe(parts.map);
}

function flowHead() {
  const { look } = board;
  board.parts.actions = el("div", { class: "bar" });
  board.parts.head.replaceChildren(
    el(
      "div",
      {},
      el("h2", {}, flowTitled(look.title, look.name)),
      el("p", { class: "flow-facts" }, el("span", {}, look.database), flowDates(), el("span", {}, tr`Certified by ${look.certified.by} on ${flowDate(look.certified.at, { day: "numeric", month: "short", year: "numeric" })}`), el("code", { title: tr("What identifies the certified definition") }, look.digest)),
    ),
    board.parts.actions,
  );
  flowActions();
}

// The window, by its first and last day.
function flowDates() {
  const { parts } = board;
  if (flowPastless()) return el("span", {}, tr("as it stands now"));
  const field = (label) => el("input", { type: "date", "aria-label": label, onchange: flowDated });
  parts.first = field(tr("First day"));
  parts.last = field(tr("Last day"));
  parts.back = el("button", { type: "button", class: "ghost small", onclick: flowThirty }, tr("Last 30 days"));
  parts.window = el("span", { class: "flow-window", onfocusout: flowDatesLeft }, parts.first, "–", parts.last);
  flowDatesFill();
  if (board.days) parts.window.append(parts.back);
  return parts.window;
}

// The two days the fields hold, or null while they are no window that may be asked for. Each
// field is held to the other, and to today.
function flowDaysSaid() {
  const { first, last } = board.parts, today = flowToday();
  // Written only where it changes: Chrome forgets the digits typed so far in a field it is written to.
  const hold = (field, min, max) => {
    if (field.min !== min) field.min = min;
    if (field.max !== max) field.max = max;
  };
  hold(first, FLOW_FIRST, last.value && last.value < today ? last.value : today);
  hold(last, first.value > FLOW_FIRST ? first.value : FLOW_FIRST, today);
  return first.value && last.value && first.validity.valid && last.validity.valid ? { first: first.value, last: last.value } : null;
}

// A date typed by keyboard passes through others: they are asked for once they stay.
function flowDated() {
  flowUndated();
  const visit = board.open, days = flowDaysSaid();
  if (!days) return;
  board.typed = setTimeout(() => {
    board.typed = 0;
    if (visit === board.open) flowTurn({ days });
  }, FLOW_TYPED);
}

function flowUndated() {
  clearTimeout(board.typed);
  board.typed = 0;
}

// The fields as the window shown has them.
function flowDatesFill() {
  const { parts, whole } = board;
  if (parts.first.value !== flowFirstDay(whole)) parts.first.value = flowFirstDay(whole);
  if (parts.last.value !== flowLastDay(whole)) parts.last.value = flowLastDay(whole);
  flowDaysSaid();
}

// Left as no window: they say again what is shown. Fields that are taken off the page are left too.
function flowDatesLeft(e) {
  if (e.currentTarget !== board.parts.window) return;
  if (!e.currentTarget.contains(e.relatedTarget) && !flowDaysSaid()) flowDatesFill();
}

function flowThirty() {
  flowUndated();
  board.parts.first.focus(); // the button goes once it is done
  return flowTurn({ days: null });
}

// The switch between the two views and the way into arranging; while arranging, its ways out.
function flowActions() {
  const { parts } = board, button = (kind, label, onclick) => el("button", { type: "button", class: `${kind} small`, onclick }, label);
  if (board.arrange) {
    parts.save = button("primary", tr("Save positions"), flowSave);
    parts.certified = button("secondary", tr("As certified"), flowAsCertified);
    parts.said = el("span", { class: "sr-only", role: "status" });
    return parts.actions.replaceChildren(parts.save, button("secondary", tr("Cancel"), () => flowArranged()), parts.certified, parts.said);
  }
  const views = flowSaysPlaces()
    ? el(
        "fieldset",
        { class: "modes" },
        el("legend", { class: "sr-only" }, tr("Show the flow by")),
        ...[["place", tr("Places")], ["stage", tr("Stages")]].map(([view, label]) => el("label", {}, el("input", { type: "radio", name: "flow-view", value: view, checked: board.view === view, onchange: () => flowTurn({ view }) }), label)),
      )
    : null;
  parts.arrange = ACCESS.admin ? button("secondary", tr("Arrange"), flowArrange) : null;
  return parts.actions.replaceChildren(...[views, parts.arrange].filter(Boolean));
}

// Everything the shown window is in. The figures are there: what is asked is asked before.
function flowDraw() {
  flowTiles();
  flowMap();
  flowWeeks();
  flowPicked();
}

const flowNow = () => flowRead(board.view, flowWindow());
const flowMoments = () => flowPastAt()?.moments || null;
const flowWeekAt = () => board.week ?? FLOW_BUCKETS - 1; // the window ends where the last bucket ends

// -- the tiles

function flowSpark(series) {
  const known = series.map((f, i) => [i, f.value]).filter(([, v]) => v !== null);
  if (known.length < 2) return null;
  const top = Math.max(1, ...known.map(([, v]) => v));
  const x = (i) => 5 + (i * 86) / (series.length - 1), y = (v) => 35 - (30 * v) / top;
  // A bucket that is held back breaks the line: nothing is drawn across it.
  const runs = known.reduce((all, [i, v]) => (all.length && all.at(-1).at(-1)[0] === i - 1 ? all.at(-1).push([i, v]) : all.push([[i, v]]), all), []);
  const here = series[flowWeekAt()];
  return svg(
    "svg",
    { class: "flow-spark", viewBox: "0 0 96 40", role: "img", "aria-label": FLOW_UNITS[board.unit].series(series.map((f) => flowFigure(f)).join(", ")) },
    ...runs.map((run) => svg("polyline", { points: run.map(([i, v]) => `${x(i)},${y(v)}`).join(" ") })),
    here.value === null ? null : svg("circle", { cx: x(flowWeekAt()), cy: y(here.value), r: 4 }),
  );
}

function flowTile(title, big, beside, series = null) {
  return el("div", { class: "flow-tile" }, el("h3", {}, title), el("p", {}, el("span", { class: "big" }, big), beside ? el("span", { class: "of" }, beside) : null), series ? flowSpark(series) : null);
}

function flowTiles() {
  const figures = flowNow(), moments = flowMoments(), first = flowNames()[0], goal = flowRead("stage", flowWindow())?.goal;
  const long = flowDayCount(board.whole);
  const during = board.week !== null ? FLOW_UNITS[board.unit].during : long === 1 ? tr("in 1 day") : tr`in ${flowNumber(long)} days`;
  const tiles = [flowTile(tr`In the flow: ${flowCounted()}`, flowFigure(figures.counted), "", moments?.map((m) => m.counted))];
  if (goal) tiles.push(flowTile(tr`Reached ${flowNameOf(goal.stage)}`, flowFigure(goal.reached), during, flowPastAt("stage")?.moments?.map((m) => m.inflow[goal.stage])));
  else if (flowOwn(figures.inflow, first)) tiles.push(flowTile(tr`New in ${flowNameOf(first)}`, flowFigure(figures.inflow[first]), during, moments?.map((m) => m.inflow[first])));
  const late = board.look.definition.stages.find((s) => flowOwn(figures.late, s.id));
  if (late) tiles.push(flowTile(tr`Late: ${flowNameOf(late.id)}`, flowFigure(figures.late[late.id].share, flowShare), figures.late[late.id].share.below ? tr(" judged").trim() : tr`of ${flowFigure(figures.late[late.id].judged)} judged`));
  const [measure] = Object.keys(board.look.definition.measures || {});
  if (goal && measure) tiles.push(flowTile(tr`Before ${flowNameOf(goal.stage)}: ${flowMeasureName(measure)}`, flowFigure(goal.waiting[measure]), goal.waiting[measure].below ? flowCounted() : ""));
  else if (measure && flowOwn(figures.measures, measure)) tiles.push(flowTile(tr`In the whole flow: ${flowMeasureName(measure)}`, ...flowSum(Object.values(figures.measures[measure].amount))));
  board.parts.tiles.replaceChildren(...tiles);
}

// An amount over every place: the sum of what is given, and how many places are not in it. Where
// all that is given is the nothing of empty places, there is no sum to say beside those.
function flowSum(amounts) {
  const held = amounts.filter((a) => a.below).length, given = amounts.filter((a) => a.value !== null);
  const none = held ? given.every((a) => a.value === 0) : !given.length;
  const sum = none ? null : given.reduce((all, a) => all + a.value, 0);
  return [flowFigure({ value: sum }), held ? tr`${held} held back` : ""];
}

// -- the canvas

// The lateness of a place's stages in the window, the greatest share first. How late an entry is
// stays a stage's: the routes give it so in both views.
function flowLate(name, figures) {
  return flowStagesOf(name)
    .filter((stage) => flowOwn(figures.late, stage))
    .map((stage) => ({ stage, ...figures.late[stage] }))
    .sort((a, b) => (b.share.value || 0) - (a.share.value || 0));
}

// A share held back is about too few judged, not too few late: it is said of those.
const flowLateText = (late) => (late.share.below ? tr`${flowFigure(late.share)} judged` : tr`${flowFigure(late.share, flowShare)} late of ${flowFigure(late.judged)}`);
const flowMoved = (move) => move.objects.below || move.objects.value > 0;

// The moves of this view: those of the window, and those of the other windows read so far, which
// are drawn as a thin line where nothing went that way in this one.
function flowMoves(figures) {
  const key = (move) => `${move.from} ${move.to}`;
  const now = new Map(figures.transitions.filter(flowMoved).map((move) => [key(move), move]));
  const known = new Map();
  for (const [asked, reading] of board.asked) {
    if (asked.startsWith(`${board.view} `)) for (const move of reading.figures?.transitions || []) if (flowMoved(move)) known.set(key(move), move);
  }
  const order = Object.fromEntries(flowNames().map((name, i) => [name, i]));
  return [...known.values()]
    .sort((a, b) => order[a.from] - order[b.from] || order[a.to] - order[b.to])
    .map(({ from, to }) => {
      const move = now.get(`${from} ${to}`), way = `${flowNameOf(from)} → ${flowNameOf(to)}`;
      const back = order[from] > order[to];
      if (!move) return { from, to, back, idle: true, title: tr`${way}: none in this window`, count: "", days: "" };
      const held = Boolean(move.objects.below), days = !held && move.median_days.value !== null ? flowDays(move.median_days.value) : "";
      const count = flowFigure(move.objects);
      return { from, to, back, held, count, days, objects: held ? 0 : move.objects.value, crossing: move.median_days.value, title: days ? tr`${way}: ${count}, median ${days}` : `${way}: ${count}` };
    });
}

function flowMap() {
  const { map, key } = board.parts, figures = flowNow(), { look, arrange } = board;
  if (arrange?.drag) return; // a box is held: it is drawn once it is let go
  const held = document.activeElement?.dataset?.place; // a new drawing gives the focus back
  const moves = flowMoves(figures), moments = flowMoments();
  const leaves = new Set(moves.filter((move) => !move.idle).map((move) => move.from));
  const anyLate = look.definition.stages.some((s) => flowOwn(figures.late, s.id) || flowOwn(flowRead(board.view, board.whole).late, s.id));
  const most = Math.max(0, ...flowRead(board.view, board.whole).transitions.map((t) => t.objects.value || 0));
  const drawing = flowDrawing(
    {
      names: flowNames(),
      positions: flowPositions(),
      cells: arrange?.cells,
      spare: arrange ? 1 : 0,
      moves,
      most, // a bucket's ribbons are as thick as the whole window's would be for as many
      label: tr("Where the objects stand, and how they moved"),
      boxHigh: 78 + (flowPastless() ? 0 : 62) + (anyLate ? 36 : 0),
      box: (name, g, m) => flowBox(name, g, m, { figures, moments, leaves: leaves.has(name) }),
    },
    map.clientWidth || 980,
  );
  Object.assign(board.parts, { nodes: drawing.nodes, measure: drawing.measure });
  const { scrollLeft } = map;
  map.replaceChildren(drawing.root);
  map.scrollLeft = scrollLeft;
  // A name longer than its box is cut, and whole in the box's title.
  for (const label of drawing.root.querySelectorAll(".flow-name")) flowFit(label, Number(label.dataset.room));
  for (const words of drawing.root.querySelectorAll(".flow-late")) flowFold(words, Number(words.dataset.room));
  flowMarks();
  if (held) drawing.nodes[held]?.focus({ preventScroll: true });
  flowMotion.move(arrange ? [] : drawing.dots);
  flowKeyOf(key, { moves, moments, means: Boolean(drawing.root.querySelector(".flow-mean")), per: drawing.per, dots: drawing.dots.length, least: figures.least });
}

const flowPastless = () => Boolean(flowRead(board.view, board.whole).without);

function flowFit(label, room) {
  const whole = label.textContent;
  for (let n = whole.length - 1; n > 0 && label.getComputedTextLength() > room; n--) label.textContent = `${whole.slice(0, n)}…`;
}

// Words that do not fit go on in a second line, parted where the longer of the two is shortest:
// a number is never cut. A box has the height for it.
function flowFold(label, room) {
  if (label.getComputedTextLength() <= room) return;
  const words = label.textContent.split(" "), longer = (n) => Math.max(words.slice(0, n).join(" ").length, words.slice(n).join(" ").length);
  const at = words.slice(1).reduce((best, _, i) => (longer(i + 1) < longer(best) ? i + 1 : best), 1);
  label.replaceChildren(svg("tspan", {}, `${words.slice(0, at).join(" ")} `), svg("tspan", { x: label.getAttribute("x"), dy: 14 }, words.slice(at).join(" ")));
}

function flowBox(name, g, m, { figures, moments, leaves }) {
  const title = flowNameOf(name), stock = figures.stock[name], late = flowLate(name, figures)[0];
  const icon = flowIcon(name), right = m.wide - 14, room = m.wide - 28;
  const said = [tr`${title}: ${flowFigure(stock)} standing`];
  if (icon) g.append(icon);
  g.append(svg("text", { class: "flow-stock", x: right, y: 40, "text-anchor": "end" }, flowFigure(stock)));
  g.append(svg("text", { class: "flow-name", x: 14, y: 62, "data-room": room }, title));
  let y = 66;
  if (moments) {
    const series = moments.map((moment) => moment.stock[name]), known = series.every((f) => f.value !== null);
    const top = Math.max(1, ...series.map((f) => f.value || 0)), base = 118, tall = 42, each = room / series.length;
    series.forEach((f, i) => {
      const height = f.value === null ? 8 : Math.max(1, (tall * f.value) / top);
      const cls = `flow-bar${f.value === null ? " held" : ""}${i === flowWeekAt() ? " at" : ""}`;
      g.append(svg("rect", { class: cls, x: 14 + i * each, y: base - height, width: Math.max(2, each - 3), height }));
    });
    // The one figure worked out here: what stood there on average at the ends of the buckets. Only
    // where something leaves: where nothing does it only grows, and its mean says nothing.
    const mean = known ? series.reduce((sum, f) => sum + f.value, 0) / series.length : 0;
    if (leaves && mean) {
      const at = base - (tall * mean) / top;
      g.append(svg("line", { class: "flow-mean", x1: 10, x2: m.wide - 10, y1: at, y2: at }), svg("text", { class: "flow-average", x: 14, y: 134 }, tr`average ${flowNumber(mean, 1)}`));
      said.push(tr`average ${flowNumber(mean, 1)}`);
    }
    said.push(FLOW_UNITS[board.unit].series(series.map((f) => flowFigure(f)).join(", ")));
  }
  if (!flowPastless()) y = 140;
  if (late?.share.value) {
    g.append(pictogram("warning--alt", { class: "flow-pictogram late", transform: `translate(14 ${y + 1}) scale(0.44)` }), svg("text", { class: "flow-late", x: 32, y: y + 12, "data-room": m.wide - 40 }, flowLateText(late)));
    said.push(`${flowNameOf(late.stage)}: ${flowLateText(late)}`);
  }
  g.append(svg("title", {}, said.join("\n")));
  g.setAttribute("aria-label", board.arrange ? flowCellSaid(name) : said.join(". "));
  g.addEventListener("click", () => flowPick(name));
  if (board.arrange) {
    g.addEventListener("pointerdown", (e) => flowDrag(name, e));
    // A finger on a box moves the box, not the page. Said here: Chrome takes no touch-action from
    // what is inside an svg, and on the whole drawing it would hold back the finger beside a box.
    g.addEventListener("touchmove", (e) => e.preventDefault(), { passive: false });
  }
  g.addEventListener("keydown", (e) => {
    if (board.arrange && FLOW_ARROWS[e.key]) return flowStep(name, e);
    if (e.key !== "Enter" && e.key !== " ") return;
    e.preventDefault();
    flowPick(name);
  });
}

function flowIcon(name) {
  const icon = flowOwn(board.look.icons, name);
  return icon ? pictogram(icon, { transform: "translate(13 14) scale(0.88)" }) : null;
}

// What the drawing's marks mean: those that are on it, and no others.
function flowKeyOf(list, { moves, moments, means, per, dots, least }) {
  const mark = (...children) => svg("svg", { width: 20, height: 12, viewBox: "0 0 20 12", "aria-hidden": "true" }, ...children);
  const line = (cls, thick) => mark(svg("path", { class: cls, d: "M0,6 L20,6", "stroke-width": thick }));
  const shown = moves.filter((move) => !move.idle), lines = [];
  const add = (sign, text) => lines.push(el("li", {}, sign, text));
  if (!shown.length && !flowPastless()) lines.push(el("li", { class: "said" }, tr("Nothing moved in this window.")));
  if (dots) add(mark(svg("circle", { class: "flow-dot", cx: 10, cy: 6, r: 3.5 })), tr`one dot: ${flowNumber(per)} ${flowCounted()}`);
  if (shown.some((move) => !move.held)) add(line("flow-ribbon", 8), tr("as thick as what moved; the days are the median"));
  if (shown.some((move) => move.back)) add(line("flow-ribbon back", 5), tr("goes back"));
  if (moves.some((move) => move.idle)) add(line("flow-idle", 1), tr("none in this window"));
  if (moments) add(mark(svg("rect", { class: "flow-bar", x: 4, y: 2, width: 5, height: 10 }), svg("rect", { class: "flow-bar at", x: 11, y: 5, width: 5, height: 7 })), FLOW_UNITS[board.unit].bars);
  if (means) add(mark(svg("line", { class: "flow-mean", x1: 0, x2: 20, y1: 6, y2: 6 })), tr("their average, where something leaves"));
  if (least > 1) lines.push(el("li", {}, tr`< ${least}: held back, being about fewer than ${least}; its ribbon's thickness says nothing`));
  list.replaceChildren(...lines);
}

// -- picking a place, another view

function flowMarks() {
  for (const [name, node] of Object.entries(board.parts.nodes)) {
    node.classList.toggle("on", name === board.picked);
    node.setAttribute("aria-pressed", String(name === board.picked));
  }
  for (const cell of board.parts.weeks.querySelectorAll("[data-row]")) cell.classList.toggle("on", cell.dataset.row === board.picked);
}

// What of another view stands for what is picked in this one.
function flowSamePlace(view) {
  const { picked, look } = board;
  if (view === board.view) return picked;
  return view === "stage" ? look.places.find((p) => p.name === picked).stages[0] : look.places.find((p) => p.stages.includes(picked)).name;
}

function flowPick(name, say = true) {
  board.anew = 0;
  board.picked = name;
  if (say) address("flows", [board.key, name]);
  flowMarks();
  flowSight();
  flowPicked();
}

// The picked place in sight, where the drawing is wider than the window.
function flowSight() {
  const { map, nodes } = board.parts, box = nodes[board.picked].getBoundingClientRect(), seen = map.getBoundingClientRect();
  if (box.left < seen.left) map.scrollLeft -= seen.left - box.left + 14;
  else if (box.right > seen.right) map.scrollLeft += box.right - seen.right + 14;
}

// Another view, unit or window, and any that was asked for and is not drawn yet with it. What it
// shows is read first, and until then the screen is as it was; only the last one asked is drawn.
async function flowTurn(change) {
  const visit = board.open;
  flowStop();
  const next = (board.next = { view: board.view, unit: board.unit, days: board.days, ...board.next, ...change });
  if (next.days) {
    const thirty = flowLastThirty();
    if (next.days.first === thirty.first && next.days.last === thirty.last) next.days = null;
  }
  next.whole = flowWhole(next.days || flowLastThirty());
  const still = () => visit === board.open && next === board.next && !board.arrange;
  flowActed();
  board.parts.map.setAttribute("aria-busy", "true");
  try {
    await flowShown(next.view, next.whole);
    if (board.week !== null && next.view !== board.view) {
      const { from, to } = flowWindow(); // the same bucket in either view
      await flowShown(next.view, { from, to });
    }
    // Another unit changes nothing but the buckets: they are waited for, and drawn at once.
    if (next.unit !== board.unit && !flowPastless()) await Promise.all(flowViews(next.view).map((view) => flowPastRead(view, next)));
  } catch (error) {
    if (!still()) return;
    board.next = null;
    flowControls(); // back to what is shown
    return flowSay(error.message, true);
  } finally {
    if (!board.next || next === board.next) board.parts.map?.removeAttribute("aria-busy");
  }
  if (!still()) return; // or it is being arranged by now, as it was
  const turned = next.view !== board.view;
  const week = next.unit === board.unit && next.whole.to === board.whole.to && next.whole.from === board.whole.from ? board.week : null;
  if (turned) board.picked = next.picked || flowSamePlace(next.view);
  board.turn = (board.turn || 0) + 1; // a bucket still being read is of what was shown
  Object.assign(board, { view: next.view, unit: next.unit, days: next.days, whole: next.whole, week: null, next: null });
  for (const view of flowViews()) {
    const read = board.asked.get(flowPastKey(view))?.figures;
    if (read) board.past[flowPastKey(view)] = read;
  }
  if (turned && next.say !== false) address("flows", [board.key, board.picked]);
  flowControls();
  flowDraw();
  if (turned) flowSight();
  const turn = board.turn;
  await flowPast(visit);
  if (week !== null && visit === board.open && turn === board.turn && flowMoments()) await flowShow(week);
}

// The switches and the dates as what is shown has them; not a date that is being typed.
function flowControls() {
  const { parts } = board;
  for (const radio of parts.head.querySelectorAll('[name="flow-view"]')) radio.checked = radio.value === board.view;
  for (const radio of parts.weeks.querySelectorAll('[name="flow-unit"]')) radio.checked = radio.value === board.unit;
  if (!parts.window) return;
  if (!board.typed && flowDaysSaid()) flowDatesFill();
  if (!board.days) parts.back.remove();
  else if (!parts.back.isConnected) parts.window.append(parts.back);
}

// -- arranging: where the boxes stand, moved by an administrator for everybody

const FLOW_ARROWS = { ArrowLeft: ["col", -1], ArrowRight: ["col", 1], ArrowUp: ["row", -1], ArrowDown: ["row", 1] };
const FLOW_EDGE = 24; // how near the drawing's edge a held box scrolls it

const flowPositions = () => (board.view === "place" ? board.look.place_positions : board.look.positions) || {};
const flowCellOf = (name) => board.arrange.cells.find((c) => c.name === name);
const flowCellSaid = (name) => tr`${flowNameOf(name)}: column ${flowNumber(flowCellOf(name).col + 1, 1)}, row ${flowNumber(flowCellOf(name).row + 1, 1)}`;

function flowArrange() {
  flowStop();
  board.next = null; // what was being read is not waited for
  flowUndated();
  flowControls();
  flowActed();
  const { cells, left, top } = flowCells(flowNames(), flowPositions());
  board.arrange = { cells, left, top, were: cells.map((c) => ({ ...c })), drag: null, sent: false };
  flowArranging();
  board.parts.nodes[board.picked].focus({ preventScroll: true });
}

// What the mode changes on the page. The list, the dates and the buckets are out of reach while it
// is on: it ends by its own controls, and what was moved is not lost by a click beside them.
function flowArranging() {
  const on = Boolean(board.arrange);
  for (const part of [$("flows-nav"), board.parts.window, board.parts.weeks]) if (part) part.inert = on;
  if (!board.parts.map) return;
  board.parts.map.classList.toggle("arranging", on);
  flowActions();
  flowMap();
}

// Every way out of the mode, with the look the server answered where there is one.
function flowArranged(look = null) {
  if (board.arrange.sent) return undefined;
  // Certified anew meanwhile: read again, and nothing is drawn of the one look with the other's figures.
  const anew = board.arrange.anew || (look && look.digest !== board.look.digest);
  board.arrange = null;
  flowSay("");
  if (anew) board.parts = {};
  else if (look) board.look = look;
  flowArranging();
  if (anew) return flowAnew(board.open);
  flowSight();
  return board.parts.arrange?.focus();
}

// An address asked for while the boxes are being moved: one in this drawing is picked, and any
// other waits, with the address put back.
function flowStay(key, picked, moved) {
  if (moved) flowMap(); // back from another screen, whose width may have changed
  if (key === board.key && flowNames().includes(picked)) return flowPick(picked, false);
  return address("flows", [board.key, board.picked], true);
}

// The last whole column (or row) a box may go to: one past the others, or where it is already.
function flowLast(name, by) {
  const others = board.arrange.cells.filter((c) => c.name !== name).map((c) => c[by]);
  return Math.max(Math.floor(flowCellOf(name)[by] + NEAR), Math.ceil(Math.max(-1, ...others) - NEAR) + 1);
}

function flowMayStand(name, { col, row }) {
  if (col < 0 || row < 0 || col > flowLast(name, "col") + 1 - NEAR || row > flowLast(name, "row") + 1 - NEAR) return false;
  return !board.arrange.cells.some((c) => c.name !== name && Math.abs(c.col - col) < 1 - NEAR && Math.abs(c.row - row) < 1 - NEAR);
}

const flowMovedBoxes = () => (board.arrange ? board.arrange.cells.filter((c, i) => c.col !== board.arrange.were[i].col || c.row !== board.arrange.were[i].row) : []);

// By keyboard: to the next whole column or row, which is a cell for a box that stands on one.
function flowStep(name, e) {
  if (e.altKey || e.ctrlKey || e.metaKey) return;
  e.preventDefault();
  const { arrange, parts } = board, [by, way] = FLOW_ARROWS[e.key], cell = flowCellOf(name);
  if (arrange.drag || arrange.sent) return;
  const to = { ...cell, [by]: way > 0 ? Math.floor(cell[by] + NEAR) + 1 : Math.ceil(cell[by] - NEAR) - 1 };
  if (flowMayStand(name, to)) {
    Object.assign(cell, to);
    flowMap();
    board.parts.nodes[name].scrollIntoView({ block: "nearest", inline: "nearest" });
  }
  parts.said.textContent = flowCellSaid(name);
}

// By pointer: the box follows it, and once let go takes the nearest cell, or goes back where
// something stands there. Until it has moved a little it is a press, which picks the box.
function flowDrag(name, e) {
  const { arrange, parts } = board;
  if (!arrange || arrange.drag || arrange.sent || e.button !== 0 || !e.isPrimary) return;
  const node = parts.nodes[name], root = node.ownerSVGElement, m = parts.measure, cell = flowCellOf(name);
  const from = [m.x(cell.col), m.y(cell.row)], on = () => root.getBoundingClientRect();
  const held = [e.clientX - on().left - from[0], e.clientY - on().top - from[1]];
  const mark = svg("rect", { class: "flow-target", width: m.wide, height: m.high });
  const last = { col: flowLast(name, "col"), row: flowLast(name, "row") }, ended = new AbortController();
  let to = null;
  const follow = (at) => {
    if (at.pointerId !== e.pointerId || (arrange.drag && arrange.drag !== name)) return; // one at a time
    if (!arrange.drag) {
      if (Math.hypot(at.clientX - e.clientX, at.clientY - e.clientY) < 5) return;
      arrange.drag = name;
      // Over the others: they go before it, since a box that is moved in the page is let go.
      node.before(...[...node.parentNode.children].filter((other) => other !== node));
      node.classList.add("held");
      root.insertBefore(mark, node.parentNode);
    }
    const seen = parts.map.getBoundingClientRect();
    if (at.clientX > seen.right - FLOW_EDGE) parts.map.scrollLeft += FLOW_EDGE;
    else if (at.clientX < seen.left + FLOW_EDGE) parts.map.scrollLeft -= FLOW_EDGE;
    const x = at.clientX - on().left - held[0], y = at.clientY - on().top - held[1];
    node.setAttribute("transform", `translate(${x} ${y})`);
    const near = (count, place, where) => Array.from({ length: count + 1 }, (_, i) => i).reduce((best, i) => (Math.abs(place(i) - where) < Math.abs(place(best) - where) ? i : best), 0);
    to = { col: near(last.col, m.x, x), row: near(last.row, m.y, y) };
    // Its own cell may lie between two whole ones, and is then as near as any.
    const away = (c) => Math.hypot(m.x(c.col) - x, m.y(c.row) - y);
    if (away(cell) <= away(to) || !flowMayStand(name, to)) to = null;
    const shown = to || cell;
    mark.setAttribute("transform", `translate(${m.x(shown.col)} ${m.y(shown.row)})`);
  };
  const letGo = (at, stands) => {
    if (at.pointerId !== e.pointerId) return;
    ended.abort();
    if (arrange.drag !== name) return;
    arrange.drag = null;
    if (board.arrange !== arrange) return;
    if (stands && to) Object.assign(cell, to);
    flowMap();
    parts.said.textContent = flowCellSaid(name);
  };
  node.setPointerCapture(e.pointerId);
  node.addEventListener("pointermove", follow, { signal: ended.signal });
  node.addEventListener("pointerup", (at) => letGo(at, true), { signal: ended.signal });
  node.addEventListener("pointercancel", (at) => letGo(at, false), { signal: ended.signal });
}

// Only the boxes that moved are said: one that lay over another before is not this save's.
function flowSave() {
  const { left, top } = board.arrange, moved = flowMovedBoxes();
  if (!moved.length) return flowArranged();
  const said = Object.fromEntries(moved.map((c) => [c.name, [(c.col + left) * LAYER, (c.row + top) * LANE]]));
  return flowSend("PUT", board.parts.save, { [board.view === "place" ? "place_positions" : "positions"]: said });
}

async function flowAsCertified() {
  const { certified } = board.parts;
  if (!(await ask(tr("Positions saved since are dropped, for everybody."), { title: tr("Draw this flow as it was certified?") }))) return certified.focus();
  return flowSend("DELETE", certified);
}

// Drawn from the answer. One that is refused leaves the boxes where they were put.
async function flowSend(method, pressed, body) {
  const { arrange, parts } = board;
  if (!arrange || arrange.sent || arrange.drag) return;
  arrange.sent = true;
  parts.map.setAttribute("aria-busy", "true");
  flowActed();
  let look = null, failed = null;
  try {
    look = await api(method, flowPath(board.look.name, "layout"), body);
  } catch (error) {
    failed = error;
  }
  arrange.sent = false;
  parts.map.removeAttribute("aria-busy");
  if (board.arrange !== arrange) return;
  if (look) return flowArranged(look);
  flowSay(failed.message, true);
  pressed.focus();
}

window.addEventListener("beforeunload", (e) => {
  if (flowMovedBoxes().length) e.preventDefault();
});

// -- the eight buckets: what stood where at their ends, and the time control

// Made once: what it holds keeps the focus while the table under it changes.
function flowWeeksHead() {
  const { parts } = board, button = (cls, onclick) => el("button", { type: "button", class: "secondary small", onclick }, el("span", { class: cls }));
  parts.units = el(
    "fieldset",
    { class: "modes" },
    el("legend", { class: "sr-only" }, tr("Show the past by")),
    ...Object.entries(FLOW_UNITS).map(([unit, { label }]) => el("label", {}, el("input", { type: "radio", name: "flow-unit", value: unit, checked: board.unit === unit, onchange: () => flowTurn({ unit }) }), label)),
  );
  parts.title = el("h3", {});
  parts.time = [button("flow-all", () => (flowStop(), flowShow(null))), button("flow-play", flowPlay)];
  parts.table = el("div", {});
  parts.weeks.replaceChildren(el("div", { class: "flow-bar-top" }, parts.title, parts.units, ...parts.time), parts.table);
}

function flowWeeks() {
  const { weeks: box, table, title, units, time } = board.parts, past = flowPastAt(), figures = flowRead(board.view, board.whole);
  title.textContent = FLOW_UNITS[board.unit].title;
  units.hidden = Boolean(figures.without);
  for (const button of time) button.hidden = !past?.moments;
  box.querySelector(".flow-all").textContent = board.days ? flowSpan(board.whole) : tr("Last 30 days");
  box.querySelector(".flow-play").textContent = board.playing ? tr("Stop") : FLOW_UNITS[board.unit].play;
  if (figures.without) return table.replaceChildren(el("p", {}, tr`This flow has no past to show: ${figures.without}`));
  if (past?.error) return table.replaceChildren(el("p", { class: "error" }, past.error.message), flowAgain(() => flowPast()));
  if (!past) return table.replaceChildren(el("p", { class: "muted" }, tr("Loading…")));
  if (board.parts.tabled !== past || !table.querySelector("table")) flowWeeksTable(box, table, past);
  for (const cell of box.querySelectorAll("[data-week]")) {
    const here = Number(cell.dataset.week) === board.week;
    cell.classList.toggle("at", here);
    if (cell.tagName === "BUTTON") cell.setAttribute("aria-pressed", String(here));
  }
}

function flowWeeksTable(box, table, past) {
  board.parts.tabled = past;
  box.dataset.shown = board.view;
  box.dataset.unit = board.unit;
  const most = Math.max(1, ...past.moments.flatMap((m) => Object.values(m.stock).map((f) => f.value || 0)));
  const depth = (f) => (f.value === null ? "held" : f.value === 0 ? "none" : `heat-${Math.ceil((5 * f.value) / most)}`);
  table.replaceChildren(
    el(
      "div",
      { class: "scroll" },
      el(
        "table",
        {},
        el(
          "thead",
          {},
          el("tr", {}, el("td", {}), ...past.moments.map((m, i) => el("th", { scope: "col" }, el("button", { type: "button", class: "link", "data-week": i, title: flowSpan(m), onclick: () => (flowStop(), flowShow(i)) }, flowBucketName(m))))),
        ),
        el(
          "tbody",
          {},
          ...flowNames().map((name) =>
            el(
              "tr",
              {},
              el("th", { scope: "row", "data-row": name, title: flowNameOf(name) }, flowNameOf(name)),
              // A cell is a shortcut with the mouse: the bucket's own button and the place reach the same.
              ...past.moments.map((m, i) => el("td", { class: depth(m.stock[name]), "data-week": i, onclick: () => (flowStop(), flowPick(name), flowShow(i)) }, flowFigure(m.stock[name]))),
            ),
          ),
        ),
      ),
    ),
  );
  flowMarks();
}

// One bucket everywhere, or the whole window again: asked when it is picked, and kept.
async function flowShow(week) {
  if (week === board.week) return true;
  const visit = board.open, turn = (board.turn = (board.turn || 0) + 1), window = flowWindow(week);
  board.parts.map.setAttribute("aria-busy", "true");
  flowActed();
  try {
    await flowShown(board.view, window);
  } catch (error) {
    if (visit === board.open && turn === board.turn) flowSay(error.message, true);
    return false;
  } finally {
    board.parts.map?.removeAttribute("aria-busy");
  }
  if (visit !== board.open || turn !== board.turn) return false;
  board.week = week;
  flowDraw();
  return true;
}

function flowStop() {
  if (!board.playing) return;
  clearTimeout(board.playing.timer);
  board.playing = null;
  const play = board.parts.weeks?.querySelector(".flow-play");
  if (play) play.textContent = FLOW_UNITS[board.unit].play;
}

// Steps through the buckets and stops at the last; one that cannot be read stops it too.
async function flowPlay() {
  if (board.playing) return flowStop();
  const playing = (board.playing = { timer: 0 });
  const step = async (week) => {
    const shown = board.week === week || (await flowShow(week));
    if (board.playing !== playing) return;
    if (!shown || week === FLOW_BUCKETS - 1 || currentView !== "flows") return flowStop();
    playing.timer = setTimeout(step, FLOW_PLAY, week + 1);
  };
  flowWeeks();
  await step(board.week === null || board.week === FLOW_BUCKETS - 1 ? 0 : board.week);
}

// -- the picked place

function flowPicked() {
  const box = board.parts.picked, name = board.picked, figures = flowNow(), stages = flowStagesOf(name);
  const pair = (label, value) => el("div", {}, el("dt", {}, label), el("dd", {}, value));
  const amount = (figure) => (figure.below ? [flowFigure(figure), el("span", { class: "of" }, flowCounted())] : [flowFigure(figure)]);
  const list = el("dl", {}, pair(tr("Standing"), flowFigure(figures.stock[name])));
  if (flowOwn(figures.inflow, name)) list.append(pair(tr("Entered"), flowFigure(figures.inflow[name])), pair(tr("Left"), flowFigure(figures.outflow[name])));
  for (const [measure, by] of Object.entries(figures.measures)) {
    const [text, of = null] = amount(by.amount[name]);
    list.append(el("div", {}, el("dt", {}, flowMeasureName(measure)), el("dd", {}, text, of)));
  }
  const late = flowLate(name, figures).map((one) =>
    el("p", { class: "flow-lateness" }, one.share.value ? el("span", { class: "sign" }, svg("svg", { width: 16, height: 16, viewBox: "0 0 32 32", "aria-hidden": "true" }, pictogram("warning--alt", { class: "flow-pictogram late" }))) : null, `${flowNameOf(one.stage)}: `, one.judged.value === 0 ? tr("none was judged") : flowLateText(one)),
  );
  const inside = el("div", {});
  box.replaceChildren(el("h3", {}, flowNameOf(name)), list, ...late, inside);
  if (board.view === "place" && stages.length > 1) flowInside(inside, stages);
}

// The stages gathered in the picked place, with their own figures: a second read of the window.
async function flowInside(box, stages) {
  const visit = board.open, window = flowWindow(), name = board.picked;
  const still = () => visit === board.open && box.isConnected && name === board.picked;
  if (!flowRead("stage", window)) box.replaceChildren(el("p", { class: "muted" }, tr("Loading…")));
  let figures;
  try {
    figures = flowRead("stage", window) || (await flowFigures("stage", window));
  } catch (error) {
    if (still()) box.replaceChildren(el("h4", {}, tr("The stages in it")), el("p", { class: "error" }, error.message), flowAgain(() => flowInside(box, stages)));
    return;
  }
  if (!still()) return;
  const heads = [tr("Stage"), tr("Standing"), ...(figures.without ? [] : [tr("Entered"), tr("Left")])];
  const moves = figures.transitions.filter((t) => stages.includes(t.from) && stages.includes(t.to) && flowMoved(t));
  box.replaceChildren(
    el("h4", {}, tr("The stages in it")),
    el(
      "table",
      {},
      el("thead", {}, el("tr", {}, ...heads.map((h) => el("th", { scope: "col" }, h)))),
      el(
        "tbody",
        {},
        ...stages.map((stage) =>
          el("tr", {}, el("th", { scope: "row" }, flowNameOf(stage)), ...[figures.stock, ...(figures.without ? [] : [figures.inflow, figures.outflow])].map((by) => el("td", { class: "num" }, flowFigure(by[stage])))),
        ),
      ),
    ),
    ...moves.map((t) => {
      const way = `${flowNameOf(t.from)} → ${flowNameOf(t.to)}`, count = flowFigure(t.objects);
      return el("p", { class: "muted" }, t.median_days.value === null ? `${way}: ${count}` : tr`${way}: ${count}, median ${flowDays(t.median_days.value)}`);
    }),
  );
}

// #flows, #flows/<name>, #flows/<name>/<place or stage>
page("flows", {
  needs: "read",
  open: openFlows,
  stale() {
    flowStop();
    flowMotion.move([]);
    board.open++;
    flowUndated();
    Object.assign(board, { arrange: null, listed: null, key: null, look: null, past: {}, parts: {}, next: null, days: null, unit: "weeks" });
    board.asked.clear();
    flowArranging();
    $("flows-nav").replaceChildren();
    $("flows-body").replaceChildren();
    flowSay("");
  },
});
