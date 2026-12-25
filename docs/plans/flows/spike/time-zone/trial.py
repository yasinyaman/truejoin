"""The thresholds of THRESHOLDS.md: the same records on the business's clock and on UTC's.

    PYTHONPATH=. .venv/bin/python docs/plans/flows/spike/time-zone/trial.py

Needs a PostgreSQL at SCREEN_PG (127.0.0.1:5544) with the made-up account flows/flows. Its
databases (tz_*) are dropped at the end.
"""

from __future__ import annotations

import asyncio
import importlib.util
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import asyncpg
import sqlglot
from sqlglot import exp

from tests.flows.adapters.test_places import PLACES
from tests.flows.support import load_world, weekly
from truejoin.adapters.outbound.db.factory import DatabaseFactory
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.sqlglot_flow import FlowWriter, SqlglotFlowCompiler
from truejoin.application.settings import DatabaseConfig

ROOT = Path(__file__).parents[5]


def script(path: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "docs/plans/flows/spike" / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


serve = script("screen/serve.py", "serve")
ZONES = {"Europe/Istanbul": 0, "Europe/Berlin": -75}  # days moved: June to mid April
HOURS = (0, -8, -7, 15)
SOURCES = ("U1", "U2", "Z")
WAYS = ("today", "S", "W", "M", "N")
as_it_is = FlowWriter._moment


def writing(zone: str, aware: bool, dates: set[str], midnight_stays: bool):
    """``_moment`` with a column that has a time read on the business's clock."""

    def moment(self, column: str, alias: str):
        cast = as_it_is(self, column, alias)
        if column.lower() in dates:
            return cast
        raw = cast.this.copy()
        if not aware:
            raw = exp.AtTimeZone(this=cast.copy(), zone=exp.Literal.string("UTC"))
        there = exp.AtTimeZone(this=raw, zone=exp.Literal.string(zone))
        if not midnight_stays:
            return there
        return exp.Case(
            ifs=[exp.If(this=sqlglot.condition("a = b", dialect="postgres").transform(
                lambda n: n if not isinstance(n, exp.Column) else (
                    exp.cast(cast.copy(), "TIME") if n.name == "a" else sqlglot.parse_one("CAST('00:00' AS TIME)", dialect="postgres"))),
                true=cast)],
            default=there,
        )

    return moment


async def raw(database: str, *statements: str) -> None:
    conn = await asyncpg.connect(host=serve.HOST, port=int(serve.PORT), user="flows", password="flows", database=database)
    for one in statements:
        await conn.execute(one)
    await conn.close()


async def columns(database: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    conn = await asyncpg.connect(host=serve.HOST, port=int(serve.PORT), user="flows", password="flows", database=database)
    found = await conn.fetch("SELECT table_name t, column_name c, data_type d FROM information_schema.columns WHERE table_schema = 'public'")
    await conn.close()
    return ([(r["t"], r["c"]) for r in found if r["d"].startswith("timestamp")], [(r["t"], r["c"]) for r in found if r["d"] == "date"])


def gateway(database: str):
    return DatabaseFactory.create(
        DatabaseConfig(name="t", type="postgresql", host=serve.HOST, port=int(serve.PORT), database=database, username="flows", password="flows", options={"ssl": False})
    )


async def answers(database: str, flows, end: datetime, bind=lambda at: at, moment=as_it_is) -> dict:
    """Every row of every figure, by what was asked."""
    FlowWriter._moment = moment
    source, said = gateway(database), {}
    await source.connect()
    try:
        windows = [(end - timedelta(days=n + 1), end - timedelta(days=n)) for n in range(8)]
        for flow in flows:
            for by in ("stage", "place") if flow.says_places else ("stage",):
                compiled = SqlglotFlowCompiler().compile(flow, by=by)
                for start, until in windows:
                    given = {"at": bind(until), "from": bind(start), "to": bind(until)}
                    for figure in compiled.queries:
                        query = compiled.query(*figure)
                        rows = await source.execute_query(query.sql, query.bind({k: given[k] for k in query.takes}))
                        said[flow.name, by, "day", until, figure] = Counter(str(sorted(r.items())) for r in rows)
                if compiled.without:
                    continue
                weeks = weekly(end, 8)
                past = SqlglotFlowCompiler().history(flow, 8, by)
                rows = await source.execute_query(past.query.sql, past.bind([(bind(a), bind(b)) for a, b in weeks]))
                said[flow.name, by, "weeks", end, "history"] = Counter(str(sorted(r.items())) for r in rows)
    finally:
        FlowWriter._moment = as_it_is
        await source.disconnect()
    return said


def apart(one: dict, other: dict) -> tuple[int, int]:
    assert one.keys() == other.keys()
    return sum(((one[k] - other[k]) + (other[k] - one[k])).total() for k in one), sum(v.total() for v in one.values())


async def right() -> None:
    for name in ("tedarik", "musteri", "mixed"):
        await right_of(name)


async def right_of(world_name: str) -> None:
        differ, rows, hit = defaultdict(int), defaultdict(int), defaultdict(Counter)
        if world_name == "mixed":
            grown = script("sameday/measure.py", "sameday")
            said, flows = [s.replace(str(grown.RECORDS), "3000") for s in grown.GROWN_ROWS], [grown.GROWN]
            assert said != list(grown.GROWN_ROWS)
        else:
            world = load_world(world_name)
            said = [sqlglot.transpile(s, read=world.dialect, write="postgres")[0] for s in world.statements]
            flows = [read_flow(serve.certifiable(f, PLACES[world_name] if f is world.flow else {}, {}), "x") for f in world.flows.values()]
        for zone, days in ZONES.items():
            end = datetime(2026, 7, 1) + timedelta(days=days)
            for hours in HOURS:
                await serve.database("tz_own", said)
                timed, dated = await columns("tz_own")
                await raw("tz_own", *[f'UPDATE "{t}" SET "{c}" = "{c}" + INTERVAL \'{days} days {hours} hours\'' for t, c in timed], *[f'UPDATE "{t}" SET "{c}" = "{c}" + {days}' for t, c in dated])
                true = await answers("tz_own", flows, end)
                local, dates = ZoneInfo(zone), {c.lower() for _, c in dated}
                to_utc = lambda at: at.replace(tzinfo=local).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)  # noqa: B023, E731
                for source in SOURCES:
                    name = f"tz_{source.lower()}"
                    await raw("flows", f"DROP DATABASE IF EXISTS {name} WITH (FORCE)", f"CREATE DATABASE {name} TEMPLATE tz_own", f"ALTER DATABASE {name} SET timezone TO 'UTC'")
                    change = {
                        "U1": f'UPDATE "{{t}}" SET "{{c}}" = "{{c}}" AT TIME ZONE \'{zone}\' AT TIME ZONE \'UTC\'',
                        "U2": f'UPDATE "{{t}}" SET "{{c}}" = "{{c}}" AT TIME ZONE \'{zone}\' AT TIME ZONE \'UTC\' WHERE "{{c}}"::time <> \'00:00\'',
                        "Z": f'ALTER TABLE "{{t}}" ALTER "{{c}}" TYPE timestamptz USING "{{c}}" AT TIME ZONE \'{zone}\'',
                    }[source]
                    await raw(name, *[change.format(t=t, c=c) for t, c in timed])
                    for way in WAYS:
                        if way == "S":
                            await raw("flows", f"ALTER DATABASE {name} SET timezone TO '{zone}'")
                        got = await answers(
                            name, flows, end,
                            to_utc if way == "W" else (lambda at: at),
                            writing(zone, source == "Z", dates, way == "N") if way in "MN" else as_it_is,
                        )
                        if way == "S":
                            await raw("flows", f"ALTER DATABASE {name} SET timezone TO 'UTC'")
                        n, of = apart(true, got)
                        differ[way, source] += n
                        rows[way, source] += of
                        if n:
                            hit[way, source][f"{zone[7:]} {hours:+d}h"] += n
        print(f"T1  rows that differ from the business's own clock, of {rows['M', 'U1']} in {world_name} (2 zones, 4 hours):")
        for way in WAYS:
            print(f"      {way:6s}" + "   ".join(f"{s}: {differ[way, s]:5d}" for s in SOURCES) + "    " + "; ".join(f"{s} {dict(hit[way, s])}" for s in SOURCES if hit[way, s]))


async def cost() -> None:
    grown = script("sameday/measure.py", "sameday")
    await serve.database("tz_own", list(grown.GROWN_ROWS))
    timed, dated = await columns("tz_own")
    source = gateway("tz_own")
    await source.connect()
    times = defaultdict(list)
    for _ in range(6):
        for way in ("today", "M", "N"):
            FlowWriter._moment = as_it_is if way == "today" else writing("Europe/Istanbul", False, {c.lower() for _, c in dated}, way == "N")
            compiled = SqlglotFlowCompiler().compile(grown.GROWN)
            FlowWriter._moment = as_it_is
            start = time.perf_counter()
            assert compiled.whole is not None
            await source.execute_query(compiled.whole.query.sql, compiled.whole.query.bind({k: grown.GIVEN[k] for k in compiled.whole.query.takes}))
            times[way].append(time.perf_counter() - start)
    await source.disconnect()
    own = statistics.median(times["today"][1:])
    for way in ("M", "N"):
        took = statistics.median(times[way][1:])
        print(f"T3  {way}: {took:.2f} s against {own:.2f} s, {took / own:.2f} times ({'held' if took <= 1.25 * own else 'NOT HELD'}: 1.25)")


async def main() -> None:
    try:
        await right()
        await cost()
    finally:
        for name in ("own", "u1", "u2", "z"):
            await raw("flows", f"DROP DATABASE IF EXISTS tz_{name} WITH (FORCE)")


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
