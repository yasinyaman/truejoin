"use strict";
// How a certified flow is drawn: its places as boxes, the moves between them as ribbons, and
// the objects that moved as dots. Used by flows.js, which says what stands where; nothing is
// asked of the server here, and no figure is worked out but the mean of the eight weeks.
//
// The server's positions are read as cells (a layer is 240 wide, a lane 120 high) and turned
// into this drawing's own measure: a lane is as high as a box and the ribbons above it need,
// so boxes that share no cell never lie over each other, however many ribbons there are.
//
// A ribbon's way: straight to the next box of its lane; over what it skips as an arc; into
// another lane down (or up) and then along that lane; back underneath, dashed. Where a box is
// in the way it takes the free band between two lanes. Ribbons are drawn before the boxes, so
// that where nothing is free one goes behind a box and never over it.

const LAYER = 240, LANE = 120; // domain/flows/layout.py
const BOX = { wide: 132, gap: 74, margin: 14, tip: 9 };
const DOT = { across: 9, radius: 3.5, most: 1000, lanes: 4 };
//: How thick the thickest ribbon is, and the thinnest: one whose count is held back.
const THICK = { most: 40, least: 3 };
const NEAR = 1e-3;

// -- where the boxes stand --------------------------------------------------------------

// With what was taken away to start at nothing, in cells: how a cell is said to the server again.
function flowCells(names, positions) {
  const at = (name, i) => (Object.hasOwn(positions, name) ? positions[name] : [i * LAYER, 0]); // a place with no position: in its order
  const cells = names.map((name, i) => ({ name, col: at(name, i)[0] / LAYER, row: at(name, i)[1] / LANE }));
  const left = Math.min(...cells.map((c) => c.col)), top = Math.min(...cells.map((c) => c.row));
  return { cells: cells.map((c) => ({ ...c, col: c.col - left, row: c.row - top })), left, top };
}

// -- which way a move goes ----------------------------------------------------------------

// Each move with its way: `kind`, and for one that runs between two lanes the bands it takes
// (band k is above lane k; the last is under everything).
function flowWays(cells, moves) {
  const of = Object.fromEntries(cells.map((c) => [c.name, c]));
  const inRow = (row, from, to) => cells.some((c) => Math.abs(c.row - row) < 1 - NEAR && c.col > from + NEAR && c.col < to - NEAR);
  const inColumn = (col, from, to) => cells.some((c) => Math.abs(c.col - col) < 1 - NEAR && c.row > from + NEAR && c.row < to - NEAR);
  const above = (row) => Math.ceil(row - NEAR), under = (row) => Math.floor(row + NEAR) + 1;
  return moves.map((move) => {
    const a = of[move.from], b = of[move.to];
    const same = Math.abs(a.row - b.row) < NEAR, ahead = b.col > a.col + NEAR, down = b.row > a.row;
    const [high, low] = down ? [a.row, b.row] : [b.row, a.row];
    const way = { move, a, b };
    if (same && ahead) {
      if (!inRow(a.row, a.col, b.col)) return { ...way, kind: "straight" };
      if (a.row < NEAR) return { ...way, kind: "arc", start: "top", end: "top" };
      return { ...way, kind: "band", bands: [above(a.row)], start: "top", end: "top" };
    }
    if (same) return { ...way, kind: "band", bands: [under(a.row)], start: "bottom", end: "bottom" };
    const start = down ? "bottom" : "top";
    // Down or up its own column, then along the other lane to the box's side: a whole layer of it
    // at least, or the ribbon's words have no room.
    if (b.col > a.col + 1 - NEAR && !inColumn(a.col, high, low) && !inRow(b.row, a.col - 1, b.col)) return { ...way, kind: "along", start, end: "left" };
    // Back to a higher lane: underneath, where nothing stands under the box it comes to.
    if (!ahead && !down && !inColumn(b.col, b.row, under(a.row) - NEAR)) return { ...way, kind: "band", bands: [under(a.row)], start: "bottom", end: "bottom" };
    const last = down ? above(b.row) : under(b.row), first = down ? under(a.row) : above(a.row);
    const end = down ? "top" : "bottom";
    if (first === last || !inColumn(a.col, high, low)) return { ...way, kind: "band", bands: [last], start, end };
    // Past a column of boxes: between two columns, on the first side where nothing stands.
    const passes = (col) => !cells.some((c) => c !== a && c !== b && Math.abs(c.col - col) < 0.5 - NEAR && c.row > high - 1 + NEAR && c.row < low + 1 - NEAR);
    const side = [ahead ? b.col - 0.5 : b.col + 0.5, ahead ? a.col + 0.5 : a.col - 0.5, b.col + 0.5, b.col - 0.5].find(passes);
    return { ...way, kind: "band", bands: [first, last], start, end, side: side ?? b.col - 0.5 };
  });
}

// The ribbons of one band stand under each other where they would meet: a track each.
function flowTracks(ways) {
  const bands = {};
  for (const way of ways) {
    if (way.kind !== "band") continue;
    const { side } = way;
    const ends = way.bands.length > 1 ? [[way.a.col, side], [side, way.b.col]] : [[way.a.col, way.b.col]];
    way.runs = ends.map(([from, to], i) => ({ band: way.bands[i], from: Math.min(from, to), to: Math.max(from, to), high: way.move.thick + 22 }));
    for (const run of way.runs) (bands[run.band] ||= []).push(run);
  }
  const heights = {};
  for (const [band, runs] of Object.entries(bands)) {
    runs.sort((x, y) => x.to - x.from - (y.to - y.from) || x.from - y.from); // the shortest nearest the lane
    const tracks = [];
    for (const run of runs) {
      const free = tracks.find((t) => t.runs.every((other) => run.to < other.from - 0.2 || run.from > other.to + 0.2));
      const track = free || (tracks.push({ runs: [], high: 0 }), tracks.at(-1));
      track.runs.push(run);
      track.high = Math.max(track.high, run.high);
    }
    let y = 8;
    for (const track of tracks) {
      for (const run of track.runs) run.y = y + track.high - (run.high - 22) / 2 - 2; // its words above it
      y += track.high;
    }
    heights[band] = y + 8;
  }
  return heights;
}

// -- the measure ----------------------------------------------------------------------------

// `spare`: how many empty columns and rows there are room for past the last ones.
function flowMeasure(cells, ways, width, high, spare) {
  const heights = flowTracks(ways);
  const columns = Math.max(...cells.map((c) => c.col)) + 1 + spare;
  // The boxes spread over the width there is, and are never nearer than a ribbon's words need.
  const least = BOX.wide + BOX.gap, room = width - 2 * BOX.margin;
  const wide = Math.min(168, Math.max(BOX.wide, (room + BOX.gap) / columns - 110));
  const pitch = Math.min(320, Math.max(least, (room - wide) / Math.max(1, columns - 1)));
  const arcs = ways.filter((w) => w.kind === "arc");
  const rise = (way) => Math.min(250, 34 + 30 * (way.b.col - way.a.col - 1));
  const top = Math.max(16, ...arcs.map((way) => rise(way) + way.move.thick / 2 + 30), (heights[0] || 0) + 8);
  const rows = Math.max(...cells.map((c) => Math.ceil(c.row - NEAR))) + 1 + spare;
  const lanes = [top];
  for (let row = 1; row <= rows; row++) lanes.push(lanes[row - 1] + high + Math.max(28, heights[row] || 0));
  const y = (row) => {
    const whole = Math.min(rows - 1, Math.floor(row + NEAR));
    return lanes[whole] + (row - whole) * (lanes[whole + 1] - lanes[whole]);
  };
  const x = (col) => BOX.margin + col * pitch;
  const height = lanes[rows - 1] + high + Math.max(16, (heights[rows] || 0) + 4);
  return { x, y, wide, high, pitch, rise, width: BOX.margin * 2 + (columns - 1) * pitch + wide, height, bandTop: (band) => (band ? lanes[band - 1] + high : 0) };
}

// Where on a box each ribbon leaves or comes in: ribbons of one side stand apart.
function flowPorts(ways, m) {
  const sides = {};
  const add = (cell, side, way, end, other) => (sides[`${side} ${cell.name}`] ||= { cell, side, ports: [] }).ports.push({ way, end, other });
  for (const way of ways) {
    if (way.kind === "straight") {
      way.from = [m.x(way.a.col) + m.wide, m.y(way.a.row) + m.high / 2];
      add(way.b, "left", way, "to", way.a);
      continue;
    }
    add(way.a, way.start, way, "from", way.b);
    add(way.b, way.end, way, "to", way.a);
  }
  for (const { cell, side, ports } of Object.values(sides)) {
    const x = m.x(cell.col), y = m.y(cell.row);
    if (side !== "left") {
      // In the order of where they go to, and what comes back before what leaves.
      ports.sort((p, q) => p.other.col - q.other.col || (p.end === "to" ? 0 : 1) - (q.end === "to" ? 0 : 1));
      ports.forEach((p, i) => (p.way[p.end] = [x + (m.wide * (i + 1)) / (ports.length + 1), side === "top" ? y : y + m.high]));
      continue;
    }
    // Into the side: from above on top, the nearest first, so that none crosses another.
    const rank = (p) => (Math.abs(p.other.row - cell.row) < NEAR ? 0 : p.other.row < cell.row ? -1 : 1);
    ports.sort((p, q) => rank(p) - rank(q) || (rank(p) < 0 ? q.other.col - p.other.col : p.other.col - q.other.col));
    const tall = ports.map((p) => p.way.move.thick + 22);
    const all = tall.reduce((sum, t) => sum + t, 0), squeeze = Math.min(1, (m.high - 8) / all);
    const straight = ports.findIndex((p) => rank(p) === 0);
    const before = (n) => tall.slice(0, n).reduce((sum, t) => sum + t, 0) * squeeze + (tall[n] * squeeze) / 2;
    const centre = straight < 0 ? (all * squeeze) / 2 : before(straight);
    const lift = Math.min(m.high / 2 - 4, Math.max(centre, all * squeeze - m.high / 2 + 4));
    ports.forEach((p, i) => (p.way.to = [x, y + m.high / 2 - lift + before(i)]));
    if (straight >= 0) ports[straight].way.to[1] = y + m.high / 2;
  }
}

// -- the ribbons ----------------------------------------------------------------------------

// A way with its corners rounded.
function flowBent(points) {
  const parts = [`M${points[0]}`];
  for (let i = 1; i < points.length - 1; i++) {
    const [p, q, r] = [points[i - 1], points[i], points[i + 1]];
    const before = Math.hypot(q[0] - p[0], q[1] - p[1]), after = Math.hypot(r[0] - q[0], r[1] - q[1]);
    if (before < 1 || after < 1) continue;
    const round = Math.min(26, before / 2, after / 2);
    const on = (to, length) => [q[0] + ((to[0] - q[0]) * round) / length, q[1] + ((to[1] - q[1]) * round) / length];
    parts.push(`L${on(p, before)}`, `Q${q} ${on(r, after)}`);
  }
  return `${parts.join(" ")} L${points.at(-1)}`;
}

// The line a ribbon follows, up to its tip; the way the tip points; and where its words may stand.
function flowLine(way, m) {
  const [x1, y1] = way.from, [x2, y2] = way.to, tip = BOX.tip;
  if (way.kind === "straight") return { d: `M${x1},${y1} L${x2 - tip},${y2}`, points: "right", words: [[(x1 + x2 - tip) / 2, y1]] };
  if (way.kind === "arc") {
    const reach = (m.rise(way) * 4) / 3; // upright at both ends, so that the tip sits square on it
    return { d: `M${x1},${y1} C${x1},${y1 - reach} ${x2},${y2 - reach} ${x2},${y2 - tip}`, points: "down", words: [0.5, 0.42, 0.58, 0.34, 0.66].map((s) => flowOnArc(s, x1, x2, y1, reach)) };
  }
  if (way.kind === "along") {
    const run = [x1, x2].map((x, i) => (i ? x - tip : x + 30));
    return { d: flowBent([[x1, y1], [x1, y2], [x2 - tip, y2]]), points: "right", words: flowRun(run, y2) };
  }
  const level = way.runs.map((run) => m.bandTop(run.band) + run.y);
  const side = m.x(way.side) + m.wide / 2; // between two columns
  const last = way.end === "top" ? y2 - tip : y2 + tip;
  const points = way.runs.length > 1
    ? [[x1, y1], [x1, level[0]], [side, level[0]], [side, level[1]], [x2, level[1]], [x2, last]]
    : [[x1, y1], [x1, level[0]], [x2, level[0]], [x2, last]];
  const run = way.runs.length > 1 ? [side, x2] : [x1, x2];
  return { d: flowBent(points), points: way.end === "top" ? "down" : "up", words: flowRun(run.sort((a, b) => a - b), level.at(-1)) };
}

const flowRun = ([from, to], y) => [0.5, 0.35, 0.65, 0.22, 0.78, 0.12, 0.88].map((s) => [from + (to - from) * s, y]);

function flowOnArc(s, x1, x2, y, reach) {
  const t = 1 - s;
  return [(t ** 3 + 3 * t * t * s) * x1 + (3 * t * s * s + s ** 3) * x2, y - 3 * t * s * reach];
}

function flowTip([x, y], points, thick) {
  const half = thick / 2 + 3, tip = BOX.tip;
  if (points === "right") return `M${x - tip},${y - half} L${x},${y} L${x - tip},${y + half} z`;
  const from = points === "down" ? y - tip : y + tip;
  return `M${x - half},${from} L${x + half},${from} L${x},${y} z`;
}

// -- the words beside a ribbon --------------------------------------------------------------

const flowMeet = (p, q) => p[0] < q[2] && q[0] < p[2] && p[1] < q[3] && q[1] < p[3];

// Where the words of a ribbon stand: beside it, at the first of its places where they lie over
// nothing. `taken` is what is there already: the boxes, the ribbons, the words placed before.
function flowWordsAt(places, wide, thick, taken, own) {
  const others = taken.filter((t) => t.own !== own);
  let best = null;
  for (const [x, y] of places) {
    for (const base of [y - thick / 2 - 6, y + thick / 2 + 15]) {
      const box = [x - wide / 2, base - 11, x + wide / 2, base + 3];
      const over = others.filter((t) => flowMeet(box, t.box)).length;
      if (!best || over < best.over) best = { x, base, box, over };
      if (!over) return best;
    }
  }
  return best;
}

// -- the drawing ----------------------------------------------------------------------------

// `drawn`: names (in order), titles, positions (or `cells`, already read, with `spare`), boxHigh, box(name, g, measure) which
// fills a box, moves [{from, to, count, days, title, held, idle, back, objects}], still, and
// the words' own text (`count`, `days`) as the reader reads them. Gives the svg, its boxes by
// name, the measure they were put by, the dots to move, and how many objects a dot is.
function flowDrawing(drawn, width) {
  const objects = drawn.moves.map((move) => move.objects || 0);
  const step = Math.min(DOT.across, (THICK.most - THICK.least) / Math.max(1, drawn.most, ...objects));
  const moves = drawn.moves.map((move) => ({ ...move, thick: move.idle ? 1 : move.held ? THICK.least : THICK.least + step * move.objects }));
  const cells = drawn.cells || flowCells(drawn.names, drawn.positions).cells;
  const ways = flowWays(cells, moves);
  const m = flowMeasure(cells, ways, width, drawn.boxHigh, drawn.spare || 0);
  flowPorts(ways, m);

  const root = svg("svg", { class: "flow-map", width: m.width, height: m.height, viewBox: `0 0 ${m.width} ${m.height}`, role: "group", "aria-label": drawn.label });
  const [ribbons, dots, words, boxes] = [0, 1, 2, 3].map(() => svg("g"));
  root.append(ribbons, dots, words, boxes);

  const taken = cells.map((c) => ({ box: [m.x(c.col), m.y(c.row), m.x(c.col) + m.wide, m.y(c.row) + m.high] }));
  const lines = [];
  for (const way of ways) {
    const { move } = way, line = flowLine(way, m);
    const cls = move.idle ? "flow-idle" : `flow-ribbon${move.held ? " held" : ""}${move.back ? " back" : ""}`;
    const path = svg("path", { class: cls, d: line.d, "stroke-width": move.thick, "data-move": `${move.from} ${move.to}` }, svg("title", {}, move.title));
    ribbons.append(path);
    if (!move.idle) ribbons.append(svg("path", { class: "flow-tip", d: flowTip(way.to, line.points, move.thick) }));
    const sampled = flowSampled(path);
    for (const [x, y] of sampled.at) taken.push({ own: move, box: [x - move.thick / 2, y - move.thick / 2, x + move.thick / 2, y + move.thick / 2] });
    lines.push({ way, move, line, sampled });
  }
  for (const { way, move, line } of lines) {
    if (move.idle) continue;
    if (way.kind === "straight") {
      // Between two boxes there is room for a word above and one below, not for both in a line.
      const [x, y] = line.words[0];
      words.append(svg("text", { class: "flow-count", x, y: y - move.thick / 2 - 8, "text-anchor": "middle", "data-move": `${move.from} ${move.to}` }, move.count));
      if (move.days) words.append(svg("text", { class: "flow-days", x, y: y + move.thick / 2 + 18, "text-anchor": "middle" }, move.days));
      continue;
    }
    const wide = move.count.length * 9 + (move.days ? move.days.length * 6.4 + 8 : 0);
    const at = flowWordsAt(line.words, wide, move.thick, taken, move);
    taken.push({ box: at.box });
    words.append(svg("text", { class: "flow-count", x: at.x, y: at.base, "text-anchor": "middle", "data-move": `${move.from} ${move.to}` }, svg("tspan", {}, move.count), move.days ? svg("tspan", { class: "flow-days", dx: 6 }, move.days) : null));
  }

  const nodes = {};
  cells.forEach((cell) => {
    const g = svg("g", { class: "flow-place", tabindex: "0", role: "button", "data-place": cell.name, transform: `translate(${m.x(cell.col)} ${m.y(cell.row)})` });
    g.append(svg("rect", { class: "flow-box", width: m.wide, height: m.high }));
    drawn.box(cell.name, g, m);
    boxes.append(g);
    nodes[cell.name] = g;
  });

  const made = flowDots(lines.filter(({ move }) => move.objects > 0));
  dots.append(...made.dots.map((dot) => dot.node));
  for (const dot of made.dots) flowPut(dot, dot.phase);
  return { root, nodes, measure: m, dots: made.dots, per: made.per };
}

// Points along a ribbon with the way across it, once: a dot is then put by arithmetic alone.
function flowSampled(path) {
  const length = path.getTotalLength(), steps = Math.max(2, Math.min(80, Math.ceil(length / 8)));
  const at = Array.from({ length: steps + 1 }, (_, i) => path.getPointAtLength((length * i) / steps)).map((p) => [p.x, p.y]);
  const across = at.map((_, i) => {
    const p = at[Math.max(0, i - 1)], q = at[Math.min(steps, i + 1)], d = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1;
    return [-(q[1] - p[1]) / d, (q[0] - p[0]) / d];
  });
  return { length, at, across };
}

// A dot is one object while there is room: on every ribbon for its dots to stand apart, and in
// all for no more than DOT.most. Above that a dot stands for several, the same everywhere.
function flowDots(lines) {
  const all = lines.reduce((sum, { move }) => sum + move.objects, 0);
  const lanesOf = (move, dots) => Math.max(1, Math.min(dots, DOT.lanes, Math.floor((move.thick - THICK.least + 0.5) / DOT.across)));
  let per = Math.max(1, Math.ceil(all / DOT.most));
  for (const { move, sampled } of lines) {
    const room = lanesOf(move, Infinity) * Math.max(1, Math.floor(sampled.length / (DOT.radius * 2 + 1)));
    per = Math.max(per, Math.ceil(move.objects / room));
  }
  const nice = [1, 2, 5].flatMap((n) => [0, 1, 2, 3, 4, 5, 6, 7, 8].map((e) => n * 10 ** e)).sort((a, b) => a - b);
  per = nice.find((n) => n >= per) || per;
  const dots = lines.flatMap(({ move, sampled }) => {
    const count = Math.ceil(move.objects / per), lanes = lanesOf(move, count), each = Math.ceil(count / lanes);
    // A crossing takes a time that follows the median days: it is nobody's position.
    const seconds = Math.min(9, Math.max(2.6, (move.crossing || 0) / 3));
    return Array.from({ length: count }, (_, i) => ({
      node: svg("circle", { class: "flow-dot", r: DOT.radius }),
      sampled,
      off: ((i % lanes) - (lanes - 1) / 2) * DOT.across,
      phase: (Math.floor(i / lanes) + ((i % lanes) + 0.5) / lanes) / each,
      seconds,
    }));
  });
  return { dots, per };
}

function flowPut(dot, share) {
  const { at, across } = dot.sampled, along = (share % 1) * (at.length - 1), i = Math.floor(along), part = along - i;
  const p = at[i], q = at[i + 1] || p, n = across[i];
  dot.node.setAttribute("cx", (p[0] + (q[0] - p[0]) * part + n[0] * dot.off).toFixed(1));
  dot.node.setAttribute("cy", (p[1] + (q[1] - p[1]) * part + n[1] * dot.off).toFixed(1));
}

// The one thing here that moves by itself. Where the reader's system asks for less motion the
// dots stand where they were put, and it is asked again whenever that changes.
const flowMotion = {
  still: window.matchMedia("(prefers-reduced-motion: reduce)"),
  dots: [],
  frame: 0,
  move(dots) {
    flowMotion.dots = dots;
    cancelAnimationFrame(flowMotion.frame);
    if (dots.length && !flowMotion.still.matches) flowMotion.frame = requestAnimationFrame(flowMotion.step);
  },
  step(now) {
    // Out of sight (another screen, a new drawing) it ends; flows.js starts it again.
    if (!flowMotion.dots[0]?.node.getClientRects().length) return;
    for (const dot of flowMotion.dots) flowPut(dot, dot.phase + now / 1000 / dot.seconds);
    flowMotion.frame = requestAnimationFrame(flowMotion.step);
  },
};
flowMotion.still.addEventListener("change", () => flowMotion.move(flowMotion.dots));

// A pictogram of the vendored set (vendor/icons), by the name the server gives. A name that is
// not in it draws nothing.
function pictogram(name, attrs = {}) {
  if (!Object.hasOwn(PICTOGRAMS, name)) return null;
  return svg("g", { class: "flow-pictogram", ...attrs }, ...PICTOGRAMS[name].map(([tag, shape]) => svg(tag, shape)));
}
