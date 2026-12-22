"""A plain layered layout (longest-path layers, barycentre ordering) to set beside ELK.

Writes graphs.json (the same graphs the browser trial gives ELK) and prints, per graph,
the number of edge crossings of this layout. Edges join neighbouring layers only, so a
crossing is an inversion between two edges of one layer gap.
"""
from __future__ import annotations
import json, random, sys, time

def graph(seed: int, layers: int, per: int, extra: float):
    r = random.Random(seed)
    nodes = [[f"n{l}_{i}" for i in range(r.randint(max(1, per - 2), per + 2))] for l in range(layers)]
    edges = set()
    for l in range(layers - 1):
        for b in nodes[l + 1]:
            edges.add((r.choice(nodes[l]), b))          # every node is reached
        for a in nodes[l]:
            if not any(e[0] == a for e in edges):
                edges.add((a, r.choice(nodes[l + 1])))  # and leads somewhere
        for a in nodes[l]:
            for b in nodes[l + 1]:
                if r.random() < extra:
                    edges.add((a, b))
    flat = [n for layer in nodes for n in layer]
    r.shuffle(flat)                                      # the order given carries no hint
    es = sorted(edges); r.shuffle(es)
    return {"nodes": flat, "edges": es}

def layers_of(g):
    preds = {n: [] for n in g["nodes"]}
    for a, b in g["edges"]:
        preds[b].append(a)
    depth: dict[str, int] = {}
    def d(n):
        if n not in depth:
            depth[n] = 1 + max((d(p) for p in preds[n]), default=-1)
        return depth[n]
    out: dict[int, list[str]] = {}
    for n in g["nodes"]:
        out.setdefault(d(n), []).append(n)
    return [out[k] for k in sorted(out)]

def crossings(order, edges):
    pos = {n: (l, i) for l, layer in enumerate(order) for i, n in enumerate(layer)}
    total = 0
    by_gap: dict[int, list[tuple[int, int]]] = {}
    for a, b in edges:
        by_gap.setdefault(pos[a][0], []).append((pos[a][1], pos[b][1]))
    for pairs in by_gap.values():
        for i in range(len(pairs)):
            for j in range(i + 1, len(pairs)):
                (a1, b1), (a2, b2) = pairs[i], pairs[j]
                if (a1 - a2) * (b1 - b2) < 0:
                    total += 1
    return total

def barycentre(g, sweeps=8):
    order = layers_of(g)
    up = {n: [] for n in g["nodes"]}; down = {n: [] for n in g["nodes"]}
    for a, b in g["edges"]:
        down[a].append(b); up[b].append(a)
    best, best_c = [list(l) for l in order], crossings(order, g["edges"])
    for s in range(sweeps):
        rng = range(1, len(order)) if s % 2 == 0 else range(len(order) - 2, -1, -1)
        for l in rng:
            ref = order[l - 1] if s % 2 == 0 else order[l + 1]
            at = {n: i for i, n in enumerate(ref)}
            near = up if s % 2 == 0 else down
            key = {n: (sum(at[m] for m in near[n]) / len(near[n]) if near[n] else i) for i, n in enumerate(order[l])}
            order[l] = sorted(order[l], key=lambda n: key[n])
        c = crossings(order, g["edges"])
        if c < best_c:
            best, best_c = [list(l) for l in order], c
    return best, best_c

if __name__ == "__main__":
    specs = [(1, 6, 4, 0.15), (2, 8, 6, 0.15), (3, 8, 6, 0.30), (4, 10, 8, 0.15), (5, 12, 10, 0.10), (6, 7, 5, 0.25)]
    graphs = [graph(*s) for s in specs]
    json.dump(graphs, open(sys.argv[1], "w"))
    for s, g in zip(specs, graphs):
        t = time.perf_counter()
        order, c = barycentre(g)
        ms = (time.perf_counter() - t) * 1000
        print(json.dumps({"seed": s[0], "nodes": len(g["nodes"]), "edges": len(g["edges"]), "unordered": crossings(layers_of(g), g["edges"]), "barycentre": c, "ms": round(ms, 1)}))
