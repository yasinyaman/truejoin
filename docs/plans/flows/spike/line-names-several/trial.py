"""How many records carry what one line names: the query of candidate U1, tried. Nothing is built.

Run from the checkout: ``PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/line-names-several/trial.py``.
THRESHOLDS.md was committed before this ran.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from sqlglot import exp

from tests.flows.adapters.test_equal_on_match import paying, rows_of, through
from tests.flows.adapters.test_flow_rules import reading
from tests.flows.adapters.test_same_day import Rows
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from tests.flows.support import load_world
from truejoin.adapters.outbound.sqlglot_flow import column_of, table_as
from truejoin.domain.flows.flow import Flow

PAYMENT = [{"id": 1, "amount": 900}]


def ends(flow: Flow) -> list[tuple[str, str, str, dict[str, str]]]:
    """(link, object, lines' table, {line column: object column}) where the columns are not its key."""
    found = []
    for name, link in flow.links.items():
        if link.through is None:
            continue
        for obj, columns in ((link.from_, link.through.from_), (link.to, link.through.to)):
            if list(columns.values()) != [flow.objects[obj].key]:
                found.append((name, obj, link.through.table, dict(columns)))
    return found


def most_named(flow: Flow, obj: str, lines: str, columns: dict[str, str]) -> str:
    """The most records of ``obj`` that carry a value some line names, as SQL of the flow's dialect."""
    theirs = [column_of(c, "r") for c in columns.values()]
    on = [column_of(line, "l").eq(column_of(own, "r")) for line, own in columns.items()]
    some_line = exp.select("1").from_(table_as(lines, "l")).where(*on)
    given = [exp.Is(this=c.copy(), expression=exp.Null()).not_() for c in theirs]
    counted = (
        exp.select(exp.alias_(exp.Count(this=exp.Star()), "n"))
        .from_(table_as(flow.objects[obj].table, "r"))
        .where(*given, exp.Exists(this=some_line))
        .group_by(*(c.copy() for c in theirs))
    )
    most = exp.func("COALESCE", exp.Max(this=exp.column("n")), exp.Literal.number(0))
    return exp.select(exp.alias_(most, "most")).from_(counted.subquery("named")).sql(dialect=flow.dialect)


async def asked(database: Any, sql: str) -> int:
    (row,) = await database.execute_query(sql, {})
    return int(next(iter(row.values())))


async def main() -> None:
    marks = {"V1": True, "V2": True, "V3": True, "V4": True}
    flow = paying({"by_no": through({"pay": "id"}, {"no": "no"})}, [["by_no"]])
    cases = {
        "one line, number 7": ([(1, 7), (2, 7), (3, 8)], [7], 2, "V1"),
        "two lines, numbers 7 and 8": ([(1, 7), (2, 7), (3, 8)], [7, 8], 2, "V1"),
        "numbers apart": ([(1, 7), (2, 8), (3, 9)], [7, 8], 1, "V2"),
        "a shared number no line names": ([(1, 7), (2, 9), (3, 9)], [7], 1, "V3"),
        "empty numbers": ([(1, 7), (2, None), (3, None)], [7, None], 1, "V3"),
    }
    for name, (orders, lines, hand, mark) in cases.items():
        case = {
            "orders": [{"id": i, "no": no, "stage": "opened"} for i, no in orders],
            "payments": PAYMENT,
            "lines": [{"pay": 1, "no": no} for no in lines],
        }
        got = []
        for dialect in DIALECTS:
            one = changed(flow, dialect=dialect)
            (end,) = ends(one)
            got.append(await asked(reading(rows_of(case), dialect), most_named(one, *end[1:])))
        marks[mark] &= all(g == hand for g in got)
        print(f"{mark} {name}: {got} in {list(DIALECTS)}; by hand {hand}")
    asked_ends = 0
    for world_name in ("tedarik", "musteri"):
        world = load_world(world_name)
        for flow_name, one in world.flows.items():
            for link, obj, lines_table, columns in ends(one):
                asked_ends += 1
                got = await asked(reading(world, world.dialect), most_named(one, obj, lines_table, columns))
                marks["V4"] &= got <= 1
                print(f"V4 {world_name}/{flow_name}: {link} names {obj} by {columns}: {got}")
    print(f"V4: {asked_ends} link ends of the worlds name a record by other than its key")
    grown = Rows((
        "CREATE TABLE ord (id INTEGER, no INTEGER, opened_at TIMESTAMP, sent_at TIMESTAMP)",
        "INSERT INTO ord SELECT i, i, TIMESTAMP '2026-03-01 09:00', NULL FROM range(150000) t(i)",
        "CREATE TABLE pay (id INTEGER, amount NUMERIC(12,2), on_day TIMESTAMP)",
        "INSERT INTO pay SELECT i, 300, TIMESTAMP '2026-03-03' FROM range(50000) t(i)",
        "CREATE TABLE lines (pay INTEGER, no INTEGER)",
        "INSERT INTO lines SELECT CAST(FLOOR(i / 3.0) AS INTEGER), i FROM range(150000) t(i)",
    ), ("ord", "pay", "lines"))
    try:
        database = reading(grown, "postgres")
        (end,) = ends(flow)
        best = 1e9
        for _ in range(3):
            started = time.perf_counter()
            got = await asked(database, most_named(flow, *end[1:]))
            best = min(best, time.perf_counter() - started)
        marks["V5"] = best < 2
        print(f"V5 grown case (150,000 orders, 150,000 lines): {got} in {best:.2f} s (best of three)")
    except Exception as error:
        marks["V5"] = False
        print(f"V5 not run: {type(error).__name__}: {str(error)[:150]}")
    print({k: ("met" if v else "NOT MET") for k, v in sorted(marks.items())})


if __name__ == "__main__":
    asyncio.run(main())
