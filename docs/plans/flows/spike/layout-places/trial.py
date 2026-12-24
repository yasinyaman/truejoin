"""Layout on the two worlds: the server's, dagre's, and where places stand. Thresholds first.

Run from the checkout: ``PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/layout-places/trial.py OUT.json``
(``node`` and the ``dagre-d3-es`` already on this machine are used for dagre; nothing is installed).
The graphs are what the routes say: a flow's stages, places and positions, and every move seen
(``/metrics`` over a window that holds everything). Nothing in the package is changed.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import tempfile
from itertools import combinations
from pathlib import Path
from typing import Any

import yaml

from tests.flows.support import load_world
from tests.flows.test_routes import Site
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.domain.flows.layout import LANE, LAYER, laid_out

HERE = Path(__file__).parent
W, H = 172.0, 124.0
if "--fits" in sys.argv:  # added after the first run: a box that fits the server's lane (120)
    H = 100.0
PLACES = {
    "tedarik": {"vendor": ["requested", "approved"], "warehouse": ["received", "stored"], "factory": ["produced"], "customer": ["delivered"]},
    "musteri": {"lead": ["new", "open"], "offer": ["quoted"], "order": ["ordered"], "cash": ["invoiced", "paid"], "gone": ["lost", "cancelled"]},
}  # fmt: skip
Point = tuple[float, float]


def centre(at: Point) -> Point:
    return at[0] + W / 2, at[1] + H / 2


def _side(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def cross(a: Point, b: Point, c: Point, d: Point) -> bool:
    """Whether the segments a-b and c-d properly cross."""
    return _side(a, b, c) * _side(a, b, d) < 0 and _side(c, d, a) * _side(c, d, b) < 0


def through(a: Point, b: Point, box: Point) -> bool:
    """Whether the segment a-b goes through the box whose corner is ``box``."""
    x, y = box
    corners = [(x, y), (x + W, y), (x + W, y + H), (x, y + H)]
    return any(cross(a, b, corners[i], corners[(i + 1) % 4]) for i in range(4))


def counted(order: list[str], at: dict[str, Point], moves: list[tuple[str, str]]) -> dict[str, int]:
    drawn = [(a, b) for a, b in moves if a != b]
    crossings = sum(
        1
        for (a, b), (c, d) in combinations(drawn, 2)
        if len({a, b, c, d}) == 4
        and cross(centre(at[a]), centre(at[b]), centre(at[c]), centre(at[d]))
    )
    over = sum(
        1
        for a, b in drawn
        for n in order
        if n not in (a, b) and through(centre(at[a]), centre(at[b]), at[n])
    )
    overlaps = sum(
        1
        for m, n in combinations(order, 2)
        if abs(at[m][0] - at[n][0]) < W and abs(at[m][1] - at[n][1]) < H
    )
    backward = sum(1 for a, b in drawn if order.index(a) < order.index(b) and at[b][0] < at[a][0])
    return {
        "crossings": crossings,
        "through": over,
        "unreadable": crossings + over,
        "overlaps": overlaps,
        "forward drawn left": backward,
    }


def main() -> None:
    graphs: dict[str, Any] = {}
    for name in ("tedarik", "musteri"):
        world = load_world(name)
        flow_name = world.flow.name
        window = {"from": "2000-01-01 00:00:00", "to": world.expected["moments"]["as_of"]}
        with tempfile.TemporaryDirectory() as tmp:
            site = Site(Path(tmp), name, least=1)

            def get(path: str, site: Site = site, **params: str) -> Any:
                return site.client.get(
                    path, headers={"X-API-Key": "k-reader"}, params=params
                ).json()

            look = get(f"/flows/{flow_name}")
            stages = [s["id"] for s in look["definition"]["stages"]]
            moves = [
                (t["from"], t["to"])
                for t in get(f"/flows/{flow_name}/metrics", **window)["transitions"]
            ]
            graphs[f"{name}/stage"] = {"nodes": stages, "moves": moves, "server": look["positions"]}
            # The same flow with its stages in places, certified, and its moves by place.
            path = next(Path(f"tests/flows/fixtures/{name}/flows").glob(f"{flow_name}.yaml"))
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            place_of = {s: p for p, ss in PLACES[name].items() for s in ss}
            for stage in data["stages"]:
                if stage["id"] in place_of:
                    stage["place"] = place_of[stage["id"]]
            said = read_flow(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), path.name)
            asyncio.run(site.served.flows.certify(said, name, by="ayse"))
            look = get(f"/flows/{flow_name}")
            places = [p["name"] for p in look["places"]]
            by_place = get(f"/flows/{flow_name}/metrics", by="place", **window)
            place_moves = [(t["from"], t["to"]) for t in by_place["transitions"]]
            members = {p["name"]: p["stages"] for p in look["places"]}
            y1 = laid_out(places, place_moves)
            y2 = {
                p: [
                    sum(look["positions"][s][0] for s in ss) / len(ss),
                    sum(look["positions"][s][1] for s in ss) / len(ss),
                ]
                for p, ss in members.items()
            }
            graphs[f"{name}/place"] = {
                "nodes": places, "moves": place_moves, "Y1": {p: list(at) for p, at in y1.items()}, "Y2": y2,
                "stock": {k: v["value"] for k, v in by_place["stock"].items()},
                "objects": {f"{t['from']}>{t['to']}": t["objects"]["value"] for t in by_place["transitions"]},
                "days": {f"{t['from']}>{t['to']}": t["median_days"]["value"] for t in by_place["transitions"]},
            }  # fmt: skip
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
        json.dump(
            {k: {"nodes": v["nodes"], "moves": v["moves"]} for k, v in graphs.items()}, handle
        )
    ran = subprocess.run(
        ["node", str(HERE / "dagre.mjs"), handle.name, str(int(H))],
        capture_output=True,
        text=True,
        check=True,
    )
    dagre = json.loads(ran.stdout)
    print(
        f"cells {LAYER:.0f} x {LANE:.0f}, boxes {W:.0f} x {H:.0f}; a move is the straight line between two boxes' centres\n"
    )
    table: dict[str, dict[str, dict[str, int]]] = {}
    for key, graph in graphs.items():
        ways = {"dagre": dagre[key]}
        if key.endswith("/stage"):
            ways = {"server": graph["server"], **ways}
        else:
            ways = {
                "Y1 (laid_out over places)": graph["Y1"],
                "Y2 (mean of its stages)": graph["Y2"],
                **ways,
            }
        print(f"{key}: {len(graph['nodes'])} boxes, {len(graph['moves'])} moves")
        table[key] = {}
        for way, at in ways.items():
            got = counted(graph["nodes"], {n: tuple(p) for n, p in at.items()}, graph["moves"])
            table[key][way] = got
            graph[f"at {way}"] = at
            print(f"   {way:<28}" + "  ".join(f"{k} {v}" for k, v in got.items()))
    print("\nthresholds")
    s = {
        w: (table[f"{w}/stage"]["server"]["unreadable"], table[f"{w}/stage"]["dagre"]["unreadable"])
        for w in ("tedarik", "musteri")
    }
    better = any(d * 3 <= ours * 2 and (ours > 0) for ours, d in s.values())
    worse = any(d > ours for ours, d in s.values())
    goes = "YES" if better and not worse else "no, the server's layout stays"
    print(f"   L1 (dagre goes to the owner): {goes}   server against dagre: {s}")
    y1 = {w: table[f"{w}/place"]["Y1 (laid_out over places)"] for w in s}
    l2 = all(
        y1[w]["overlaps"] == 0
        and y1[w]["forward drawn left"] == 0
        and y1[w]["unreadable"] <= s[w][0]
        for w in s
    )
    print(
        f"   L2 (Y1: no overlap, nothing forward drawn left, no less readable than the stages): {'held' if l2 else 'NOT HELD'}"
    )
    l3 = all(
        y1[w]["unreadable"] <= table[f"{w}/place"]["Y2 (mean of its stages)"]["unreadable"]
        for w in s
    )
    print(f"   L3 (Y1 no less readable than Y2): {'held' if l3 else 'NOT HELD'}")
    Path(sys.argv[1]).write_text(json.dumps(graphs, indent=1, default=list), encoding="utf-8")


if __name__ == "__main__":
    main()
