"""One statement a read against a statement a figure, as built: ``Flows.read`` timed both ways.

Run from the checkout, with nothing else running:
``PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/single/measure_build.py``
(a PostgreSQL 16 on 127.0.0.1:5544 with the sample account ``flows``, which may create a
database). The threshold is S1 of ``THRESHOLDS.md``, written before anything was measured: the
first image, every figure of the last 30 days, within 2 seconds at 50,000 records.

What is timed is the service as the product builds it: the kept flow looked up, a connection,
the look at the tables, the figures, letting go. The flow's statements are written before (the
first read of a way is thrown away). The grown case is ``spike/sameday/measure.py``'s.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import statistics
import tempfile
import time
from pathlib import Path

import asyncpg

from docs.plans.flows.spike.sameday.measure import GROWN, GROWN_ROWS, RECORDS
from truejoin.adapters.outbound import sqlglot_flow
from truejoin.application.flows.service import FlowBlockedError
from truejoin.application.settings import Settings
from truejoin.bootstrap import build_container

PG = {"host": "127.0.0.1", "port": 5544, "user": "flows", "password": "flows"}  # made-up account
NAME = "single_build"
END = dt.datetime(2026, 7, 1)
START = END - dt.timedelta(days=30)
WITHIN = 2.0


class Heard(logging.Handler):
    """Every warning of the service: a read that fell back would time the other way."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.said: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.said.append(record.getMessage())


async def measured(folder: str) -> None:
    settings = Settings(
        databases=[
            {
                "name": "grown", "type": "postgresql", "host": PG["host"], "port": PG["port"],
                "database": NAME, "username": PG["user"], "password": PG["password"],
            }
        ],
        settings={"flows": {"storage_path": folder}},
    )  # fmt: skip
    flows = build_container(settings).flows
    assert flows is not None
    heard = Heard()
    logging.getLogger("truejoin.application.flows.service").addHandler(heard)
    try:
        await flows.certify(GROWN, "grown", by="trial")
    except FlowBlockedError as stopped:  # made-up rows: what they stop is no matter here
        names = frozenset(result.name for result in stopped.blocking)
        print(f"certified past: {', '.join(sorted(names))}")
        await flows.certify(GROWN, "grown", by="trial", accepted=names)

    async def read():
        return (await flows.read(GROWN.name, "grown", START, END)).figures

    took, said = {}, {}
    for way, engines in (("a statement a figure", ()), ("one statement", ("postgres",))):
        sqlglot_flow.READS_WHOLE = frozenset(engines)
        flows.statements.keep_only([])
        said[way] = await read()
        rounds = []
        for _ in range(3):
            start = time.perf_counter()
            await read()
            rounds.append(time.perf_counter() - start)
        took[way] = statistics.median(rounds)
        print(f"  {way:<22}{took[way]:6.2f} s   ({', '.join(f'{r:.2f}' for r in rounds)})")
    apart, one = took.values()
    print(f"  one statement takes {one / apart:.2f} of the other")
    print(f"  the same figures: {len({repr(figures) for figures in said.values()}) == 1}")
    print(f"  warnings (a read that fell back): {len(heard.said)}")
    verdict = "held" if one <= WITHIN else "NOT HELD"
    print(f"threshold: the first image within {WITHIN:.0f} s at {RECORDS} records: {verdict} ({one:.2f} s)")


async def main() -> None:
    owner = await asyncpg.connect(database="flows", **PG)
    await owner.execute(f"DROP DATABASE IF EXISTS {NAME}")
    await owner.execute(f"CREATE DATABASE {NAME}")
    try:
        grown = await asyncpg.connect(database=NAME, **PG)
        print(f"{RECORDS} records, {(await grown.fetchval('SHOW server_version')).split()[0]}")
        for statement in GROWN_ROWS:
            await grown.execute(statement)
        for table in ("grown", "grown_log"):
            await grown.execute(f"ANALYZE {table}")
        kind = await grown.fetchval(
            "SELECT pg_typeof(a) FROM (SELECT CAST(NULL AS DECIMAL(1, 0)) AS a UNION ALL "
            "SELECT CAST(NULL AS DECIMAL(1, 0)) UNION ALL SELECT CAST(1 AS REAL)) q LIMIT 1"
        )
        print(f"a REAL amount beside the empty ones stays {kind}")
        await grown.close()
        with tempfile.TemporaryDirectory() as folder:
            await measured(folder)
    finally:
        await owner.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
        await owner.close()


if __name__ == "__main__":
    asyncio.run(main())
