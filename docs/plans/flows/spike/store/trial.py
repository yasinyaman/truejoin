"""Trial for A1.4: where a flow's stages are drawn, whether they stay, and whether a
database is known again by what the flow reads.

`hand.yaml` beside this file was worked out by hand and committed before this ran. The
moves come from the product's compiler on the two worlds (DuckDB); what a flow reads comes
from the compiler's `touched`, and the fingerprint is the dashboards' own. The layout here
is a trial, not the product's. From the repository's root:

    .venv/bin/python docs/plans/flows/spike/store/trial.py
"""

from __future__ import annotations

import asyncio
import random
import sys
import time
from pathlib import Path
from typing import Any

import sqlglot
import yaml
from sqlglot import exp

sys.path.insert(0, str(Path.cwd()))

from tests.flows.support import BindingDuckDb, ask, load_world  # noqa: E402
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler  # noqa: E402
from truejoin.domain.dashboards.fingerprint import fingerprint_of  # noqa: E402
from truejoin.domain.dashboards.table_profile import kind_of  # noqa: E402

HAND = yaml.safe_load((Path(__file__).parent / "hand.yaml").read_text(encoding="utf-8"))
WIDE, HIGH = 240, 120
Positions = dict[str, list[float]]
Moves = list[tuple[str, str]]


# -- the layout ---------------------------------------------------------------------------
def forward_and_back(stages: list[str], moves: Moves) -> tuple[Moves, Moves]:
    at = {stage: i for i, stage in enumerate(stages)}
    known = [(a, b) for a, b in moves if a in at and b in at and a != b]
    return [m for m in known if at[m[0]] < at[m[1]]], [m for m in known if at[m[0]] > at[m[1]]]


def fresh(stages: list[str], moves: Moves) -> Positions:
    forward, _ = forward_and_back(stages, moves)
    layer: dict[str, int] = {}
    for i, stage in enumerate(stages):
        sources = [a for a, b in forward if b == stage]
        layer[stage] = 1 + max(layer[a] for a in sources) if sources else (layer[stages[i - 1]] + 1 if i else 0)
    lane: dict[str, int] = {}
    for depth in sorted(set(layer.values())):
        here = [s for s in stages if layer[s] == depth]

        def pull(stage: str) -> float:
            sources = [lane[a] for a, b in forward if b == stage and a in lane]
            return sum(sources) / len(sources) if sources else 0.0

        for n, stage in enumerate(sorted(here, key=lambda s: (pull(s), stages.index(s)))):
            lane[stage] = n
    return {s: [layer[s] * WIDE, lane[s] * HIGH] for s in stages}


def place(positions: Positions, stages: list[str], moves: Moves) -> Positions:
    """The positions there are, and one for every stage that has none. Nothing placed moves."""
    out = {s: list(p) for s, p in positions.items()}
    forward, _ = forward_and_back(stages, moves)
    for i, stage in enumerate(stages):
        if stage in out:
            continue
        sources = [out[a] for a, b in forward if b == stage and a in out]
        if not sources:
            before = [out[s] for s in reversed(stages[:i]) if s in out][:1]
            sources = before
        x = max(p[0] for p in sources) + WIDE if sources else 0
        targets = [out[b] for a, b in forward if a == stage and b in out]
        if targets and sources and x >= min(p[0] for p in targets):
            x = (max(p[0] for p in sources) + min(p[0] for p in targets)) / 2
        near = [p[1] for p in sources + targets]
        want = sum(near) / len(near) if near else 0
        # A lane is taken by any stage nearer than a layer's width: two boxes there would overlap.
        taken = {p[1] for p in out.values() if abs(p[0] - x) < WIDE}
        free = [n * HIGH for n in range(len(taken) + 1) if n * HIGH not in taken]
        out[stage] = [x, min(free, key=lambda y: (abs(y - want), y))]
    return out


def moved(before: Positions, after: Positions) -> int:
    return sum(after[s] != p for s, p in before.items())


def shared(positions: Positions) -> int:
    """Pairs of stages on one lane nearer than a layer's width: their boxes would overlap."""
    places = list(positions.values())
    return sum(
        p[1] == q[1] and abs(p[0] - q[0]) < WIDE for i, p in enumerate(places) for q in places[i + 1:]
    )


def leftward(positions: Positions, stages: list[str], moves: Moves) -> int:
    forward, _ = forward_and_back(stages, moves)
    return sum(positions[b][0] <= positions[a][0] for a, b in forward if a in positions and b in positions)


def crossing(positions: Positions, moves: Moves) -> int:
    def side(p: list[float], q: list[float], r: list[float]) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    lines = [(positions[a], positions[b], {a, b}) for a, b in set(moves) if a in positions and b in positions and a != b]
    total = 0
    for i, (p, q, ends) in enumerate(lines):
        for r, s, others in lines[i + 1:]:
            if ends & others:
                continue
            if side(p, q, r) * side(p, q, s) < 0 and side(r, s, p) * side(r, s, q) < 0:
                total += 1
    return total


# -- the worlds -----------------------------------------------------------------------------
def every_move(world: str, flow_name: str) -> tuple[list[str], Moves, Any]:
    w = load_world(world)
    db = BindingDuckDb(w.dialect)
    for statement in w.statements:
        db._run(statement)
    flow = w.flows[flow_name]
    query = SqlglotFlowCompiler().compile(flow).query("transitions")
    seen = asyncio.run(ask(db, query, **{"from": "1900-01-01", "to": "2999-01-01"}))
    return [s.id for s in flow.stages], [tuple(name.split(" > ")) for name in seen], w


class Report:
    def __init__(self) -> None:
        self.met = self.missed = 0

    def check(self, what: str, got: Any, want: Any) -> None:
        ok = got == want
        self.met += ok
        self.missed += not ok
        print(f"  {'as by hand ' if ok else 'NOT MET    '} {what}: {got}" + ("" if ok else f"   (by hand: {want})"))

    def holds(self, what: str, ok: bool, shown: Any) -> None:
        self.met += ok
        self.missed += not ok
        print(f"  {'holds      ' if ok else 'NOT MET    '} {what}: {shown}")


def whole(positions: Positions) -> dict[str, list[int]]:
    return {s: [int(x) if x == int(x) else x, int(y)] for s, (x, y) in positions.items()}


def layouts(r: Report) -> dict[str, tuple[list[str], Moves]]:
    print("1. Where the stages go")
    kept = {}
    for world, name in (("tedarik", "supply-chain"), ("musteri", "lead-to-payment")):
        stages, moves, _ = every_move(world, name)
        kept[name] = (stages, moves)
        positions = fresh(stages, moves)
        r.check(f"{name} positions", whole(positions), HAND[name]["positions"])
        r.check(f"{name} moves that go back", [list(m) for m in forward_and_back(stages, moves)[1]], HAND[name]["back"])
        r.holds(f"{name}: no two stages overlap", shared(positions) == 0, shared(positions))
        r.holds(f"{name}: every forward move goes right", leftward(positions, stages, moves) == 0, leftward(positions, stages, moves))
        print(f"              moves that cross: {crossing(positions, moves)}")
    return kept


def staying(r: Report, kept: dict[str, tuple[list[str], Moves]]) -> None:
    print("2. They stay where they are")
    hand = HAND["stays"]

    def grown(stages: list[str], moves: Moves, later: list[str]) -> tuple[Positions, Positions]:
        first = [s for s in stages if s not in later]
        before = fresh(first, [m for m in moves if m[0] in first and m[1] in first])
        after = before
        for n in range(len(later)):
            now = [s for s in stages if s in first or s in later[: n + 1]]
            after = place(after, now, [m for m in moves if m[0] in now and m[1] in now])
        return before, after

    stages, moves = kept["supply-chain"]
    before, after = grown(stages, moves, ["returned"])
    r.check("a stage at the end: old stages moved", moved(before, after), hand["a_stage_at_the_end"]["moved"])
    r.check("  placed", whole({s: after[s] for s in ["returned"]}), hand["a_stage_at_the_end"]["placed"])
    r.holds("  as a fresh layout would", after == fresh(stages, moves), "the same")

    stages, moves = kept["lead-to-payment"]
    before, after = grown(stages, moves, ["cancelled", "lost"])
    r.check("two side stages: old stages moved", moved(before, after), hand["two_side_stages"]["moved"])
    r.check("  placed", whole({s: after[s] for s in ["cancelled", "lost"]}), hand["two_side_stages"]["placed"])
    r.holds("  as a fresh layout would", after == fresh(stages, moves), "the same")

    stages, moves = kept["supply-chain"]
    before = fresh(stages, moves)
    between = stages[:3] + ["inspected"] + stages[3:]
    more = moves + [("received", "inspected"), ("inspected", "stored")]
    after = place(before, between, more)
    r.check("a stage in between: old stages moved", moved(before, after), hand["a_stage_in_between"]["moved"])
    r.check("  placed", whole({"inspected": after["inspected"]}), hand["a_stage_in_between"]["placed"])
    r.check("  a fresh layout would move", moved(before, fresh(between, more)), hand["a_stage_in_between"]["a_fresh_layout_would_move"])
    r.holds("  no two stages overlap", shared(after) == 0, shared(after))
    r.holds("  every forward move goes right", leftward(after, between, more) == 0, leftward(after, between, more))


def known_again(r: Report) -> None:
    print("3. A database known again")
    w = load_world("tedarik")
    touched = SqlglotFlowCompiler().compile(w.flows["supply-chain"]).touched
    kinds: dict[str, dict[str, str]] = {}
    for statement in w.statements:
        tree = sqlglot.parse_one(statement, read=w.dialect)
        if isinstance(tree, exp.Create):
            kinds[tree.find(exp.Table).name] = {
                c.name: kind_of(c.args["kind"].sql(dialect=w.dialect)) for c in tree.find_all(exp.ColumnDef)
            }
    certified = fingerprint_of(touched, kinds)
    print(f"  the flow reads {sum(len(c) for c in touched.values())} columns of {len(touched)} tables")

    def changed(change: Any) -> str:
        now = {t: dict(c) for t, c in kinds.items()}
        now = change(now) or now
        return certified.against(fingerprint_of(touched, now))

    def upper(now: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
        return {t: {c.upper(): k for c, k in cols.items()} for t, cols in now.items()}

    def upper_tables(now: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
        return {t.upper(): {c.upper(): k for c, k in cols.items()} for t, cols in now.items()}

    hand = HAND["known_again"]
    cases = {
        "unchanged": lambda now: None,
        "a_column_it_does_not_read_added": lambda now: now["purchase_order"].update(note="text"),
        "a_table_it_does_not_read_added": lambda now: now.update(audit_log={"id": "integer"}),
        "a_column_it_does_not_read_changes_kind": lambda now: now["purchase_order"].update(partner_id="text"),
        "a_column_it_reads_changes_kind": lambda now: now["purchase_order"].update(amount_total="text"),
        "a_column_it_reads_is_gone": lambda now: now["purchase_order"].pop("date_planned") and None,
        "its_share_column_changes_kind": lambda now: now["stock_move"].update(product_uom_qty="text"),
        "names_in_upper_case": upper,
    }
    for name, change in cases.items():
        r.check(name.replace("_", " "), changed(change), hand[name])
    print(f"  not in hand.yaml, to see: table names in upper case too: {changed(upper_tables)}")


def made_up(r: Report) -> None:
    print("5. A made-up flow of 50 stages")
    rng = random.Random(7)
    stages = [f"s{i:02d}" for i in range(50)]
    moves: Moves = [(stages[rng.randrange(max(0, i - 3), i)], stages[i]) for i in range(1, 50)]
    moves += [(stages[a], stages[b]) for a, b in (sorted(rng.sample(range(50), 2)) for _ in range(15))]
    moves += [(stages[b], stages[a]) for a, b in (sorted(rng.sample(range(50), 2)) for _ in range(5))]
    started = time.perf_counter()
    afresh = fresh(stages, moves)
    took = (time.perf_counter() - started) * 1000
    r.holds("laid out afresh in under 50 ms", took < 50, f"{took:.2f} ms")
    r.holds("afresh: no two stages overlap", shared(afresh) == 0, shared(afresh))
    r.holds("afresh: every forward move goes right", leftward(afresh, stages, moves) == 0, leftward(afresh, stages, moves))
    built: Positions = {}
    ever_moved = ever_shared = 0
    for upto in range(5, 51, 5):
        now = stages[:upto]
        before = built
        built = place(built, now, [m for m in moves if m[0] in now and m[1] in now])
        ever_moved += moved(before, built)
        ever_shared += shared(built)
    r.holds("built up five at a time: old stages that ever moved", ever_moved == 0, ever_moved)
    r.holds("built up: two stages that overlap, ever", ever_shared == 0, ever_shared)
    print(f"  reported: moves that cross, afresh {crossing(afresh, moves)}, built up {crossing(built, moves)} (of {len(set(moves))} moves)")
    print(f"  reported: forward moves that point left after building up: {leftward(built, stages, moves)}")
    print(f"  reported: lanes used, afresh {int(max(p[1] for p in afresh.values()) / HIGH) + 1}, built up {int(max(p[1] for p in built.values()) / HIGH) + 1}")


def picture(name: str, stages: list[str], moves: Moves, positions: Positions) -> None:
    """The layout as this run worked it out, written as an SVG beside the evidence."""
    forward, back = forward_and_back(stages, moves)
    w, h, pad = 150, 44, 30
    width = max(p[0] for p in positions.values()) + w + 2 * pad
    height = max(p[1] for p in positions.values()) + h + 2 * pad + 60
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" font-family="sans-serif" font-size="14">',
           f'<rect width="{width}" height="{height}" fill="white"/>']

    def centre(stage: str) -> tuple[float, float]:
        return positions[stage][0] + pad + w / 2, positions[stage][1] + pad + 30 + h / 2

    for kind, lines in (("forward", forward), ("back", back)):
        for a, b in lines:
            (x1, y1), (x2, y2) = centre(a), centre(b)
            steps = abs(x2 - x1) / WIDE
            straight = kind == "forward" and (steps <= 1 or y1 != y2)
            bend = 0 if straight else (-1 if kind == "forward" else 1) * (30 + 12 * steps)
            dash = ' stroke-dasharray="6 4"' if kind == "back" else ""
            out.append(f'<path d="M {x1} {y1} Q {(x1 + x2) / 2} {(y1 + y2) / 2 + 2 * bend} {x2} {y2}" fill="none" stroke="#555"{dash}/>')
    for stage in stages:
        x, y = positions[stage][0] + pad, positions[stage][1] + pad + 30
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#f4f4f4" stroke="#161616"/>')
        out.append(f'<text x="{x + w / 2}" y="{y + h / 2 + 5}" text-anchor="middle">{stage}</text>')
    out.append("</svg>")
    target = Path(__file__).parent.parent.parent / "evidence" / f"store-layout-{name}.svg"
    target.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"  written: {target.relative_to(Path.cwd())}")


def main() -> int:
    r = Report()
    kept = layouts(r)
    for name, (stages, moves) in kept.items():
        picture(name, stages, moves, fresh(stages, moves))
    stages, moves = kept["supply-chain"]
    between = stages[:3] + ["inspected"] + stages[3:]
    more = moves + [("received", "inspected"), ("inspected", "stored")]
    picture("a-stage-in-between", between, more, place(fresh(stages, moves), between, more))
    staying(r, kept)
    known_again(r)
    made_up(r)
    print(f"{r.met} as worked out by hand or as required, {r.missed} not met")
    return 1 if r.missed else 0


if __name__ == "__main__":
    sys.exit(main())
