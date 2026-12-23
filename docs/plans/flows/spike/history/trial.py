"""History: eight weeks for the dashboard, four ways of reading them, measured.

Run from the checkout: ``PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/history/trial.py``
(a PostgreSQL 16 on 127.0.0.1:5544 with the sample account ``flows``). ``THRESHOLDS.md`` was
committed before this ran. Nothing in the package is changed: way K's three statements are
written here from the compiler's own steps.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import importlib.util
import statistics
import sys
import time
from pathlib import Path
from typing import Any

from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from tests.flows.support import BindingDuckDb, ask, load_world, moments_of, speaking
from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.sqlglot_flow import _MOMENT, SqlglotFlowCompiler
from truejoin.domain.flows.flow import Flow

HERE = Path(__file__).parent
PG = dict(host="127.0.0.1", port=5544, user="flows", password="flows")  # made-up sample account
END, WEEKS = dt.datetime(2026, 7, 1), 8
ALL = ("counted", "stock", "inflow", "outflow", "transitions", "amount", "days")

# ---- way K: eight moments in one statement -------------------------------------------------

_LAST = {
    "stock": "SELECT m.k, v.stage, COUNT(*) FROM visits v JOIN moments m ON v.entered < m.a "
    "AND (v.left_at IS NULL OR v.left_at >= m.a) GROUP BY m.k, v.stage",
    "counted": "SELECT m.k, COUNT(DISTINCT e.id) FROM entries e JOIN moments m ON e.moment < m.a GROUP BY m.k",
    "inflow": "SELECT m.k, v.stage, COUNT(*) FROM visits v JOIN moments m ON v.entered >= m.a "
    "AND v.entered < m.b GROUP BY m.k, v.stage",
}


def in_one(flow: Flow, figure: str, count: int) -> tuple[str, dict[str, str]]:
    """``figure`` for ``count`` moments (or windows) at once: the flow's own steps, another last SELECT."""
    query = (
        SqlglotFlowCompiler()
        .compile(flow)
        .queries["stock" if figure != "counted" else "counted", None]
    )
    # The steps as they were written, to the letter: the last SELECT starts the only line
    # after the first that is not indented.
    steps = query.sql[: query.sql.rindex("\nSELECT")]
    assert steps.startswith("WITH ") and "\n)" == steps[-2:], steps[-40:]
    kind, dual = _MOMENT[flow.dialect], " FROM DUAL" if flow.dialect == "oracle" else ""
    rows = " UNION ALL ".join(
        f"SELECT {k} AS k, CAST(:a{k} AS {kind}) AS a, CAST(:b{k} AS {kind}) AS b{dual}"
        for k in range(count)
    )
    sql = f"{steps}, moments AS ({rows}) {_LAST[figure]}"
    return sql, {name: value for name, value in query.values.items() if f":{name}" in sql}


def given(moments: list[tuple[dt.datetime, dt.datetime]]) -> dict[str, dt.datetime]:
    """``a`` is the moment, or the window's start; ``b`` its end (the moment again where there is none)."""
    out: dict[str, dt.datetime] = {}
    for k, (a, b) in enumerate(moments):
        out[f"a{k}"], out[f"b{k}"] = a, b
    return out


async def read_k(
    database: Any, flow: Flow, figure: str, moments: list[tuple[dt.datetime, dt.datetime]]
) -> list[dict[str, float]]:
    sql, values = in_one(flow, figure, len(moments))
    rows = await database.execute_query(sql, {**values, **given(moments)})
    out: list[dict[str, float]] = [{} for _ in moments]
    for row in rows:
        k, *name, value = row.values()
        out[int(k)][str(name[0]) if name else ""] = float(value)
    return out


# ---- the worlds: K against the statements of today, four dialects (H5) ---------------------


async def worlds() -> bool:
    held, compared = True, 0
    for world_name in ("tedarik", "musteri"):
        world = load_world(world_name)
        expected = world.expected
        at = [moments_of({"at": v})["at"] for v in expected["moments"].values()]
        windows = [
            (moments_of({"at": w["from"]})["at"], moments_of({"at": w["to"]})["at"])
            for w in expected["windows"].values()
        ]
        for dialect in DIALECTS:
            database = speaking(BindingDuckDb.holding(world), dialect)
            if dialect == "oracle":  # Oracle's one-row table, which DuckDB has not
                database._connection.execute("CREATE TABLE DUAL AS SELECT 'X' AS DUMMY")
            flow = changed(world.flow, dialect=dialect)
            queries = SqlglotFlowCompiler().compile(flow).queries
            for figure, moments in (
                ("stock", [(a, a) for a in at]),
                ("counted", [(a, a) for a in at]),
                ("inflow", windows),
            ):
                got = await read_k(database, flow, figure, moments)
                for k, name in enumerate(
                    expected["moments"] if figure != "inflow" else expected["windows"]
                ):
                    when = (
                        {"at": expected["moments"][name]}
                        if figure != "inflow"
                        else expected["windows"][name]
                    )
                    today = {
                        key: float(v)
                        for key, v in (await ask(database, queries[figure, None], **when)).items()
                        if v
                    }
                    compared += 1
                    if got[k] != today:
                        held = False
                        print(
                            f"   H5 NOT THE SAME: {world_name} {dialect} {figure} {name}: {got[k]} against {today}"
                        )
    print(
        f"H5: {'held' if held else 'NOT HELD'} ({compared} compared: two worlds, four dialects, DuckDB)"
    )
    return held


# ---- the grown case on PostgreSQL ----------------------------------------------------------


class Pg:
    def __init__(self, connection: Any) -> None:
        self.connection = connection

    async def execute_query(self, query: str, params: Any = None) -> list[dict[str, Any]]:
        sql, values = bind_named_params(query, params, "postgresql")
        return [dict(r) for r in await self.connection.fetch(sql, *values)]


def weeks() -> list[tuple[dt.datetime, dt.datetime]]:
    return [
        (END - dt.timedelta(days=7 * (k + 1)), END - dt.timedelta(days=7 * k))
        for k in reversed(range(WEEKS))
    ]


def statements(
    flow: Flow, figures: tuple[str, ...], windows: list[tuple[dt.datetime, dt.datetime]]
) -> list[tuple[str, str, dict[str, Any]]]:
    out = []
    for (figure, _of), query in SqlglotFlowCompiler().compile(flow).queries.items():
        if figure not in figures:
            continue
        for start, end in windows:
            moments = {"at": end, "from": start, "to": end}
            out.append(
                (
                    f"{figure}@{end:%m-%d}",
                    query.sql,
                    query.bind({k: moments[k] for k in query.takes}),
                )
            )
    return out


async def spent(database: Any, asked: list[tuple[str, str, dict[str, Any]]]) -> float:
    start = time.perf_counter()
    for _, sql, values in asked:
        await database.execute_query(sql, values)
    return time.perf_counter() - start


async def grown(records: int, measure: Any, full: bool) -> dict[str, float]:
    import asyncpg

    flow: Flow = measure.GROWN
    name = f"history_{records}"
    first = await asyncpg.connect(database="flows", **PG)
    await first.execute(f"DROP DATABASE IF EXISTS {name}")
    await first.execute(f"CREATE DATABASE {name}")
    await first.close()
    connection = await asyncpg.connect(database=name, **PG)
    try:
        for statement in measure.GROWN_ROWS:
            await connection.execute(
                statement.replace(
                    f"generate_series(1, {measure.RECORDS})", f"generate_series(1, {records})"
                )
            )
        for table in ("grown", "grown_log"):
            await connection.execute(f"ANALYZE {table}")
        rows = await connection.fetchval("SELECT COUNT(*) FROM grown")
        logged = await connection.fetchval("SELECT COUNT(*) FROM grown_log")
        database = Pg(connection)
        every = weeks()
        ways = {
            "first image (30 days, all)": statements(
                flow, ALL, [(END - dt.timedelta(days=30), END)]
            ),
            "T (all, eight weeks)": statements(flow, ALL, every),
            "O (stock, counted, amount)": statements(flow, ("stock", "counted", "amount"), every),
            "O+ (and inflow)": statements(flow, ("stock", "counted", "amount", "inflow"), every),
        }
        k_asked = [
            (figure, *in_one(flow, figure, WEEKS)) for figure in ("stock", "counted", "inflow")
        ]
        k_bound = [
            (f, sql, {**values, **given(every if f == "inflow" else [(b, b) for _, b in every])})
            for f, sql, values in k_asked
        ]
        ways["K (three statements)"] = k_bound
        print(f"\nthe grown case: {rows} records, {logged} log rows, PostgreSQL 16")
        took: dict[str, float] = {}
        for way, asked in ways.items():
            by_protocol = full or way.startswith(("first", "K"))
            if by_protocol:
                await spent(database, asked)
                took[way] = statistics.median([await spent(database, asked) for _ in range(3)])
            else:
                took[way] = await spent(database, asked)
            note = (
                "median of 3 after one thrown away"
                if by_protocol
                else "ONE round, none thrown away"
            )
            print(f"   {way:<28}{len(asked):>3} statements {took[way]:8.2f} s   ({note})")
        # H4: K's figures are T's.
        same, compared = True, 0
        queries = SqlglotFlowCompiler().compile(flow).queries
        for figure in ("stock", "counted", "inflow"):
            got = await read_k(
                database, flow, figure, every if figure == "inflow" else [(b, b) for _, b in every]
            )
            for k, (start, end) in enumerate(every):
                query = queries[figure, None]
                moments = {"at": end, "from": start, "to": end}
                rows_ = await database.execute_query(
                    query.sql, query.bind({m: moments[m] for m in query.takes})
                )
                today = {}
                for row in rows_:
                    *names, value = row.values()
                    if value:
                        today[str(names[0]) if names else ""] = float(value)
                compared += 1
                if {a: b for a, b in got[k].items() if b} != today:
                    same = False
                    print(f"   H4 NOT THE SAME: {figure} week {k}: {got[k]} against {today}")
        print(f"   H4: {'held' if same else 'NOT HELD'} ({compared} compared)")
        took["H4"] = float(same)
        return took
    finally:
        await connection.close()


async def main() -> None:
    spec = importlib.util.spec_from_file_location("measure", HERE.parent / "sameday" / "measure.py")
    assert spec and spec.loader
    measure = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(measure)
    h5 = await worlds()
    small = await grown(50_000, measure, full=True)
    large = await grown(200_000, measure, full=False)
    first, k, t = "first image (30 days, all)", "K (three statements)", "T (all, eight weeks)"
    print("\nthresholds")
    print(
        f"   H1 (first image at 50,000 within 2 s): {'held' if small[first] <= 2 else 'NOT HELD'} ({small[first]:.2f} s)"
    )
    for way in (t, "O (stock, counted, amount)", "O+ (and inflow)", k):
        fits = small[way] <= 3 and large[way] <= 10
        print(
            f"   H2 ({way}: 3 s at 50,000, 10 s at 200,000): {'held' if fits else 'NOT HELD'} ({small[way]:.2f} s, {large[way]:.2f} s)"
        )
    print(
        f"   H3 (K at most half of T): {'held' if small[k] <= small[t] / 2 else 'NOT HELD'} ({small[k] / small[t]:.3f} of T at 50,000)"
    )
    print(f"   H4 (K's figures are T's): {'held' if small['H4'] and large['H4'] else 'NOT HELD'}")
    print(f"   H5 (four dialects, two worlds): {'held' if h5 else 'NOT HELD'}")


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    asyncio.run(main())
