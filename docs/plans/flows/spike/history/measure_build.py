"""A history of eight weeks as built: ``Flows.history`` timed, and held to ``Flows.read``.

Run from the checkout, with nothing else running:
``PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/history/measure_build.py``
(a PostgreSQL 16 on 127.0.0.1:5544 with the sample account ``flows``, which may create a
database). The threshold is H2 of ``THRESHOLDS.md``, written before anything was measured:
eight weeks within 3 seconds at 50,000 records and within 10 at 200,000.

What is timed is the service as the product builds it: the kept flow looked up, a connection,
the look at the tables, the one statement, letting go. The first history is thrown away: the
statement is written in it. The grown case is ``spike/sameday/measure.py``'s, and four times it.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import statistics
import tempfile
import time

import asyncpg

from docs.plans.flows.spike.sameday.measure import GROWN, GROWN_ROWS, RECORDS
from truejoin.application.flows.service import FlowBlockedError
from truejoin.application.settings import Settings
from truejoin.bootstrap import build_container

PG = {"host": "127.0.0.1", "port": 5544, "user": "flows", "password": "flows"}  # made-up account
NAME = "history_build"
END = dt.datetime(2026, 7, 1)
#: Within how many seconds, by how many records.
WITHIN = {50_000: 3.0, 200_000: 10.0}


class Heard(logging.Handler):
    """Every warning of the service, by its words: they hold no SQL and no value."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.said: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.said.append(record.getMessage())


async def measured(folder: str, records: int, heard: Heard) -> str:
    settings = Settings(
        databases=[
            {
                "name": "grown", "type": "postgresql", "host": PG["host"], "port": PG["port"],
                "database": NAME, "username": PG["user"], "password": PG["password"],
            }
        ],
        # Every figure is given: two numbers held back would be the same whatever they are.
        settings={"flows": {"storage_path": folder, "min_group": 1}},
    )  # fmt: skip
    flows = build_container(settings).flows
    assert flows is not None
    try:
        await flows.certify(GROWN, "grown", by="trial")
    except FlowBlockedError as stopped:  # made-up rows: what they stop is no matter here
        names = frozenset(result.name for result in stopped.blocking)
        print(f"  certified past: {', '.join(sorted(names))}")
        await flows.certify(GROWN, "grown", by="trial", accepted=names)

    await flows.history(GROWN.name, "grown", END)
    rounds = []
    for _ in range(3):
        start = time.perf_counter()
        past = await flows.history(GROWN.name, "grown", END)
        rounds.append(time.perf_counter() - start)
    took = statistics.median(rounds)
    said = ", ".join(f"{one:.2f}" for one in rounds)
    print(f"  eight weeks, Flows.history        {took:6.2f} s   ({said})")

    same, compared, start = True, 0, time.perf_counter()
    for one in past.moments:
        read = (await flows.read(GROWN.name, "grown", one.start, one.end)).figures
        for figure in ("counted", "stock", "inflow"):
            here, there = getattr(one, figure), getattr(read, figure)
            compared += 1 if figure == "counted" else len(here)
            if here != there:
                same = False
                print(f"  NOT THE SAME: {figure} at {one.end:%Y-%m-%d}: {here} against {there}")
    print(
        f"  the same weeks, Flows.read x {len(past.moments)}    {time.perf_counter() - start:6.2f} s   (one round)"
    )
    print(f"  the same figures: {same} ({compared} compared, {past.count} in the history)")
    last = past.moments[-1]
    print(
        f"  the last moment counts {last.counted.value}, stock {[int(g.value) for g in last.stock.values()]}"
    )
    print(f"  warnings: {heard.said or 'none'}")
    verdict = "held" if took <= WITHIN[records] and same else "NOT HELD"
    return f"{records} records within {WITHIN[records]:.0f} s: {verdict} ({took:.2f} s)"


async def main() -> None:
    heard, verdicts = Heard(), []
    logging.getLogger("truejoin.application.flows.service").addHandler(heard)
    owner = await asyncpg.connect(database="flows", **PG)
    try:
        for records in WITHIN:
            heard.said.clear()
            await owner.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
            await owner.execute(f"CREATE DATABASE {NAME}")
            grown = await asyncpg.connect(database=NAME, **PG)
            for statement in GROWN_ROWS:
                series = f"generate_series(1, {RECORDS})"
                await grown.execute(statement.replace(series, f"generate_series(1, {records})"))
            for table in ("grown", "grown_log"):
                await grown.execute(f"ANALYZE {table}")
            rows = [
                await grown.fetchval(f"SELECT COUNT(*) FROM {t}") for t in ("grown", "grown_log")
            ]
            assert rows[0] == records
            version = (await grown.fetchval("SHOW server_version")).split()[0]
            print(f"{records} records, {rows[1]} log rows, PostgreSQL {version}")
            await grown.close()
            with tempfile.TemporaryDirectory() as folder:
                verdicts.append(await measured(folder, records, heard))
    finally:
        await owner.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
        await owner.close()
    print("threshold H2, eight weeks through the service:")
    for verdict in verdicts:
        print(f"  {verdict}")


if __name__ == "__main__":
    asyncio.run(main())
