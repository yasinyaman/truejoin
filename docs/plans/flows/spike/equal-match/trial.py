"""`shared: equal` along a match that the document's own record names: candidate G1, tried.

Run from the checkout: ``PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/equal-match/trial.py``
(a PostgreSQL 16 on 127.0.0.1:5544 with the sample account ``flows`` is used for the real run;
without one that part says so). The thresholds and ``hand.yaml`` were committed before this ran.

Nothing in the package is changed: G1 is two methods of the writer replaced here, for the run.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import time
from pathlib import Path
from typing import Any

import yaml
from sqlglot import exp

from tests.flows.adapters.test_flow_rules import reading, ruled
from tests.flows.adapters.test_same_day import Rows
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from truejoin.adapters.outbound import sqlglot_flow
from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.sqlglot_flow import FlowWriter, SqlglotFlowCompiler, _Lines, column_of
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.flows.checker import FlowChecker
from truejoin.domain.flows.flow import Flow



def _named(value: Any) -> Any:
    """hand.yaml as it was meant: YAML 1.1 reads the bare key ``no`` as False."""
    if isinstance(value, dict):
        return {("no" if key is False else key): _named(item) for key, item in value.items()}
    return [_named(item) for item in value] if isinstance(value, list) else value


HAND = _named(yaml.safe_load((Path(__file__).parent / "hand.yaml").read_text()))
AT = dt.datetime(2026, 4, 1)
STAGES = [dict(id=x, object="ord", kind="milestones", at=f"{x}_at") for x in ("opened", "sent")]
PAID = {"paid": dict(object="pay", expr="amount", at=[dict(object="pay", column="on_day")])}
PG = dict(host="127.0.0.1", port=5544, user="flows", password="flows")

# ---- G1: the two methods, as they would be written ---------------------------------------

_lines_today, _evenly_today = FlowWriter._lines, FlowWriter._evenly


def _lines_g1(self: FlowWriter, link: Any, at: str) -> _Lines | None:
    found = _lines_today(self, link, at)
    if found is None and self._rules.shared == "equal" and link.match:
        # The records it names are its lines: one part for each different one.
        reached = self._flow.objects[link.to]
        near = {theirs: own for own, theirs in link.match.items()}
        return _Lines(reached.table, near, {reached.key: reached.key}, None)
    return found


def _evenly_g1(self: FlowWriter, lines: _Lines) -> exp.Select:
    near = [column_of(column, "l") for column in lines.near]
    far: list[exp.Expr] = [column_of(column, "l") for column in lines.far]
    if len(far) > 1:
        # A line names a record with every column of its key, or it names none.
        whole = exp.and_(*(exp.Is(this=c.copy(), expression=exp.Null()).not_() for c in far))
        far = [exp.case().when(whole.copy(), c) for c in far]
    ways = exp.Window(this=exp.Count(this=exp.Star()), partition_by=[c.copy() for c in near])
    pairs = [*near, *far]
    return (
        exp.select(
            *(exp.alias_(column.copy(), f"near_{n}") for n, column in enumerate(near)),
            *(exp.alias_(column.copy(), f"far_{n}") for n, column in enumerate(far)),
            exp.alias_(exp.Div(this=self._weight(None, ""), expression=ways), "part"),
        )
        .from_(sqlglot_flow.table_as(lines.table, "l"))
        .group_by(*(column.copy() for column in pairs))
    )


def use(candidate: str) -> None:
    g1 = candidate == "G1"
    FlowWriter._lines = _lines_g1 if g1 else _lines_today  # type: ignore[method-assign]
    FlowWriter._evenly = _evenly_g1 if g1 else _evenly_today  # type: ignore[method-assign]


# ---- the cases of hand.yaml as tables and flows -------------------------------------------


def _stamp(stage: str, wanted: str) -> str:
    order = ("opened", "sent")
    return "'2026-03-01 09:00'" if order.index(wanted) <= order.index(stage) else "NULL"


def _sql(value: Any) -> str:
    return "NULL" if value is None else f"'{value}'" if isinstance(value, str) else str(value)


def _orders(rows: list[dict[str, Any]], *more: str) -> list[str]:
    columns = "".join(f", {name} VARCHAR(5)" if name == "k" else f", {name} INTEGER" for name in more)
    made = [f"CREATE TABLE ord (id INTEGER{columns}, live INTEGER, opened_at TIMESTAMP, sent_at TIMESTAMP)"]
    for row in rows:
        extra = "".join(f", {_sql(row.get(name))}" for name in more)
        made.append(
            f"INSERT INTO ord VALUES ({row['id']}{extra}, {row.get('live', 1)}, "
            f"{_stamp(row['stage'], 'opened')}, {_stamp(row['stage'], 'sent')})"
        )
    return made


def _payments(rows: list[dict[str, Any]], *more: str) -> list[str]:
    columns = "".join(f", {name} INTEGER" for name in more)
    made = [f"CREATE TABLE pay (id INTEGER, amount NUMERIC(12,2), on_day TIMESTAMP{columns})"]
    for row in rows:
        extra = "".join(f", {_sql(row.get(name))}" for name in more)
        made.append(f"INSERT INTO pay VALUES ({row['id']}, {row['amount']}, '2026-03-03'{extra})")
    return made


def _flow(objects: dict[str, Any], links: dict[str, Any]) -> Flow:
    return Flow.model_validate(
        dict(
            format="truejoin-flow/0", name="trial", dialect="postgres", follows="ord",
            objects=objects, links=links, stages=STAGES, measures=PAID,
        )
    )


def cases() -> list[tuple[str, Flow, Rows, dict[str, Any]]]:
    found = []
    by_ref = _flow(
        dict(ord=dict(table="ord", key="id", counts=[dict(expr="live = 1")]),
             pay=dict(table="pay", key="id", via=[["by_ref"]])),
        {"by_ref": {"from": "pay", "to": "ord", "match": {"ref": "ref"}}},
    )
    for name, case in HAND["match_fans"].items():
        rows = Rows((*_orders(case["orders"], "ref"), *_payments(case["payments"], "ref")), ("ord", "pay"))
        found.append((name, by_ref, rows, case))
    for name, case in HAND["two_steps"].items():
        flow = _flow(
            dict(ord=dict(table="ord", key="id"), inv=dict(table="inv", key="id", via=[["il"]]),
                 pay=dict(table="pay", key="id", via=[["pi", "il"]])),
            {"il": {"from": "inv", "to": "ord", "through": {"table": "li", "from": {"inv": "id"}, "to": {"ord": "id"}}},
             "pi": {"from": "pay", "to": "inv", "match": {"inv_no": "no"}}},
        )
        made = [*_orders(case["orders"]), *_payments(case["payments"], "inv_no"),
                "CREATE TABLE inv (id INTEGER, no INTEGER)", "CREATE TABLE li (inv INTEGER, ord INTEGER)"]
        made += [f"INSERT INTO inv VALUES ({r['id']}, {r['no']})" for r in case["invoices"]]
        made += [f"INSERT INTO li VALUES ({r['inv']}, {r['ord']})" for r in case["lines"]]
        found.append((name, flow, Rows(tuple(made), ("ord", "pay", "inv", "li")), case))
    for name, case in HAND["half_empty_key"].items():
        flow = _flow(
            dict(ord=dict(table="ord", key="id"), pay=dict(table="pay", key="id", via=[["pl"]])),
            {"pl": {"from": "pay", "to": "ord", "through": {"table": "lp", "from": {"pay": "id"}, "to": {"no": "no", "k": "k"}}}},
        )
        made = [*_orders(case["orders"], "no", "k"), *_payments(case["payments"]),
                "CREATE TABLE lp (pay INTEGER, no INTEGER, k VARCHAR(5))"]
        made += [f"INSERT INTO lp VALUES ({r['pay']}, {_sql(r['no'])}, {_sql(r['k'])})" for r in case["lines"]]
        found.append((name, flow, Rows(tuple(made), ("ord", "pay", "lp")), case))
    return found


# ---- asking -------------------------------------------------------------------------------


async def told(database: Any, flow: Flow) -> dict[str, float]:
    """Each stage's amount, and what is nobody's, as the flow's own statements give them."""
    query = SqlglotFlowCompiler().compile(flow).query("amount", "paid")
    rows = await database.execute_query(query.sql, query.bind({"at": AT}))
    got = {str(list(r.values())[0]): float(list(r.values())[1] or 0) for r in rows}
    got = {stage: got.get(stage, 0.0) for stage in ("opened", "sent")}
    check = SqlglotFlowCheckCompiler().compile(flow).queries["nobodys", "paid"]
    (row,) = await database.execute_query(check.sql, check.bind())
    values = [float(v or 0) for v in row.values()]
    got["nobody"], got["whole"] = values[0], values[1]
    return got


class Pg:
    def __init__(self, connection: Any) -> None:
        self.connection = connection

    async def execute_query(self, query: str, params: Any = None) -> list[dict[str, Any]]:
        sql, values = bind_named_params(query, params, "postgresql")
        return [dict(r) for r in await self.connection.fetch(sql, *values)]


async def real(rows: Rows) -> Any:
    import asyncpg

    first = await asyncpg.connect(database="flows", **PG)
    await first.execute("DROP DATABASE IF EXISTS equal_trial")
    await first.execute("CREATE DATABASE equal_trial")
    await first.close()
    connection = await asyncpg.connect(database="equal_trial", **PG)
    for statement in rows.statements:
        await connection.execute(statement)
    return connection


async def main() -> None:
    marks = {"K1": True, "K2": True, "K3": True, "K4": True}
    compared = 0
    for candidate in ("G0", "G1"):
        print(f"\n== {candidate} ==")
        for name, flow, rows, case in cases():
            for shared in ("equal", "by_line"):
                if shared not in case:
                    continue
                hand = {k: float(v) for k, v in case[shared].items()}
                use(candidate)
                ruled_flow = ruled(flow, shared=shared)
                gave: dict[str, dict[str, float]] = {}
                for dialect in DIALECTS:
                    gave[dialect] = await told(reading(rows, dialect), changed(ruled_flow, dialect=dialect))
                try:
                    connection = await real(rows)
                    try:
                        gave["real pg"] = await told(Pg(connection), ruled_flow)
                    finally:
                        await connection.close()
                except OSError as error:
                    print(f"   real PostgreSQL not run ({type(error).__name__})")
                report = await FlowChecker(SqlglotFlowCheckCompiler()).check(
                    ruled_flow, reading(rows, "postgres"), at=AT, offset_minutes=0
                )
                fans = [str(r.outcome) for r in report.results if r.name == "link_fans"]
                for where, got in gave.items():
                    compared += 1
                    right = all(abs(got[k] - v) < 1e-6 for k, v in hand.items())
                    adds_up = shared != "equal" or abs(got["opened"] + got["sent"] + got["nobody"] - case["table"]) < 1e-6
                    if candidate == "G1":
                        marks["K1"] &= right
                        marks["K3"] &= adds_up
                    if not right or not adds_up:
                        shown = {k: got[k] for k in ("opened", "sent", "nobody")}
                        print(f"   DIFFERS {name} [{shared}] {where}: got {shown}, by hand {hand}, table {case['table']}")
                same = len({tuple(sorted(g.items())) for g in gave.values()}) == 1
                one = next(iter(gave.values()))
                print(f"   {name} [{shared}]: {len(gave)} readings {'agree' if same else 'DISAGREE'}: "
                      f"opened {one['opened']:g}, sent {one['sent']:g}, nobody {one['nobody']:g} of {case['table']}; link_fans {fans}")
                if candidate == "G1":
                    wanted = "info" if shared == "equal" else "warn"
                    if name in HAND["match_fans"] and name != "a_reference_no_order_carries":
                        marks["K4"] &= any(wanted in f for f in fans)
    # K2: the statements of a flow that does not say equal, before and after.
    for name, flow, _, _ in cases():
        for dialect in DIALECTS:
            texts = []
            for candidate in ("G0", "G1"):
                use(candidate)
                for writer in (SqlglotFlowCompiler(), SqlglotFlowCheckCompiler()):
                    compiled = writer.compile(changed(ruled(flow, shared="by_line"), dialect=dialect))
                    texts.append(sorted((str(k), q.sql) for k, q in compiled.queries.items()))
            marks["K2"] &= texts[0] == texts[2] and texts[1] == texts[3]
    print(f"\n{compared} readings compared with the hand figures")
    # K5: the grown case.
    grown = Rows((
        "CREATE TABLE ord (id INTEGER, ref INTEGER, live INTEGER, opened_at TIMESTAMP, sent_at TIMESTAMP)",
        "INSERT INTO ord SELECT i, CAST(FLOOR(i / 3.0) AS INTEGER), 1, TIMESTAMP '2026-03-01 09:00', CASE WHEN i % 2 = 0 THEN TIMESTAMP '2026-03-02 09:00' END FROM range(150000) t(i)",
        "CREATE TABLE pay (id INTEGER, amount NUMERIC(12,2), on_day TIMESTAMP, ref INTEGER)",
        "INSERT INTO pay SELECT i, 300, TIMESTAMP '2026-03-03', i FROM range(50000) t(i)",
    ), ("ord", "pay"))
    flow = cases()[0][1]
    use("G1")
    database = reading(grown, "postgres")
    took: dict[str, float] = {}
    for shared in ("by_line", "equal", "by_line", "equal"):
        started = time.perf_counter()
        got = await told(database, ruled(flow, shared=shared))
        took[shared] = min(took.get(shared, 1e9), time.perf_counter() - started)
        last = got
    print(f"grown case (50,000 payments of 300, 150,000 orders): equal gives opened {last['opened']:g}, sent {last['sent']:g}, "
          f"nobody {last['nobody']:g} of {last['whole']:g}")
    print(f"   by_line {took['by_line']:.2f} s, equal {took['equal']:.2f} s (best of two, amount and nobody's together)")
    marks["K5"] = took["equal"] <= 3 * took["by_line"] and took["equal"] < 10
    print({k: ("met" if v else "NOT MET") for k, v in marks.items()})


if __name__ == "__main__":
    asyncio.run(main())
