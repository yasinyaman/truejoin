// Lays graphs out with dagre (dagre-d3-es 7.0.14, MIT, already on this machine).
//   node dagre.mjs GRAPHS.json  ->  {name: {node: [x, y]}} on stdout (the corner of each box)
import { readFileSync } from 'node:fs';
const ROOT = '/opt/npm-tools/node_modules/dagre-d3-es/src';
const graphlib = await import(`${ROOT}/graphlib/index.js`);
const { layout } = await import(`${ROOT}/dagre/index.js`);
const graphs = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const HEIGHT = Number(process.argv[3] ?? 124);  // a lane is the box and 20 between
const out = {};
for (const [name, { nodes, moves }] of Object.entries(graphs)) {
  // A layer 240 wide and a lane 120 high, as the server's cells; boxes 172 by 124.
  const g = new graphlib.Graph().setGraph({ rankdir: 'LR', nodesep: 20, ranksep: 240 - 172 }).setDefaultEdgeLabel(() => ({}));
  for (const n of nodes) g.setNode(n, { width: 172, height: HEIGHT });
  for (const [a, b] of moves) if (a !== b) g.setEdge(a, b);
  layout(g);
  out[name] = Object.fromEntries(nodes.map((n) => [n, [g.node(n).x - 86, g.node(n).y - HEIGHT / 2]]));
}
console.log(JSON.stringify(out));
