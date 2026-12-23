"""Y5: what the check costs on 150,000 orders and 150,000 lines, by the package's compiler.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/line-names-several/measure.py

With a PostgreSQL in WARP_POSTGRES_*. The median of ROUNDS rounds after one that is thrown away.
``apart``: every order has a number of its own. ``shared``: three orders to a number.
Held to: under two seconds on DuckDB.
"""

import asyncio
import os
import statistics
import time

from bench.discovery.worlds import Speaking
from tests.flows.adapters.test_equal_on_match import COLUMNS
from tests.flows.adapters.test_lines_name_one import BY_NO, CHECK
from tests.flows.support import BindingDuckDb
from truejoin.adapters.outbound.db.factory import DatabaseFactory
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.settings import DatabaseConfig

ROUNDS = 7
TABLES = ("ord", "lines")


def rows(number: str) -> list[str]:
    series = "FROM generate_series(0, 149999) AS t(i)"
    return [
        *(f"DROP TABLE IF EXISTS {table}" for table in TABLES),
        *(f"CREATE TABLE {table} ({COLUMNS[table]})" for table in TABLES),
        f"INSERT INTO ord (id, no, live) SELECT i, {number}, 1 {series}",
        f"INSERT INTO lines (pay, no) SELECT i, {number} {series}",
    ]


async def timed(engine: str, database, run, divide: str) -> None:
    query = SqlglotFlowCheckCompiler().compile(BY_NO).queries[CHECK, None]
    for name, number in (("apart", "i"), ("shared", f"i {divide} 3")):
        for statement in rows(number):
            await run(statement)
        took = []
        for _ in range(ROUNDS + 1):
            start = time.perf_counter()
            (row,) = await database.execute_query(query.sql, query.bind())
            took.append(time.perf_counter() - start)
        assert row["most"] == {"apart": 1, "shared": 3}[name], "the grown case is not what it says"
        median = statistics.median(took[1:])
        print(f"{engine}, {name}: most {row['most']}, {median:.3f} s, {'met' if median < 2 else 'NOT MET'}")


async def main() -> None:
    print(f"load average before: {os.getloadavg()[0]:.1f} on {os.cpu_count()} cores")
    duck = BindingDuckDb("postgres")

    async def run(statement: str) -> None:
        duck._connection.execute(statement)

    await timed("DuckDB", duck, run, "//")
    gateway = DatabaseFactory().create(
        DatabaseConfig(
            name="pg", type="postgresql", host=os.environ["WARP_POSTGRES_HOST"],
            port=int(os.environ["WARP_POSTGRES_PORT"]), database=os.environ["WARP_POSTGRES_DATABASE"],
            username=os.environ["WARP_POSTGRES_USER"], password=os.environ["WARP_POSTGRES_PASSWORD"],
        )
    )  # fmt: skip
    await gateway.connect()
    try:
        await timed("PostgreSQL 16", Speaking(gateway), gateway.execute_query, "/")
    finally:
        for table in TABLES:
            await gateway.execute_query(f"DROP TABLE IF EXISTS {table}")
        await gateway.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
