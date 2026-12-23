"""What the rules cost: the statements, their writing and their running on the grown case.

The grown case and the way of timing are `../sameday/measure.py`'s: 50,000 records with four
dates and 150,000 log rows. Each value is timed beside the default, the median of ROUNDS rounds
taken in turn (default, value, default, ...), after one round of each that is thrown away. The
output is kept in `evidence/tuning-build.txt`. From the repository's root, with a PostgreSQL in
WARP_POSTGRES_*:

    PYTHONPATH=. .venv/bin/python docs/plans/flows/spike/tuning/measure.py

The grown case has one value a dated stage, no late date and no shared document. So `shared`,
`due_day` and `grace_days` write nothing there that differs and are timed in the writing only.
A value that takes more than twice the default is marked.
"""

from __future__ import annotations

import asyncio
import importlib.util
import os
import statistics
import time
from pathlib import Path

from bench.discovery.worlds import Speaking
from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.support import BindingDuckDb, load_world
from truejoin.adapters.outbound.db.factory import DatabaseFactory
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.settings import DatabaseConfig

_spec = importlib.util.spec_from_file_location(
    "sameday_measure", Path(__file__).parents[1] / "sameday" / "measure.py"
)
sameday = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sameday)

ROUNDS, WRITTEN = 7, 15
EVERY = {"entry": "last", "backdated": "kept", "days": "calendar", "due_day": "end",
         "grace_days": 2, "shared": "equal"}  # fmt: skip
WRITING = [{}, *({name: value} for name, value in EVERY.items()), EVERY]
RUNNING = [{}, {"entry": "last"}, {"backdated": "kept"}, {"days": "calendar"},
           {"entry": "last", "backdated": "kept", "days": "calendar"}]  # fmt: skip


def named(rules: dict) -> str:
    if rules == EVERY:
        return "all six"
    return ", ".join(f"{name}: {value}" for name, value in rules.items()) or "default"


def writing() -> None:
    print(f"writing: statements, and the median of {WRITTEN} compiles in turn (ms)")
    print(f"  {'':<22}{'supply figures':>20}{'checks':>14}{'customer figures':>20}{'checks':>14}")
    cells: dict[tuple[int, str, str], tuple[int, list[float]]] = {}
    for _ in range(WRITTEN):
        for place, rules in enumerate(WRITING):
            for world in ("tedarik", "musteri"):
                flow = changed(load_world(world).flow, rules=rules)
                for what in (SqlglotFlowCompiler, SqlglotFlowCheckCompiler):
                    compiler = what()
                    start = time.perf_counter()
                    made = compiler.compile(flow)
                    took = time.perf_counter() - start
                    cell = cells.setdefault((place, world, what.__name__), (len(made.queries), []))
                    cell[1].append(took * 1000)
    for place, rules in enumerate(WRITING):
        line = f"  {named(rules):<22}"
        for world in ("tedarik", "musteri"):
            for what, width in (("SqlglotFlowCompiler", 20), ("SqlglotFlowCheckCompiler", 14)):
                count, took = cells[place, world, what]
                line += f"{f'{count}: {statistics.median(took):.0f}':>{width}}"
        print(line)


def statements(rules: dict) -> list[tuple[str, str, dict]]:
    flow = changed(sameday.GROWN, rules=rules)
    held = SqlglotFlowCheckCompiler().compile(flow).queries["order_holds", None]
    return [*sameday.asked(flow), ("order_holds", held.sql, held.bind())]


async def running(engine: str, database) -> None:
    asked = {named(rules): statements(rules) for rules in RUNNING}
    took: dict[tuple[str, str], list[float]] = {}
    for round_ in range(ROUNDS + 1):
        for name, several in asked.items():
            for figure, sql, values in several:
                start = time.perf_counter()
                await database.execute_query(sql, values)
                if round_:
                    took.setdefault((name, figure), []).append((time.perf_counter() - start) * 1000)
    figures = [figure for figure, *_ in asked["default"]]
    print(f"  {engine}, ms, median of {ROUNDS} (times the default)")
    print(
        "    "
        + f"{'':<14}"
        + "".join(f"{name:>24}" for name in list(asked)[:-1])
        + f"{'the three':>18}"
    )
    whole = dict.fromkeys(asked, 0.0)
    for figure in [*figures, "all"]:
        line = f"    {figure:<14}"
        for place, name in enumerate(asked):
            if figure == "all":
                ms, base = whole[name], whole["default"]
            else:
                ms, base = (statistics.median(took[n, figure]) for n in (name, "default"))
                whole[name] += ms
            mark = " MORE THAN TWICE" if ms > 2 * base else ""
            line += (
                f"{f'{ms:.0f} ({ms / base:.2f}){mark}':>{18 if place == len(asked) - 1 else 24}}"
            )
        print(line)


async def main() -> None:
    writing()
    gateway = DatabaseFactory().create(
        DatabaseConfig(
            name="pg", type="postgresql", host=os.environ["WARP_POSTGRES_HOST"],
            port=int(os.environ["WARP_POSTGRES_PORT"]), database=os.environ["WARP_POSTGRES_DATABASE"],
            username=os.environ["WARP_POSTGRES_USER"], password=os.environ["WARP_POSTGRES_PASSWORD"],
        )
    )  # fmt: skip
    await gateway.connect()
    duck = BindingDuckDb("postgres")
    print(f"\nthe grown case, {sameday.RECORDS} records")
    try:
        for table in ("grown", "grown_log"):
            await gateway.execute_query(f"DROP TABLE IF EXISTS {table}")
        for statement in sameday.GROWN_ROWS:
            duck._connection.execute(statement)
            await gateway.execute_query(statement)
        for table in ("grown", "grown_log"):
            await gateway.execute_query(f"ANALYZE {table}")
        await running("DuckDB", sameday.Bound(duck))
        await running("PostgreSQL 16", Speaking(gateway))
    finally:
        for table in ("grown", "grown_log"):
            await gateway.execute_query(f"DROP TABLE IF EXISTS {table}")
        await gateway.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
