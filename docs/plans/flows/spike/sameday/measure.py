"""What the counting rules cost: the statements, their writing and their running.

Run on the code before the build and after it, on the same machine; both outputs are kept in
`evidence/sameday-build.txt`. From the repository's root, with a PostgreSQL in WARP_POSTGRES_*:

    PYTHONPATH=. .venv/bin/python docs/plans/flows/spike/sameday/measure.py

- writing: the median of 15 compiles of each world's flow, figures and checks apart;
- the worlds: every figure asked once, one after another, the median of 15 rounds. The
  customer world is translated to PostgreSQL to be run there, and its flow with it;
- the grown case: 50,000 records with four dates (three of them days only) and 150,000 log
  rows, one round after one that is thrown away; the figures and `order_holds`.
"""

from __future__ import annotations

import asyncio
import os
import statistics
import time
from dataclasses import replace
from datetime import datetime

import sqlglot

from bench.discovery.worlds import Speaking
from tests.flows.support import BindingDuckDb, load_world
from truejoin.adapters.outbound.db.factory import DatabaseFactory
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.settings import DatabaseConfig
from truejoin.domain.flows.flow import Flow

ROUNDS, RECORDS = 15, 50_000
GIVEN = {"at": datetime(2026, 7, 1), "from": datetime(2026, 6, 1), "to": datetime(2026, 7, 1)}
GROWN = Flow.model_validate(
    {
        "format": "truejoin-flow/0", "name": "grown", "dialect": "postgres", "follows": "record",
        "objects": {"record": {"table": "grown", "key": "id"}},
        "logs": {
            "changes": {
                "table": "grown_log", "of": "record", "match": {"record_id": "id"},
                "at": "changed_at", "old": "was", "new": "became",
            }
        },
        "stages": [
            {"id": "new", "object": "record", "kind": "milestones", "at": "created"},
            {"id": "open", "object": "record", "kind": "history", "log": "changes", "becomes": "open"},
            {"id": "quoted", "object": "record", "kind": "milestones", "at": "quoted"},
            {"id": "ordered", "object": "record", "kind": "milestones", "at": "ordered"},
            {"id": "paid", "object": "record", "kind": "milestones", "at": "paid"},
            {"id": "lost", "object": "record", "kind": "history", "log": "changes", "becomes": "lost"},
        ],
        "measures": {"worth": {"object": "record", "expr": "amount"}},
    }
)  # fmt: skip
GROWN_ROWS = (
    "CREATE TABLE grown (id INTEGER, created TIMESTAMP, quoted DATE, ordered DATE, paid DATE, amount INTEGER)",
    "CREATE TABLE grown_log (record_id INTEGER, changed_at TIMESTAMP, was VARCHAR(8), became VARCHAR(8))",
    f"""INSERT INTO grown SELECT i, c, CAST(c + (i % 3) * INTERVAL '1 day' AS DATE),
        CASE WHEN i % 4 > 0 THEN CAST(c + (i % 3 + i % 5) * INTERVAL '1 day' AS DATE) END,
        CASE WHEN i % 4 > 1 THEN CAST(c + (i % 3 + i % 5 + i % 2) * INTERVAL '1 day' AS DATE) END, i % 97
        FROM (SELECT i, TIMESTAMP '2026-01-01 08:00:00' + (i % 180) * INTERVAL '1 day'
                     + (i % 600) * INTERVAL '1 minute' AS c FROM generate_series(1, {RECORDS}) AS g(i)) s""",
    """INSERT INTO grown_log SELECT id, created + INTERVAL '1 hour', 'new', 'open' FROM grown
       UNION ALL SELECT id, created + INTERVAL '2 hour', 'open', 'open' FROM grown
       UNION ALL SELECT id, created + INTERVAL '9 day', 'open', 'lost' FROM grown WHERE id % 4 = 0
       UNION ALL SELECT id, created + INTERVAL '1 day', 'open', 'open' FROM grown WHERE id % 4 > 0""",
)


def ms(seconds: float) -> str:
    return f"{seconds * 1000:9.1f} ms"


def writing(name: str, flow: Flow) -> None:
    for what, compiler in (("figures", SqlglotFlowCompiler()), ("checks", SqlglotFlowCheckCompiler())):
        took = []
        for _ in range(ROUNDS):
            start = time.perf_counter()
            compiled = compiler.compile(flow)
            took.append(time.perf_counter() - start)
        size = sum(len(query.sql) for query in compiled.queries.values())
        print(f"  {name:<16}{what:<9}{len(compiled.queries):>3} statements {size:>8} characters {ms(statistics.median(took))}")


def asked(flow: Flow) -> list[tuple[str, str, dict]]:
    figures = SqlglotFlowCompiler().compile(flow).queries.items()
    return [
        (figure if of is None else f"{figure}.{of}", q.sql, q.bind({k: GIVEN[k] for k in q.takes}))
        for (figure, of), q in figures
    ]


async def rounds(database, statements) -> float:
    took = []
    for _ in range(ROUNDS):
        start = time.perf_counter()
        for _, sql, values in statements:
            await database.execute_query(sql, values)
        took.append(time.perf_counter() - start)
    return statistics.median(took)


class Bound:
    """DuckDB, each statement translated once: the running is timed, not the translating."""

    def __init__(self, database: BindingDuckDb) -> None:
        self._database, self._bound = database, {}

    async def execute_query(self, sql, values=None):
        if sql not in self._bound:
            self._bound[sql] = self._database.bound(sql, values)
        return self._database._connection.execute(*self._bound[sql]).fetchall()


async def main() -> None:
    supply, customer = load_world("tedarik"), load_world("musteri")
    print("writing")
    for world in (supply, customer):
        writing(world.flow.name, world.flow)

    gateway = DatabaseFactory().create(
        DatabaseConfig(
            name="pg", type="postgresql", host=os.environ["WARP_POSTGRES_HOST"],
            port=int(os.environ["WARP_POSTGRES_PORT"]), database=os.environ["WARP_POSTGRES_DATABASE"],
            username=os.environ["WARP_POSTGRES_USER"], password=os.environ["WARP_POSTGRES_PASSWORD"],
        )
    )  # fmt: skip
    await gateway.connect()
    real = Speaking(gateway)
    print("the worlds' figures, a round of all of them")
    for world in (supply, customer):
        duck = Bound(BindingDuckDb.holding(world))
        await rounds(duck, asked(world.flow))
        print(f"  {world.flow.name:<16}DuckDB     {ms(await rounds(duck, asked(world.flow)))}")
        if world.dialect != "postgres":
            said = [sqlglot.transpile(s, read=world.dialect, write="postgres")[0] for s in world.statements]
            flow = Flow.model_validate(world.flow.model_dump(by_alias=True) | {"dialect": "postgres"})
            world = replace(world, dialect="postgres", statements=tuple(said), flows={flow.name: flow})
        await real.hold(world)
        try:
            await rounds(real, asked(world.flow))
            print(f"  {world.flow.name:<16}PostgreSQL {ms(await rounds(real, asked(world.flow)))}")
        finally:
            await real.forget(world)

    print(f"the grown case, {RECORDS} records")
    duck = BindingDuckDb("postgres")
    for table in ("grown", "grown_log"):
        await gateway.execute_query(f"DROP TABLE IF EXISTS {table}")
    for statement in GROWN_ROWS:
        duck._connection.execute(statement)
        await gateway.execute_query(statement)
    for table in ("grown", "grown_log"):
        await gateway.execute_query(f"ANALYZE {table}")
    held = SqlglotFlowCheckCompiler().compile(GROWN).queries["order_holds", None]
    statements = [*asked(GROWN), ("order_holds", held.sql, held.bind())]
    for engine, database in (("DuckDB", Bound(duck)), ("PostgreSQL", real)):
        whole = 0.0
        for name, sql, values in statements:
            await database.execute_query(sql, values)
            start = time.perf_counter()
            await database.execute_query(sql, values)
            took = time.perf_counter() - start
            whole += took
            print(f"  {engine:<11}{name:<14}{ms(took)}")
        print(f"  {engine:<11}{'all':<14}{ms(whole)}")
    for table in ("grown", "grown_log"):
        await gateway.execute_query(f"DROP TABLE {table}")
    await gateway.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
