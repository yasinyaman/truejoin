"use strict";
// Each test runs alone (page reloaded per test) and reports CSP violations with its result.
const violations = [];
document.addEventListener("securitypolicyviolation", (e) => {
  violations.push({ directive: e.effectiveDirective, blocked: e.blockedURI, sample: (e.sample || "").slice(0, 60) });
});
const stage = () => document.getElementById("stage");
const SVG = "http://www.w3.org/2000/svg";

// A layered flow graph: `stages` columns, `per` nodes each, every node feeding 2 of the next column.
function flow(stages, per) {
  const nodes = [], edges = [];
  for (let s = 0; s < stages; s++) for (let i = 0; i < per; i++) nodes.push({ id: `n${s}_${i}`, s, i });
  for (let s = 0; s + 1 < stages; s++)
    for (let i = 0; i < per; i++)
      for (const j of [i, (i + 1) % per]) edges.push({ id: `e${s}_${i}_${j}`, from: `n${s}_${i}`, to: `n${s + 1}_${j}` });
  return { nodes, edges };
}

// Fixed positions for the token tests: layout is not what they measure.
function placed(g, stages, per) {
  const pos = {};
  for (const n of g.nodes) pos[n.id] = { x: 60 + (n.s * 1080) / (stages - 1), y: 30 + (n.i * 740) / Math.max(1, per - 1) };
  return pos;
}

function frames(step, ms) {
  return new Promise((done) => {
    const times = [];
    let last = performance.now();
    const start = last;
    const tick = (now) => {
      times.push(now - last);
      last = now;
      step(now - start);
      if (now - start < ms) requestAnimationFrame(tick);
      else {
        times.shift();
        times.sort((a, b) => a - b);
        const mean = times.reduce((a, b) => a + b, 0) / times.length;
        done({ frames: times.length, mean_ms: +mean.toFixed(2), p95_ms: +times[Math.floor(times.length * 0.95)].toFixed(2), fps: +(1000 / mean).toFixed(1) });
      }
    };
    requestAnimationFrame(tick);
  });
}

const tests = {
  async cytoscape({ stages = 10, per = 30 }) {
    const { default: cytoscape } = await import("/v/cytoscape.mjs");
    const g = flow(stages, per);
    const el = document.createElement("div");
    stage().append(el);
    const t0 = performance.now();
    const cy = cytoscape({
      container: el,
      elements: [
        ...g.nodes.map((n) => ({ data: { id: n.id } })),
        ...g.edges.map((e) => ({ data: { id: e.id, source: e.from, target: e.to } })),
      ],
      style: [{ selector: "node", style: { width: 8, height: 8 } }, { selector: "edge", style: { width: 1 } }],
      layout: { name: "breadthfirst", directed: true },
    });
    await new Promise((r) => cy.ready(r));
    return { nodes: g.nodes.length, edges: g.edges.length, ms: +(performance.now() - t0).toFixed(1), canvases: el.querySelectorAll("canvas").length };
  },

  async elk({ stages = 10, per = 30 }) {
    const g = flow(stages, per);
    const elk = new ELK();
    const t0 = performance.now();
    const out = await elk.layout({
      id: "root",
      layoutOptions: { "elk.algorithm": "layered", "elk.direction": "RIGHT" },
      children: g.nodes.map((n) => ({ id: n.id, width: 120, height: 40 })),
      edges: g.edges.map((e) => ({ id: e.id, sources: [e.from], targets: [e.to] })),
    });
    return { nodes: g.nodes.length, edges: g.edges.length, ms: +(performance.now() - t0).toFixed(1), placed: out.children.filter((c) => Number.isFinite(c.x)).length, width: Math.round(out.width) };
  },

  // The reshape case: lay out, add one node, lay out again; how many old nodes moved
  // (after taking out a shift common to all of them)? Plain, and with ELK told the old positions.
  async elk_reshape({ stages = 6, per = 8, interactive = false }) {
    const elk = new ELK();
    const opts = { "elk.algorithm": "layered", "elk.direction": "RIGHT" };
    if (interactive) Object.assign(opts, {
      "elk.interactive": "true",
      "elk.layered.cycleBreaking.strategy": "INTERACTIVE",
      "elk.layered.layering.strategy": "INTERACTIVE",
      "elk.layered.crossingMinimization.strategy": "INTERACTIVE",
      "elk.layered.crossingMinimization.semiInteractive": "true",
    });
    const lay = async (g, known = {}) => {
      const out = await elk.layout({
        id: "root",
        layoutOptions: opts,
        children: g.nodes.map((n) => ({ id: n.id, width: 120, height: 40, ...(known[n.id] || {}) })),
        edges: g.edges.map((e) => ({ id: e.id, sources: [e.from], targets: [e.to] })),
      });
      return Object.fromEntries(out.children.map((c) => [c.id, { x: c.x, y: c.y }]));
    };
    const before = flow(stages, per);
    const a = await lay(before);
    const after = { nodes: [...before.nodes, { id: "new" }], edges: [...before.edges, { id: "ea", from: "n1_0", to: "new" }, { id: "eb", from: "new", to: "n3_0" }] };
    const t0 = performance.now();
    const b = await lay(after, interactive ? a : {});
    const ids = Object.keys(a);
    const median = (v) => v.slice().sort((p, q) => p - q)[Math.floor(v.length / 2)];
    const dx = median(ids.map((id) => b[id].x - a[id].x)), dy = median(ids.map((id) => b[id].y - a[id].y));
    const moved = ids.filter((id) => Math.abs(b[id].x - a[id].x - dx) > 1 || Math.abs(b[id].y - a[id].y - dy) > 1).length;
    return { old_nodes: ids.length, moved, common_shift: [Math.round(dx), Math.round(dy)], ms: +(performance.now() - t0).toFixed(1) };
  },

  // The same graphs layout_proto.py lays out, given to ELK; crossings counted the same way.
  async elk_cross() {
    const graphs = await (await fetch("/graphs.json")).json();
    const elk = new ELK();
    const out = [];
    for (const g of graphs) {
      const t0 = performance.now();
      const laid = await elk.layout({
        id: "root",
        layoutOptions: { "elk.algorithm": "layered", "elk.direction": "RIGHT" },
        children: g.nodes.map((id) => ({ id, width: 120, height: 40 })),
        edges: g.edges.map(([a, b], i) => ({ id: `e${i}`, sources: [a], targets: [b] })),
      });
      const ms = performance.now() - t0;
      const at = Object.fromEntries(laid.children.map((c) => [c.id, c]));
      const xs = [...new Set(laid.children.map((c) => Math.round(c.x)))].sort((p, q) => p - q);
      const rank = (c) => xs.indexOf(Math.round(c.x));
      const gaps = {};
      let skipped = 0;
      for (const [a, b] of g.edges) {
        if (rank(at[b]) - rank(at[a]) !== 1) { skipped++; continue; }
        (gaps[rank(at[a])] ||= []).push([at[a].y, at[b].y]);
      }
      let crossings = 0;
      for (const pairs of Object.values(gaps))
        for (let i = 0; i < pairs.length; i++)
          for (let j = i + 1; j < pairs.length; j++)
            if ((pairs[i][0] - pairs[j][0]) * (pairs[i][1] - pairs[j][1]) < 0) crossings++;
      out.push({ nodes: g.nodes.length, edges: g.edges.length, elk: crossings, not_adjacent: skipped, ms: +ms.toFixed(1) });
    }
    return out;
  },

  async dagre({ stages = 10, per = 30 }) {
    const dagre = await import("/v/dagre.mjs");
    const lib = dagre.default || dagre;
    const g = flow(stages, per);
    const graph = new lib.graphlib.Graph();
    graph.setGraph({ rankdir: "LR" });
    graph.setDefaultEdgeLabel(() => ({}));
    for (const n of g.nodes) graph.setNode(n.id, { width: 120, height: 40 });
    for (const e of g.edges) graph.setEdge(e.from, e.to);
    const t0 = performance.now();
    lib.layout(graph);
    return { nodes: g.nodes.length, edges: g.edges.length, ms: +(performance.now() - t0).toFixed(1), placed: graph.nodes().filter((n) => Number.isFinite(graph.node(n).x)).length };
  },

  async echarts({ tooltip = true }) {
    const echarts = await import("/v/echarts.mjs");
    const el = document.createElement("div");
    stage().append(el);
    const chart = echarts.init(el, null, { renderer: "canvas", width: 1200, height: 800 });
    const g = flow(5, 6);
    chart.setOption({
      animation: false,
      tooltip: tooltip ? { trigger: "item", ...(tooltip === "rich" ? { renderMode: "richText" } : {}) } : undefined,
      series: [{ type: "sankey", data: g.nodes.map((n) => ({ name: n.id })), links: g.edges.map((e) => ({ source: e.from, target: e.to, value: 1 })) }],
    });
    if (tooltip) chart.dispatchAction({ type: "showTip", seriesIndex: 0, dataIndex: 0 });
    await new Promise((r) => setTimeout(r, 300));
    return { rendered: el.querySelectorAll("canvas").length, tooltip_nodes: el.querySelectorAll("div div").length };
  },

  async d3_shapes() {
    // d3-shape path generation only (no DOM styling): the part a hand-drawn SVG would borrow.
    const line = d3.linkHorizontal()({ source: [0, 0], target: [100, 50] });
    return { path: line.slice(0, 24), version: d3.version };
  },

  async tokens_svg({ n = 1000 }) {
    const stages = 8, per = 12;
    const g = flow(stages, per), pos = placed(g, stages, per);
    const root = document.createElementNS(SVG, "svg");
    root.setAttribute("viewBox", "0 0 1200 800");
    for (const e of g.edges) {
      const l = document.createElementNS(SVG, "line");
      l.setAttribute("class", "edge");
      l.setAttribute("x1", pos[e.from].x); l.setAttribute("y1", pos[e.from].y);
      l.setAttribute("x2", pos[e.to].x); l.setAttribute("y2", pos[e.to].y);
      root.append(l);
    }
    const toks = [];
    for (let i = 0; i < n; i++) {
      const c = document.createElementNS(SVG, "circle");
      c.setAttribute("class", "tok"); c.setAttribute("r", "3");
      root.append(c);
      toks.push({ c, e: g.edges[i % g.edges.length], phase: (i * 0.37) % 1 });
    }
    stage().append(root);
    const r = await frames((t) => {
      for (const k of toks) {
        const a = pos[k.e.from], b = pos[k.e.to], p = (k.phase + t / 4000) % 1;
        k.c.setAttribute("cx", a.x + (b.x - a.x) * p);
        k.c.setAttribute("cy", a.y + (b.y - a.y) * p);
      }
    }, 3000);
    return { tokens: n, edges: g.edges.length, ...r };
  },

  async tokens_canvas({ n = 1000 }) {
    const stages = 8, per = 12;
    const g = flow(stages, per), pos = placed(g, stages, per);
    const canvas = document.createElement("canvas");
    canvas.width = 1200; canvas.height = 800;
    stage().append(canvas);
    const ctx = canvas.getContext("2d");
    const toks = Array.from({ length: n }, (_, i) => ({ e: g.edges[i % g.edges.length], phase: (i * 0.37) % 1 }));
    const r = await frames((t) => {
      ctx.clearRect(0, 0, 1200, 800);
      ctx.strokeStyle = "#8d8d8d"; ctx.lineWidth = 1; ctx.beginPath();
      for (const e of g.edges) { ctx.moveTo(pos[e.from].x, pos[e.from].y); ctx.lineTo(pos[e.to].x, pos[e.to].y); }
      ctx.stroke();
      ctx.fillStyle = "#0f62fe"; ctx.beginPath();
      for (const k of toks) {
        const a = pos[k.e.from], b = pos[k.e.to], p = (k.phase + t / 4000) % 1;
        const x = a.x + (b.x - a.x) * p, y = a.y + (b.y - a.y) * p;
        ctx.moveTo(x + 3, y); ctx.arc(x, y, 3, 0, 6.283);
      }
      ctx.fill();
    }, 3000);
    return { tokens: n, edges: g.edges.length, ...r };
  },

  // A stream read with the console's own way of signing in (a header), and with EventSource (no header).
  async stream() {
    const out = { fetch_events: 0, fetch_status: 0, eventsource: "" };
    const response = await fetch("/stream", { headers: { "X-API-Key": "k", Accept: "text/event-stream" } });
    out.fetch_status = response.status;
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;
      for (let cut; (cut = buffer.indexOf("\n\n")) >= 0; buffer = buffer.slice(cut + 2)) out.fetch_events++;
    }
    out.eventsource = await new Promise((r) => {
      const es = new EventSource("/stream");
      es.onmessage = es.onopen = () => { es.close(); r("opened"); };
      es.onerror = () => { es.close(); r("refused (no header can be sent)"); };
    });
    return out;
  },

  async frame() {
    const f = document.createElement("iframe");
    f.src = "http://127.0.0.1:8812/";
    stage().append(f);
    await new Promise((r) => setTimeout(r, 500));
    let loaded = false;
    try { loaded = !!f.contentWindow && f.contentWindow.length >= 0 && f.contentDocument === null; } catch { loaded = true; }
    return { note: "see violations: a frame-src violation means the frame was blocked", cross_origin_window: loaded };
  },
};

window.run = async (name, args = {}) => {
  try {
    const result = await tests[name](args);
    await new Promise((r) => setTimeout(r, 100));
    return { test: name, args, result, violations };
  } catch (e) {
    return { test: name, args, error: String(e).slice(0, 200), violations };
  }
};
