"""Y5: what an equal division along a match costs, by the package's own compiler.

50,000 payments, 150,000 orders, three orders to a reference: the trial's grown case. The
amount and the ``nobodys`` check are timed under ``by_line`` and ``equal``, the median of
ROUNDS rounds taken in turn, after one that is thrown away. With a PostgreSQL in
WARP_POSTGRES_*:

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/equal-match/measure.py

Held to: ``equal`` is at most three times ``by_line``, and under ten seconds.
"""

import asyncio
import os
import statistics
import time
from datetime import datetime

from bench.discovery.worlds import Speaking
from tests.flows.adapters.test_equal_on_match import BY_REF, COLUMNS
from tests.flows.adapters.test_flow_rules import ruled
from tests.flows.support import BindingDuckDb
from truejoin.adapters.outbound.db.factory import DatabaseFactory
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.settings import DatabaseConfig

ROUNDS = 7
TABLES = ("ord", "pay")
ROWS = (
    *(f"CREATE TABLE {table} ({COLUMNS[table]})" for table in TABLES),
    "INSERT INTO ord (id, ref, live, opened_at, sent_at) SELECT i, i / 3, 1, "
    "TIMESTAMP '2026-03-01 09:00', CASE WHEN i % 2 = 0 THEN TIMESTAMP '2026-03-02 09:00' END "
    "FROM generate_series(0, 149999) AS t(i)",
    "INSERT INTO pay (id, amount, on_day, ref) SELECT i, 300, TIMESTAMP '2026-03-03', i "
    "FROM generate_series(0, 49999) AS t(i)",
)


def asked(shared: str) -> list[tuple[str, dict]]:
    flow = ruled(BY_REF, shared=shared)
    amount = SqlglotFlowCompiler().compile(flow).query("amount", "paid")
    check = SqlglotFlowCheckCompiler().compile(flow).queries["nobodys", "paid"]
    return [(amount.sql, amount.bind({"at": datetime(2026, 4, 1)})), (check.sql, check.bind())]


async def timed(engine: str, database) -> None:
    took = {(shared, n): [] for shared in ("by_line", "equal") for n in range(2)}
    said = {}
    for round_ in range(ROUNDS + 1):
        for shared in ("by_line", "equal"):
            for n, (sql, values) in enumerate(asked(shared)):
                start = time.perf_counter()
                said[shared, n] = await database.execute_query(sql, values)
                if round_:
                    took[shared, n].append(time.perf_counter() - start)
    print(engine)
    for n, what in enumerate(("amount", "nobodys")):
        line, even = (statistics.median(took[shared, n]) for shared in ("by_line", "equal"))
        met = "met" if even <= 3 * line and even < 10 else "NOT MET"
        print(f"  {what:<8} by_line {line:.3f} s, equal {even:.3f} s: {even / line:.2f} times, {met}")
    for shared in ("by_line", "equal"):
        stages = {row["stage"]: float(row["amount"]) for row in said[shared, 0]}
        nobodys, whole = map(float, said[shared, 1][0].values())
        print(f"  {shared}: {stages}, {sum(stages.values()):.0f} given, nobody's {nobodys:g}, of {whole:.0f}")


async def main() -> None:
    print(f"load average before: {os.getloadavg()[0]:.1f} on {os.cpu_count()} cores")
    duck = BindingDuckDb("postgres")
    for statement in ROWS:
        duck._connection.execute(statement.replace("i / 3", "i // 3"))
    await timed("DuckDB", duck)
    gateway = DatabaseFactory().create(
        DatabaseConfig(
            name="pg", type="postgresql", host=os.environ["WARP_POSTGRES_HOST"],
            port=int(os.environ["WARP_POSTGRES_PORT"]), database=os.environ["WARP_POSTGRES_DATABASE"],
            username=os.environ["WARP_POSTGRES_USER"], password=os.environ["WARP_POSTGRES_PASSWORD"],
        )
    )  # fmt: skip
    await gateway.connect()
    try:
        for table in TABLES:
            await gateway.execute_query(f"DROP TABLE IF EXISTS {table}")
        for statement in (*ROWS, *(f"ANALYZE {table}" for table in TABLES)):
            await gateway.execute_query(statement)
        await timed("PostgreSQL 16", Speaking(gateway))
    finally:
        for table in TABLES:
            await gateway.execute_query(f"DROP TABLE IF EXISTS {table}")
        await gateway.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
