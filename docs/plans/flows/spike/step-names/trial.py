"""The steps under names no table has (``tj_…``): tried on what the compiler writes today.

Run from the checkout: ``PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/step-names/trial.py``
(a PostgreSQL 16 on 127.0.0.1:5544 with the sample account ``flows`` for the real run).
``THRESHOLDS.md`` was committed before this ran. Nothing in the package is changed: the names
are changed in the written statements, where a step is written and where it is read, and the
refusal of a table called as a step is put aside for the run.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from tests.flows.adapters.test_flow_rules import reading
from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.adapters.test_same_day import Rows
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from tests.flows.support import BindingDuckDb, load_world, moments_of, speaking
from truejoin.adapters.outbound import sqlglot_flow
from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.sqlglot_flow import STEPS, SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.domain.flows.flow import Flow
from truejoin.ports.flow_sql import FlowQuery

PG = dict(host="127.0.0.1", port=5544, user="flows", password="flows")  # made-up sample account
NAMES = "|".join(sorted(STEPS, key=len, reverse=True))
_WRITTEN = re.compile(rf"(?m)^(WITH |\), )({NAMES})( AS \()")
_READ = re.compile(rf"\b(FROM|JOIN) ({NAMES})\b(?![\"`\].])")
_STEP = re.compile(r"(?m)^(?:WITH |\), )(\w+) AS \(")


def renamed(sql: str) -> str:
    sql = _WRITTEN.sub(lambda m: f"{m[1]}tj_{m[2]}{m[3]}", sql)
    return _READ.sub(lambda m: f"{m[1]} tj_{m[2]}", sql)


async def rows_of(
    database: Any, query: FlowQuery, moments: dict[str, Any], rename: bool
) -> list[str]:
    sql = renamed(query.sql) if rename else query.sql
    given = {
        k: moments.get(k, 5) for k in query.takes
    }  # a check's number (the least group, hours): 5
    rows = await database.execute_query(sql, query.bind(given))
    return sorted(str([str(v) for v in row.values()]) for row in rows)


def every(flow: Flow, by: str) -> dict[Any, FlowQuery]:
    figures = SqlglotFlowCompiler().compile(flow, by=by).queries
    checks = SqlglotFlowCheckCompiler().compile(flow).queries if by == "stage" else {}
    return {("figure", *k): q for k, q in figures.items()} | {
        ("check", k): q for k, q in checks.items()
    }


async def worlds(marks: dict[str, bool]) -> None:
    compared = steps = 0
    for world_name in ("tedarik", "musteri"):
        world = load_world(world_name)
        expected = world.expected
        moments = moments_of(expected["windows"][sorted(expected["windows"])[-1]])
        moments["at"] = moments_of({"at": expected["moments"]["as_of"]})["at"]
        for name, flow in world.flows.items():
            views = [("stage", flow)]
            if flow is world.flow:
                views.append(("place", gathered(flow, PLACES[world_name])))
            for by, said in views:
                for dialect in DIALECTS:
                    database = speaking(BindingDuckDb.holding(world), dialect)
                    for key, query in every(changed(said, dialect=dialect), by).items():
                        try:
                            today = await rows_of(database, query, moments, False)
                        except Exception as error:  # noqa: BLE001  a check the harness cannot bind
                            print(
                                f"   not compared ({type(error).__name__}): {name} {by} {dialect} {key}"
                            )
                            continue
                        after = await rows_of(database, query, moments, True)
                        compared += 1
                        if today != after:
                            marks["A1"] = False
                            print(f"   A1 NOT THE SAME: {name} {by} {dialect} {key}")
                        found = _STEP.findall(renamed(query.sql))
                        steps += len(found)
                        if any(not s.startswith("tj_") for s in found) or re.search(
                            rf"\b(FROM|JOIN) ({NAMES})\b(?![\"`\].])", renamed(query.sql)
                        ):
                            marks["A3"] = False
                            print(
                                f"   A3: an old name left in {name} {by} {dialect} {key}: {[s for s in found if not s.startswith('tj_')]}"
                            )
    print(
        f"A1: {'held' if marks['A1'] else 'NOT HELD'} ({compared} statements compared, today's rows against the renamed)"
    )
    print(
        f"A3: {'held' if marks['A3'] else 'NOT HELD'} ({steps} steps written, each begins with tj_)"
    )


def small(table: str, dialect: str) -> Flow:
    return Flow.model_validate(
        dict(
            format="truejoin-flow/0", name="t", dialect=dialect, follows="rec",
            objects=dict(rec=dict(table=table, key="id")),
            stages=[dict(id=x, object="rec", kind="milestones", at=f"{x}_at") for x in "ab"],
            measures=dict(n=dict(object="rec", expr="1")),
        )
    )  # fmt: skip


def small_rows(table: str) -> Rows:
    return Rows(
        (
            f"CREATE TABLE {table} (id INTEGER, a_at TIMESTAMP, b_at TIMESTAMP)",
            f"INSERT INTO {table} VALUES (1, TIMESTAMP '2026-03-01 10:00:00', TIMESTAMP '2026-03-05 10:00:00')",
            f"INSERT INTO {table} VALUES (2, TIMESTAMP '2026-03-02 10:00:00', NULL)",
        ),
        (table,),
    )


WANT = {
    "amount": [["a", "1", "1"], ["b", "1", "1"]],
    "stock": [["a", "1"], ["b", "1"]],
    "counted": [["2"]],
}


def plain(rows: list[str]) -> list[list[str]]:
    return [
        [str(int(float(v))) if re.fullmatch(r"[\d.]+", v) else v for v in eval(row)] for row in rows
    ]  # noqa: S307


class Pg:
    def __init__(self, connection: Any) -> None:
        self.connection = connection

    async def execute_query(self, query: str, params: Any = None) -> list[dict[str, Any]]:
        sql, values = bind_named_params(query, params, "postgresql")
        return [dict(r) for r in await self.connection.fetch(sql, *values)]


async def tables(marks: dict[str, bool]) -> None:
    moments = moments_of({"at": "2026-04-01 00:00:00"})
    right = 0
    names = sorted(STEPS)
    for dialect in DIALECTS:
        for table in names:
            database = reading(small_rows(table), dialect)
            queries = SqlglotFlowCompiler().compile(small(table, dialect)).queries
            got = {
                f: plain(await rows_of(database, q, moments, True))
                for (f, _), q in queries.items()
                if f in WANT
            }
            right += got == WANT
            if got != WANT:
                marks["A2"] = False
                print(f"   A2 NOT RIGHT: {dialect} {table}: {got}")
    print(
        f"A2, DuckDB: {right} of {len(names) * len(DIALECTS)} right ({len(names)} names, four dialects)"
    )
    try:
        import asyncpg

        first = await asyncpg.connect(database="flows", **PG)
        await first.execute("DROP DATABASE IF EXISTS step_names")
        await first.execute("CREATE DATABASE step_names")
        await first.close()
        connection = await asyncpg.connect(database="step_names", **PG)
    except OSError as error:
        marks["A2"] = False
        print(f"A2, real PostgreSQL: not run ({type(error).__name__})")
        return
    try:
        right = wrong_today = 0
        for table in names:
            for statement in small_rows(table).statements:
                await connection.execute(statement)
            queries = SqlglotFlowCompiler().compile(small(table, "postgres")).queries
            got, today = {}, {}
            for (f, _), q in queries.items():
                if f in WANT:
                    got[f] = plain(await rows_of(Pg(connection), q, moments, True))
                    try:
                        today[f] = plain(await rows_of(Pg(connection), q, moments, False))
                    except Exception as error:  # noqa: BLE001
                        today[f] = [[type(error).__name__]]
            right += got == WANT
            wrong_today += today != WANT
            if got != WANT:
                marks["A2"] = False
                print(f"   A2 NOT RIGHT: real PostgreSQL {table}: {got}")
            await connection.execute(f"DROP TABLE {table}")
        print(
            f"A2, real PostgreSQL 16: {right} of {len(names)} right under the new names; under today's names {wrong_today} of {len(names)} are wrong or refused by the database"
        )
    finally:
        await connection.close()


RESERVED = {
    "select",
    "from",
    "table",
    "order",
    "group",
    "date",
    "user",
    "limit",
    "level",
    "comment",
    "rows",
    "values",
}


async def main() -> None:
    sqlglot_flow._refuse_steps = lambda tables: None  # type: ignore[assignment]  the refusal, aside for the run
    marks = dict.fromkeys(("A1", "A2", "A3", "A4"), True)
    await worlds(marks)
    await tables(marks)
    new = sorted(f"tj_{name}" for name in STEPS)
    marks["A4"] = all(re.fullmatch(r"[a-z][a-z0-9_]{0,29}", n) and n not in RESERVED for n in new)
    print(
        f"A4: {'held' if marks['A4'] else 'NOT HELD'} ({len(new)} names, the longest {max(new, key=len)} of {len(max(new, key=len))} characters)"
    )
    print("A2: " + ("held" if marks["A2"] else "NOT HELD"))


if __name__ == "__main__":
    asyncio.run(main())
