"""Trial for A1.2: do the figures worked out by hand come out of the definition alone?

The reference queries of the two worlds were written by hand, one world at a time, and
are not shaped alike. This builds every query from the flow definition by one set of
rules, runs it on the world in DuckDB, and compares each figure with `expected.yaml`.
It is a trial, not the generator: DuckDB's dialect only, moments written into the text,
conditions wrapped rather than checked. Run from the repository's root:

    .venv/bin/python docs/plans/flows/spike/measures/trial.py

The rules it tries (ANALIZ 5.3 and 5.4):
  1. An object counts when its own conditions hold; a document carries the followed object
     only when every object on the route counts.
  2. A dated stage (milestones, chain) is entered once, at the first moment any counting
     document gives; a log stage is entered at every row that says so.
  3. A dated entry is dropped when a stage further on was entered at or before it: dates
     only move an object forward. Log entries are never dropped.
  4. What is left, in order of time, is the object's way: it leaves a stage when it enters
     the next.
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import sqlglot

sys.path.insert(0, str(Path.cwd()))

from bench.discovery.worlds import DuckDbSpeaking  # noqa: E402
from tests.flows.support import FIXTURES, WORLDS  # noqa: E402
from truejoin.adapters.outbound.flows.flow_files import read_flow  # noqa: E402
from truejoin.domain.flows.flow import Flow  # noqa: E402

import yaml  # noqa: E402


def q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


class Builder:
    def __init__(self, flow: Flow) -> None:
        self.flow = flow
        self.followed = flow.objects[flow.follows]

    def expr(self, text: str) -> str:
        return sqlglot.transpile(text, read=self.flow.dialect, write="duckdb")[0]

    def counting(self, name: str, alias: str) -> str:
        """An object's table, cut down to the rows that count."""
        o = self.flow.objects[name]
        where = " AND ".join(f"({self.expr(c.expr)})" for c in o.counts) or "TRUE"
        return f"(SELECT * FROM {q(o.table)} WHERE {where}) AS {alias}"

    def route(self, start: str, path: list[str], first: str) -> tuple[str, str]:
        """Joins from `start` (already aliased `first`) to the followed object; its alias."""
        joins, at, alias = [], start, first
        for i, link_name in enumerate(path):
            link = self.flow.links[link_name]
            forward = at == link.from_
            nxt = link.to if forward else link.from_
            new = f"r{i}"
            a, b = (alias, new) if forward else (new, alias)  # a: the link's from, b: its to
            if link.through is not None:
                t = f"t{i}"
                on_a = " AND ".join(f"{t}.{q(c)} = {a}.{q(k)}" for c, k in link.through.from_.items())
                on_b = " AND ".join(f"{t}.{q(c)} = {b}.{q(k)}" for c, k in link.through.to.items())
                first_on, second_on = (on_a, on_b) if forward else (on_b, on_a)
                joins.append(f"JOIN {q(link.through.table)} AS {t} ON {first_on}")
                joins.append(f"JOIN {self.counting(nxt, new)} ON {second_on}")
            else:
                on = " AND ".join(f"{a}.{q(c)} = {b}.{q(k)}" for c, k in link.match.items())
                joins.append(f"JOIN {self.counting(nxt, new)} ON {on}")
            at, alias = nxt, new
        return " ".join(joins), alias

    def reaching(self, name: str, select: str, extra: str = "") -> list[str]:
        """One SELECT a route: `select` over the object as `x`, with the followed key as id."""
        key = q(self.followed.key)
        if name == self.flow.follows:
            return [f"SELECT x.{key} AS id, {select} FROM {self.counting(name, 'x')} {extra}"]
        out = []
        for path in self.flow.objects[name].via:
            joins, last = self.route(name, list(path), "x")
            out.append(f"SELECT {last}.{key} AS id, {select} FROM {self.counting(name, 'x')} {extra} {joins}")
        return out

    def visits(self) -> str:
        dated, logged = [], []
        for position, stage in enumerate(self.flow.stages, 1):
            if stage.kind in ("milestones", "chain"):
                moment = f"CAST(x.{q(stage.at)} AS TIMESTAMP) AS moment"
                union = " UNION ALL ".join(self.reaching(stage.object, moment))
                dated.append(
                    f"SELECT id, {position} AS step, '{stage.id}' AS stage, MIN(moment) AS moment "
                    f"FROM ({union}) AS e WHERE moment IS NOT NULL GROUP BY id"
                )
            elif stage.kind == "history":
                log = self.flow.logs[stage.log]
                o = self.flow.objects[stage.object]
                where = " AND ".join(
                    [f"l.{q(log.new)} = '{stage.becomes}'"] + [f"({self.expr(c.expr)})" for c in log.counts]
                )
                on = " AND ".join(f"l.{q(c)} = x.{q(k)}" for c, k in log.match.items())
                extra = f"JOIN (SELECT * FROM {q(log.table)} AS l WHERE {where}) AS l ON {on}"
                moment = f"CAST(l.{q(log.at)} AS TIMESTAMP) AS moment"
                union = " UNION ".join(self.reaching(stage.object, moment, extra))
                logged.append(f"SELECT id, {position} AS step, '{stage.id}' AS stage, moment FROM ({union}) AS e")
                _ = o
        parts = []
        if dated:
            parts.append(
                "firsts AS (" + " UNION ALL ".join(dated) + "), "
                "kept AS (SELECT f.* FROM firsts f WHERE NOT EXISTS ("
                "SELECT 1 FROM firsts g WHERE g.id = f.id AND g.step > f.step AND g.moment <= f.moment))"
            )
        entries = ["SELECT * FROM kept"] if dated else []
        entries += logged
        parts.append("entries AS (" + " UNION ALL ".join(entries) + ")")
        parts.append(
            "visits AS (SELECT id, stage, moment AS entered, "
            "LEAD(moment) OVER (PARTITION BY id ORDER BY moment, step) AS left_at, "
            "LEAD(stage) OVER (PARTITION BY id ORDER BY moment, step) AS next_stage FROM entries)"
        )
        return "WITH " + ", ".join(parts)

    def per_object(self, name: str, select: str) -> str:
        """`select` (an aggregate over the object as x) for each followed object."""
        union = " UNION ALL ".join(self.reaching(name, f"{select} AS v"))
        return union


def two(value: Any) -> Decimal | None:
    """A figure to two places; None when there was nothing to work it out from."""
    return None if value is None else Decimal(str(value)).quantize(Decimal("0.01"))


def figures(flow: Flow, db: DuckDbSpeaking, expected: dict[str, Any]) -> dict[str, Any]:
    b = Builder(flow)
    run = lambda sql: db._connection.execute(sql).fetchall()  # noqa: E731
    out: dict[str, Any] = {}
    if all(s.kind == "snapshots" for s in flow.stages):
        out["snapshots.counted"] = run(f"SELECT COUNT(*) FROM {b.counting(flow.follows, 'x')}")[0][0]
        out["snapshots.stock"] = {
            s.id: run(f"SELECT COUNT(*) FROM {b.counting(flow.follows, 'x')} WHERE {b.expr(s.where)}")[0][0]
            for s in flow.stages
        }
        return out
    v = b.visits()
    stages = [s.id for s in flow.stages]
    by_stage = lambda rows: {s: dict(rows).get(s, 0) for s in stages}  # noqa: E731
    for name, at in expected["moments"].items():
        out[f"counted.{name}"] = run(f"{v} SELECT COUNT(DISTINCT id) FROM visits WHERE entered < '{at}'")[0][0]
        out[f"stock.{name}"] = by_stage(run(
            f"{v} SELECT stage, COUNT(*) FROM visits WHERE entered < '{at}' "
            f"AND (left_at IS NULL OR left_at >= '{at}') GROUP BY stage"))
    for name, w in expected["windows"].items():
        out[f"inflow.{name}"] = by_stage(run(
            f"{v} SELECT stage, COUNT(*) FROM visits WHERE entered >= '{w['from']}' AND entered < '{w['to']}' GROUP BY stage"))
        out[f"outflow.{name}"] = by_stage(run(
            f"{v} SELECT stage, COUNT(*) FROM visits WHERE left_at >= '{w['from']}' AND left_at < '{w['to']}' GROUP BY stage"))
        out[f"transitions.{name}"] = dict(run(
            f"{v} SELECT stage || ' > ' || next_stage, COUNT(*) FROM visits "
            f"WHERE left_at >= '{w['from']}' AND left_at < '{w['to']}' GROUP BY stage, next_stage"))
    for name, measure in flow.measures.items():
        amounts = b.per_object(measure.object, f"x.{q(measure.expr)}")
        at = expected["moments"]["as_of"]
        rows = run(
            f"{v} SELECT s.stage, COALESCE(SUM(a.v), 0) FROM visits s "
            f"LEFT JOIN (SELECT id, SUM(v) AS v FROM ({amounts}) AS u GROUP BY id) AS a ON a.id = s.id "
            f"WHERE s.entered < '{at}' AND (s.left_at IS NULL OR s.left_at >= '{at}') GROUP BY s.stage")
        out[f"{name}.as_of"] = {s: Decimal(str(dict(rows).get(s, 0))).quantize(Decimal("0.01")) for s in stages}
    for move in expected.get("median_days", {}):
        a, z = move.split(" > ")
        days = run(
            f"{v} SELECT MEDIAN(EPOCH(left_at - entered) / 86400) FROM visits "
            f"WHERE stage = '{a}' AND next_stage = '{z}'")[0][0]
        out[f"median_days.{move}"] = two(days)
    for late in flow.late:
        after = b.per_object(late.after.object, f"CAST(x.{q(late.after.column)} AS TIMESTAMP)")
        share = run(
            f"{v} SELECT AVG(CASE WHEN s.entered > a.v THEN 1.0 ELSE 0.0 END) FROM visits s "
            f"JOIN (SELECT id, MIN(v) AS v FROM ({after}) AS u GROUP BY id) AS a ON a.id = s.id "
            f"WHERE s.stage = '{late.stage}'")[0][0]
        out[f"late.{late.stage}"] = two(share)
    return out


def said(expected: dict[str, Any], flow: Flow) -> dict[str, Any]:
    """The same figures, as expected.yaml writes them."""
    money = lambda x: Decimal(str(x)).quantize(Decimal("0.01"))  # noqa: E731
    if all(s.kind == "snapshots" for s in flow.stages):
        s = expected["snapshots"]
        return {"snapshots.counted": s["counted"]["gives"], "snapshots.stock": s["stock"]["gives"]}
    out: dict[str, Any] = {}
    for name in expected["moments"]:
        out[f"counted.{name}"] = expected["counted"]["gives"][name]
        out[f"stock.{name}"] = expected["stock"]["gives"][name]
    for name in expected["windows"]:
        out[f"inflow.{name}"] = expected["inflow"]["gives"][name]
        out[f"outflow.{name}"] = expected["outflow"]["gives"][name]
        out[f"transitions.{name}"] = expected["transitions"]["gives"][name]
    for name in flow.measures:
        out[f"{name}.as_of"] = {k: money(x) for k, x in expected[name]["gives"]["as_of"].items()}
    for move, what in expected.get("median_days", {}).items():
        out[f"median_days.{move}"] = money(what["gives"])
    for stage, what in expected.get("late", {}).items():
        out[f"late.{stage}"] = money(what["gives"])
    return out


def main() -> int:
    wrong = 0
    for world in WORLDS:
        folder = FIXTURES / world
        expected = yaml.safe_load((folder / "expected.yaml").read_text(encoding="utf-8"))
        db = DuckDbSpeaking(expected["dialect"])
        for file in ("schema.sql", "data.sql"):
            for tree in sqlglot.parse((folder / file).read_text(encoding="utf-8"), dialect=expected["dialect"]):
                if tree is not None:
                    db._run(tree.sql(dialect=expected["dialect"]))
        for path in sorted((folder / "flows").glob("*.yaml")):
            flow = read_flow(path.read_text(encoding="utf-8"), str(path))
            got, want = figures(flow, db, expected), said(expected, flow)
            assert got.keys() == want.keys(), (sorted(got), sorted(want))
            same = [k for k in want if got[k] == want[k]]
            print(f"{world} / {flow.name}: {len(same)} of {len(want)} figures as worked out by hand")
            for k in want:
                if got[k] != want[k]:
                    wrong += 1
                    print(f"  DIFFERS {k}\n    by hand:   {want[k]}\n    generated: {got[k]}")
    print("every figure came out of the definition" if not wrong else f"{wrong} figure(s) differ")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
