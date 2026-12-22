"""Trial for the owner's four decisions on a flow's figures (2026-12-22).

  1. A document shared by several followed objects is divided among them.
  2. An amount has a moment: a document counts from its own date on.
  3. The median days and the late share take a window.
  4. A date must be there; where a record has none, it may come from a related record.

`hand.yaml` beside this file was worked out by hand and committed before this ran. This
builds each figure from the flow definitions (plus what the format does not hold yet: which
column of a line is its share, a measure on another object, a moment's fallbacks), runs it
on the worlds in DuckDB and compares. A trial, not the generator: DuckDB only, values in
the text. Run from the repository's root:

    .venv/bin/python docs/plans/flows/spike/decisions/trial.py

How a document is divided (decision 1): a step along a route gives each next record a
part of the record it leaves: the weight of the lines to it over the weight of all the
record's lines (a line weighs its share column, or 1). Parts multiply along the route and
add up over its lines. A line to a record that does not count takes its part to nobody.
A document that leaves by several routes is divided evenly among them first.
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import sqlglot
import yaml

sys.path.insert(0, str(Path.cwd()))
sys.path.insert(0, str(Path(__file__).parent.parent / "measures"))

from bench.discovery.worlds import DuckDbSpeaking  # noqa: E402
from tests.flows.support import FIXTURES  # noqa: E402
from trial import Builder, q  # noqa: E402  (the A1.2 trial: counting(), route(), visits())
from truejoin.adapters.outbound.flows.flow_files import read_flow  # noqa: E402
from truejoin.domain.flows.flow import Flow  # noqa: E402

HAND = yaml.safe_load((Path(__file__).parent / "hand.yaml").read_text(encoding="utf-8"))


def money(value: Any) -> str:
    return str(Decimal(str(value or 0)).quantize(Decimal("0.01")))


class World:
    def __init__(self, name: str, flow_file: str) -> None:
        folder = FIXTURES / name
        self.expected = yaml.safe_load((folder / "expected.yaml").read_text(encoding="utf-8"))
        self.db = DuckDbSpeaking(self.expected["dialect"])
        for file in ("schema.sql", "data.sql"):
            for tree in sqlglot.parse((folder / file).read_text(encoding="utf-8"), dialect=self.expected["dialect"]):
                if tree is not None:
                    self.db._run(tree.sql(dialect=self.expected["dialect"]))
        path = folder / "flows" / flow_file
        self.flow: Flow = read_flow(path.read_text(encoding="utf-8"), str(path))
        self.b = Builder(self.flow)

    def run(self, sql: str) -> list[tuple[Any, ...]]:
        return self.db._connection.execute(sql).fetchall()

    def change(self, sql: str) -> None:
        self.db._connection.execute(sql)

    # -- decision 1 -----------------------------------------------------------------------
    def step(self, link_name: str, at: str, weights: dict[str, str]) -> tuple[str, str]:
        """(a, b, part) for one step from the object `at` along a link; the object reached."""
        link = self.flow.links[link_name]
        forward = at == link.from_
        w = q(weights[link_name]) if link_name in weights else "1"
        if link.through is not None:
            (a_from, _), = link.through.from_.items()
            (a_to, _), = link.through.to.items()
            a, b = (a_from, a_to) if forward else (a_to, a_from)
            sql = (
                f"SELECT {q(a)} AS a, {q(b)} AS b, SUM({w}) / SUM(SUM({w})) OVER (PARTITION BY {q(a)}) AS part "
                f"FROM {q(link.through.table)} GROUP BY {q(a)}, {q(b)}"
            )
        else:
            (column, _), = link.match.items()
            rows = self.flow.objects[link.from_]
            if forward:  # the record itself names the one it goes to: all of it goes there
                sql = (
                    f"SELECT {q(rows.key)} AS a, {q(column)} AS b, 1.0 AS part "
                    f"FROM {q(rows.table)} WHERE {q(column)} IS NOT NULL"
                )
            else:  # the rows that name this record share it
                sql = (
                    f"SELECT {q(column)} AS a, {q(rows.key)} AS b, "
                    f"{w} * 1.0 / SUM({w}) OVER (PARTITION BY {q(column)}) AS part "
                    f"FROM {q(rows.table)} WHERE {q(column)} IS NOT NULL"
                )
        return sql, (link.to if forward else link.from_)

    def parts(self, name: str, weights: dict[str, str] | None) -> str:
        """(doc, id, part): how much of each document of `name` each followed object gets.

        `weights` None is today's reading: each followed object gets the whole document.
        """
        o, followed = self.flow.objects[name], self.b.followed
        routes, leaves = [], []
        for path in o.via:
            joins, at, last = [], name, f"x.{q(o.key)}"
            product = []
            for i, link_name in enumerate(path):
                sql, nxt = self.step(link_name, at, weights or {})
                joins.append(f"JOIN ({sql}) AS h{i} ON h{i}.a = {last}")
                joins.append(f"JOIN {self.b.counting(nxt, f'r{i}')} ON r{i}.{q(self.flow.objects[nxt].key)} = h{i}.b")
                product.append(f"h{i}.part")
                at, last = nxt, f"r{i}.{q(self.flow.objects[nxt].key)}"
            routes.append(
                f"SELECT x.{q(o.key)} AS doc, r{len(path) - 1}.{q(followed.key)} AS id, "
                f"{' * '.join(product)} AS part FROM {self.b.counting(name, 'x')} {' '.join(joins)}"
            )
            first, _ = self.step(path[0], name, {})
            leaves.append(f"SELECT DISTINCT a AS doc FROM ({first}) AS f")
        union = " UNION ALL ".join(routes)
        if weights is None:
            return f"SELECT DISTINCT doc, id, 1.0 AS part FROM ({union}) AS u"
        ways = " UNION ALL ".join(leaves)
        return (
            f"SELECT u.doc, u.id, SUM(u.part) / MAX(n.ways) AS part FROM ({union}) AS u "
            f"JOIN (SELECT doc, COUNT(*) AS ways FROM ({ways}) AS w GROUP BY doc) AS n ON n.doc = u.doc "
            f"GROUP BY u.doc, u.id"
        )

    def per_object(self, name: str, value: str, weights: dict[str, str] | None, label: str) -> dict[str, str]:
        o, f = self.flow.objects[name], self.b.followed
        rows = self.run(
            f"SELECT f.{q(label)}, SUM(p.part * {value}) FROM ({self.parts(name, weights)}) AS p "
            f"JOIN {q(o.table)} AS x ON x.{q(o.key)} = p.doc JOIN {q(f.table)} AS f ON f.{q(f.key)} = p.id "
            f"GROUP BY 1 ORDER BY 1"
        )
        return {str(k): money(v) for k, v in rows}

    # -- decisions 2 and 4 ----------------------------------------------------------------
    def related(self, name: str, other: str, column: str) -> str:
        """(doc, moment): the earliest `column` of the `other` records a document's routes pass."""
        o = self.flow.objects[name]
        if other == name:
            return f"SELECT x.{q(o.key)} AS doc, CAST(x.{q(column)} AS TIMESTAMP) AS moment FROM {self.b.counting(name, 'x')}"
        out = []
        for path in o.via:
            at, upto = name, []
            for link_name in path:
                link = self.flow.links[link_name]
                at = link.to if at == link.from_ else link.from_
                upto.append(link_name)
                if at == other:
                    joins, last = self.b.route(name, upto, "x")
                    out.append(
                        f"SELECT x.{q(o.key)} AS doc, MIN(CAST({last}.{q(column)} AS TIMESTAMP)) AS moment "
                        f"FROM {self.b.counting(name, 'x')} {joins} GROUP BY 1"
                    )
                    break
        return " UNION ALL ".join(out)

    def by_stage(
        self, name: str, value: str, weights: dict[str, str] | None, dates: list[tuple[str, str]] | None, at: str
    ) -> tuple[dict[str, str], int]:
        """The measure by the stage its followed object stands in at `at`; documents with no date."""
        o = self.flow.objects[name]
        dated = f"SELECT x.{q(o.key)} AS doc, CAST(NULL AS TIMESTAMP) AS moment FROM {self.b.counting(name, 'x')}"
        if dates:
            tries = " UNION ALL ".join(
                f"SELECT doc, moment, {i} AS turn FROM ({self.related(name, obj, col)}) AS t{i}"
                for i, (obj, col) in enumerate(dates)
            )
            dated = (
                f"SELECT x.{q(o.key)} AS doc, (SELECT t.moment FROM ({tries}) AS t WHERE t.doc = x.{q(o.key)} "
                f"AND t.moment IS NOT NULL ORDER BY t.turn LIMIT 1) AS moment FROM {self.b.counting(name, 'x')}"
            )
        when = f"d.moment < '{at}'" if dates else "TRUE"
        amounts = (
            f"SELECT p.id, SUM(p.part * {value}) AS v FROM ({self.parts(name, weights)}) AS p "
            f"JOIN {q(o.table)} AS x ON x.{q(o.key)} = p.doc JOIN ({dated}) AS d ON d.doc = p.doc "
            f"WHERE {when} GROUP BY p.id"
        )
        rows = self.run(
            f"{self.b.visits()} SELECT s.stage, SUM(a.v) FROM visits s JOIN ({amounts}) AS a ON a.id = s.id "
            f"WHERE s.entered < '{at}' AND (s.left_at IS NULL OR s.left_at >= '{at}') GROUP BY s.stage"
        )
        undated = self.run(
            f"SELECT COUNT(DISTINCT p.doc) FROM ({self.parts(name, weights)}) AS p JOIN ({dated}) AS d "
            f"ON d.doc = p.doc WHERE d.moment IS NULL"
        )[0][0] if dates else 0
        return {str(k): money(v) for k, v in rows if v}, undated

    # -- decision 3 -----------------------------------------------------------------------
    def days(self, move: str, window: dict[str, str]) -> str:
        a, z = move.split(" > ")
        return money(self.run(
            f"{self.b.visits()} SELECT MEDIAN(EPOCH(left_at - entered) / 86400) FROM visits "
            f"WHERE stage = '{a}' AND next_stage = '{z}' "
            f"AND left_at >= '{window['from']}' AND left_at < '{window['to']}'"
        )[0][0])

    def late(self, stage: str, dates: list[tuple[str, str]], window: dict[str, str] | None, keep_undated: bool
             ) -> tuple[str, int]:
        """The late share of a stage's entries; how many had no date to be held against."""
        tries = []
        for i, (obj, col) in enumerate(dates):
            union = " UNION ALL ".join(self.b.reaching(obj, f"CAST(x.{q(col)} AS TIMESTAMP) AS v"))
            tries.append(f"SELECT id, MIN(v) AS v, {i} AS turn FROM ({union}) AS u GROUP BY id")
        due = (
            f"(SELECT t.v FROM ({' UNION ALL '.join(tries)}) AS t WHERE t.id = s.id AND t.v IS NOT NULL "
            f"ORDER BY t.turn LIMIT 1)"
        )
        inside = f"AND s.entered >= '{window['from']}' AND s.entered < '{window['to']}'" if window else ""
        late = f"CASE WHEN e.entered > e.due THEN 1.0 ELSE 0.0 END"
        judged = late if keep_undated else f"CASE WHEN e.due IS NULL THEN NULL ELSE {late} END"
        share, undated = self.run(
            f"{self.b.visits()} SELECT AVG({judged}), COUNT(*) FILTER (WHERE e.due IS NULL) FROM "
            f"(SELECT s.entered, {due} AS due FROM visits s WHERE s.stage = '{stage}' {inside}) AS e"
        )[0]
        return money(share), undated


class Report:
    def __init__(self) -> None:
        self.met = self.missed = 0

    def check(self, what: str, got: Any, want: Any) -> None:
        ok = got == want
        self.met += ok
        self.missed += not ok
        print(f"  {'as by hand ' if ok else 'NOT MET    '} {what}: {got}" + ("" if ok else f"   (by hand: {want})"))


def total(figures: dict[str, str]) -> str:
    return money(sum(Decimal(v) for v in figures.values()))


def main() -> int:
    r = Report()
    lines = {"invoice_of_order": "amount", "order_of_quotation": "amount", "payment_of_invoice": "allocated_amount"}
    moves = {"material_of_production": "product_uom_qty"}

    print("1. Dividing a shared document")
    m = World("musteri", "lead-to-payment.yaml")
    t = World("tedarik", "supply-chain.yaml")
    for way, weights in (("whole", None), ("lines", {}), ("shares", lines)):
        got = m.per_object("invoice", "x.grand_total", weights, "name")
        r.check(f"billed, {way}", got, HAND["billed"][way])
        print(f"              adds up to {total(got)} of {HAND['billed']['documents']} billed")
    for way, weights in (("whole", None), ("lines", {}), ("shares", moves)):
        got = t.per_object("delivery", "1", weights, "name")
        r.check(f"deliveries, {way}", got, HAND["deliveries"][way])
        print(f"              adds up to {total(got)} of {HAND['deliveries']['reaching']} that reach an order")
    for way, weights in (("lines", {}), ("shares", lines)):
        r.check(f"billed, {way}: adds up to the documents", total(m.per_object("invoice", "x.grand_total", weights, "name")),
                HAND["billed"]["documents"])
    for way, weights in (("lines", {}), ("shares", moves)):
        r.check(f"deliveries, {way}: adds up to those that reach", total(t.per_object("delivery", "1", weights, "name")),
                HAND["deliveries"]["reaching"])
    two = World("tedarik", "supply-chain.yaml")
    two.change("UPDATE stock_picking SET production_id = 1 WHERE id = 25")
    got = two.per_object("delivery", "1", {}, "name")
    r.check("deliveries, lines, delivery 25 with two routes", got, HAND["deliveries"]["two_routes"])
    r.check("  and still adds up", total(got), HAND["deliveries"]["reaching"])

    gone = World("musteri", "lead-to-payment.yaml")
    gone.change("UPDATE \"tabSales Order\" SET docstatus = 0 WHERE name = 'SO-02'")
    got = gone.per_object("invoice", "x.grand_total", lines, "name")
    r.check("billed, shares, SO-02 a draft: its part is nobody's", got, HAND["part_to_nobody"]["shares"])
    r.check("  what is left adds up", total(got), HAND["part_to_nobody"]["assigned"])

    print("2. An amount at a moment")
    for name, at in m.expected["moments"].items():
        r.check(f"billed at {name}", m.by_stage("invoice", "x.grand_total", lines, [("invoice", "posting_date")], at)[0],
                HAND["billed_at"][name])
        r.check(f"billed, no moment, read at {name}", m.by_stage("invoice", "x.grand_total", lines, None, at)[0],
                HAND["billed_whenever"][name])
    for name in ("june_start", "as_of"):
        at = t.expected["moments"][name]
        r.check(f"deliveries at {name}", t.by_stage("delivery", "1", {}, [("delivery", "date_done")], at)[0],
                HAND["deliveries_at"][name])
        r.check(f"deliveries, no moment, read at {name}", t.by_stage("delivery", "1", {}, None, at)[0],
                HAND["deliveries_whenever"][name])

    print("3. A window for the days and the late share")
    for world, w in (("musteri", m), ("tedarik", t)):
        for move, by_window in HAND["days"][world].items():
            for name, want in by_window.items():
                r.check(f"{world}, days {move}, {name}", w.days(move, w.expected["windows"][name]), want)
        for late in w.flow.late:
            for name, want in HAND["late"][world][late.stage].items():
                got = w.late(late.stage, [(late.after.object, late.after.column)], w.expected["windows"][name], True)[0]
                r.check(f"{world}, late {late.stage}, {name}", got, want)

    print("4. A date that is not there")
    t2 = World("tedarik", "supply-chain.yaml")
    t2.change("UPDATE purchase_order SET date_planned = NULL WHERE name = 'P002'")
    r.check("P002 without a planned date, today", t2.late("received", [("order", "date_planned")], None, True)[0],
            HAND["no_planned_date"]["today"])
    share, undated = t2.late("received", [("order", "date_planned")], None, False)
    r.check("  left out", {"share": share, "undated": undated}, HAND["no_planned_date"]["left_out"])
    m2 = World("musteri", "lead-to-payment.yaml")
    m2.change("UPDATE \"tabSales Invoice\" SET due_date = NULL WHERE name = 'INV-01'")
    r.check("INV-01 without a due date, today", m2.late("paid", [("invoice", "due_date")], None, True)[0],
            HAND["no_due_date"]["today"])
    share, undated = m2.late("paid", [("invoice", "due_date")], None, False)
    r.check("  left out", {"share": share, "undated": undated}, HAND["no_due_date"]["left_out"])
    share, undated = m2.late("paid", [("invoice", "due_date"), ("order", "transaction_date")], None, False)
    r.check("  the order's date instead", {"share": share, "undated": undated}, HAND["no_due_date"]["from_the_order"])
    m3 = World("musteri", "lead-to-payment.yaml")
    m3.change("UPDATE \"tabSales Invoice\" SET posting_date = NULL WHERE name = 'INV-02'")
    for way, dates in (("left_out", [("invoice", "posting_date")]),
                       ("from_the_order", [("invoice", "posting_date"), ("order", "transaction_date")])):
        for name in ("june_start", "as_of"):
            got, undated = m3.by_stage("invoice", "x.grand_total", lines, dates, m3.expected["moments"][name])
            r.check(f"INV-02 without a posting date, {way}, {name}", got, HAND["no_posting_date"][way][name])
        r.check(f"  {way}: documents with no date", undated, HAND["no_posting_date"][way]["undated"])

    print(f"{r.met} figures as worked out by hand, {r.missed} not met")
    return 1 if r.missed else 0


if __name__ == "__main__":
    sys.exit(main())
