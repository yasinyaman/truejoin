"""One statement for every figure of a read, the steps shared: tried.

Run from the checkout: ``PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/single/trial.py``
(a PostgreSQL 16 on 127.0.0.1:5544 with the sample account ``flows``). ``THRESHOLDS.md`` was
committed before this ran. Nothing in the package is changed: the one statement is put together
here from what the compiler writes today. PostgreSQL's dialect only.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import importlib.util
import re
import statistics
import time
from pathlib import Path
from typing import Any

import sqlglot
from sqlglot import exp

from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.support import BindingDuckDb, load_world, moments_of, speaking
from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.domain.flows.flow import Flow

HERE = Path(__file__).parent
PG = dict(host="127.0.0.1", port=5544, user="flows", password="flows")  # made-up sample account
END = dt.datetime(2026, 7, 1)
# ``:from`` and ``:to`` are keywords to a parser: they are called otherwise while the text is read.
_AS_READ = {"from": "w_from", "to": "w_to", "at": "w_at"}


def _renamed(sql: str) -> str:
    for name, other in _AS_READ.items():
        sql = re.sub(rf"(?<![\w:]):{name}\b", f":{other}", sql)
    return sql


def in_one(flow: Flow) -> tuple[str, dict[str, str], list[str]]:
    """Every figure of ``flow`` in one statement: the steps by name, the last SELECTs one under another."""
    steps: dict[str, str] = {}
    lasts: list[str] = []
    values: dict[str, str] = {}
    labels: list[str] = []
    for number, ((figure, of), query) in enumerate(
        SqlglotFlowCompiler().compile(flow).queries.items()
    ):
        tree = sqlglot.parse_one(_renamed(query.sql), read="postgres")
        key = "with_" if "with_" in tree.args else "with"
        for cte in tree.args[key].expressions if tree.args.get(key) else []:
            name, text = cte.alias, cte.this.sql(dialect="postgres")
            if steps.get(name, text) != text:
                # The same name for another step (a second measure's documents): its own name here.
                other = f"{name}_{number}"
                for table in tree.find_all(exp.Table):
                    if table.name == name and not table.db:
                        table.set("this", exp.to_identifier(other))
                name, text = other, cte.this.sql(dialect="postgres")
            steps[name] = text
        tree.set(key, None)
        label = figure if of is None else f"{figure}.{of}"
        labels.append(label)
        width = len(query.columns)
        columns = ", ".join(f"c{i}" for i in range(width))
        padded = ", ".join(
            (f"CAST(q.c{i} AS TEXT)" if i < width else "NULL") + f" AS v{i}" for i in range(3)
        )
        lasts.append(
            f"SELECT '{label}' AS figure, {padded} FROM ({tree.sql(dialect='postgres')}) AS q({columns})"
        )
        values.update(query.values)
    with_ = ", ".join(f"{name} AS ({text})" for name, text in steps.items())
    # The generator writes a named value its own way; the gateway's binder reads ``:name``.
    sql = re.sub(r"%\((\w+)\)s", r":\1", f"WITH {with_} " + " UNION ALL ".join(lasts))
    return sql, values, labels


def said(value: Any) -> Any:
    if value is None:
        return None
    try:
        return round(float(value), 6)
    except (TypeError, ValueError):
        return str(value)


Rows = set[tuple[Any, ...]]


async def apart(database: Any, flow: Flow, moments: dict[str, dt.datetime]) -> Rows:
    """The figures as today's statements give them, one statement a figure."""
    found: Rows = set()
    for (figure, of), query in SqlglotFlowCompiler().compile(flow).queries.items():
        rows = await database.execute_query(
            query.sql, query.bind({k: moments[k] for k in query.takes})
        )
        label = figure if of is None else f"{figure}.{of}"
        for row in rows:
            cells = [said(v) for v in row.values()]
            found.add((label, *cells, *([None] * (3 - len(cells)))))
    return found


async def together(database: Any, flow: Flow, moments: dict[str, dt.datetime]) -> Rows:
    sql, values, _ = in_one(flow)
    given = {other: moments[name] for name, other in _AS_READ.items() if f":{other}" in sql}
    rows = await database.execute_query(sql, {**values, **given})
    return {(str(list(r.values())[0]), *(said(v) for v in list(r.values())[1:])) for r in rows}


class Pg:
    def __init__(self, connection: Any) -> None:
        self.connection = connection

    async def execute_query(self, query: str, params: Any = None) -> list[dict[str, Any]]:
        sql, values = bind_named_params(query, params, "postgresql")
        return [dict(r) for r in await self.connection.fetch(sql, *values)]


async def timed(run: Any) -> float:
    await run()
    took = []
    for _ in range(3):
        start = time.perf_counter()
        await run()
        took.append(time.perf_counter() - start)
    return statistics.median(took)


async def worlds() -> bool:
    held = True
    for world_name in ("tedarik", "musteri"):
        world = load_world(world_name)
        flow = changed(world.flow, dialect="postgres")
        database = speaking(BindingDuckDb.holding(world), "postgres")
        expected = world.expected
        window = moments_of(expected["windows"][sorted(expected["windows"])[-1]])
        moments = {**window, "at": moments_of({"at": expected["moments"]["as_of"]})["at"]}
        a, b = await apart(database, flow, moments), await together(database, flow, moments)
        _, _, labels = in_one(flow)
        print(
            f"   {world_name}: {len(labels)} figures, {len(a)} rows apart, {len(b)} together, the same: {a == b}"
        )
        if a != b:
            held = False
            print(
                f"      only apart: {sorted(a - b, key=str)[:4]}\n      only together: {sorted(b - a, key=str)[:4]}"
            )
    return held


async def grown(records: int, measure: Any, history: Any) -> dict[str, float]:
    import asyncpg

    flow: Flow = measure.GROWN
    name = f"single_{records}"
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
        database = Pg(connection)
        moments = {"at": END, "from": END - dt.timedelta(days=30), "to": END}
        out: dict[str, float] = {}
        out["apart"] = await timed(lambda: apart(database, flow, moments))
        out["together"] = await timed(lambda: together(database, flow, moments))
        out["same"] = float(
            await apart(database, flow, moments) == await together(database, flow, moments)
        )
        # The history: way K's three statements, and the three in one.
        every = history.weeks()
        at = [(b, b) for _, b in every]

        async def k_apart() -> list[Any]:
            return [
                await history.read_k(database, flow, f, every if f == "inflow" else at)
                for f in ("stock", "counted", "inflow")
            ]

        steps = None
        lasts = []
        for figure in ("stock", "counted", "inflow"):
            sql, values = history.in_one(flow, figure, len(every))
            head, _, last = sql.rpartition(", moments AS (")
            rows_sql, _, select = last.partition(") SELECT ")
            if figure == "stock":
                steps = head
            # inflow reads the windows, the others the moments at their ends: two lists of values.
            use = "windows" if figure == "inflow" else "moments"
            select = select.replace("JOIN moments m", f"JOIN {use} m")
            width = 2 if figure == "counted" else 3
            cols = ", ".join(f"c{i}" for i in range(width))
            pad = ", ".join(
                (f"CAST(q.c{i} AS TEXT)" if i < width else "NULL") + f" AS v{i}" for i in range(3)
            )
            lasts.append(f"SELECT '{figure}' AS figure, {pad} FROM (SELECT {select}) AS q({cols})")
        assert steps is not None

        def listed(prefix: str, pairs: list[Any]) -> str:
            return " UNION ALL ".join(
                f"SELECT {k} AS k, CAST(:{prefix}a{k} AS TIMESTAMP) AS a, CAST(:{prefix}b{k} AS TIMESTAMP) AS b"
                for k in range(len(pairs))
            )

        one = (
            f"{steps}, moments AS ({listed('m', at)}), windows AS ({listed('w', every)}) "
            + " UNION ALL ".join(lasts)
        )
        bound = {f"m{n}": v for n, v in history.given(at).items()} | {
            f"w{n}": v for n, v in history.given(every).items()
        }
        bound |= history.in_one(flow, "stock", len(every))[1]

        async def k_together() -> list[dict[str, Any]]:
            return await database.execute_query(one, bound)

        out["k apart"] = await timed(k_apart)
        out["k together"] = await timed(k_together)
        want = set()
        for figure, weeks_ in zip(("stock", "counted", "inflow"), await k_apart(), strict=True):
            for k, got in enumerate(weeks_):
                for name_, value in got.items():
                    if figure == "counted":
                        want.add((figure, float(k), value, None))
                    else:
                        want.add((figure, float(k), name_, value))
        got_rows = {
            (str(list(r.values())[0]), *(said(v) for v in list(r.values())[1:]))
            for r in await k_together()
        }
        out["k same"] = float(got_rows == want)
        sql, values, _ = in_one(flow)
        bound_sql, bound_values = bind_named_params(
            sql, {**values, "w_at": END, "w_from": moments["from"], "w_to": END}, "postgresql"
        )
        plan = await connection.fetch("EXPLAIN " + bound_sql, *bound_values)
        text = "\n".join(r[0] for r in plan)
        out["cte visits"] = float(len(re.findall(r"^\s*CTE visits\b", text, flags=re.M)))
        out["scans of visits"] = float(len(re.findall(r"CTE Scan on visits\b", text)))
        print(f"\nthe grown case: {records} records, PostgreSQL 16")
        print(f"   first image, seven statements apart {out['apart']:7.2f} s")
        print(
            f"   first image, one statement          {out['together']:7.2f} s   the same figures: {bool(out['same'])}"
        )
        print(f"   eight weeks, K's three statements   {out['k apart']:7.2f} s")
        print(
            f"   eight weeks, the three in one       {out['k together']:7.2f} s   the same figures: {bool(out['k same'])}"
        )
        print(
            f"   plan: visits worked out {int(out['cte visits'])} time(s), read {int(out['scans of visits'])} times"
        )
        return out
    finally:
        await connection.close()


def load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def main() -> None:
    measure = load(HERE.parent / "sameday" / "measure.py", "measure")
    history = load(HERE.parent / "history" / "trial.py", "history_trial")
    print("the worlds (DuckDB, PostgreSQL's dialect)")
    s2 = await worlds()
    small = await grown(50_000, measure, history)
    large = await grown(200_000, measure, history)
    print("\nthresholds")
    print(
        f"   S1 (first image in one statement, 50,000, within 2 s): {'held' if small['together'] <= 2 else 'NOT HELD'} ({small['together']:.2f} s; 200,000: {large['together']:.2f} s)"
    )
    same = s2 and all(o[k] for o in (small, large) for k in ("same", "k same"))
    print(f"   S2 (the same figures): {'held' if same else 'NOT HELD'}")
    fits = small["k together"] <= 3 and large["k together"] <= 10
    print(
        f"   S3 (eight weeks in one statement, 3 s and 10 s): {'held' if fits else 'NOT HELD'} ({small['k together']:.2f} s, {large['k together']:.2f} s)"
    )
    half = small["together"] <= small["apart"] / 2 and small["k together"] <= small["k apart"] / 2
    print(
        f"   S4 (at most half of the statements apart): {'held' if half else 'NOT HELD'} ({small['together'] / small['apart']:.2f} and {small['k together'] / small['k apart']:.2f} at 50,000; {large['together'] / large['apart']:.2f} and {large['k together'] / large['k apart']:.2f} at 200,000)"
    )


if __name__ == "__main__":
    asyncio.run(main())
