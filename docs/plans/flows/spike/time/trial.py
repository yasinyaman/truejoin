"""Buckets of days and of calendar months, tried before they are built.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/time/trial.py [--timing]

Thresholds: THRESHOLDS.md beside this, written first. The package's code is not changed: a
month's arithmetic is written here, and the windows are bound to a history's statement as it
is today. Without ``--timing``: the two sample worlds on DuckDB, as the tests ask them. With
it: the grown case on a real PostgreSQL 16 (127.0.0.1:5544, a made-up account), to be run with
nothing else running.
"""

from __future__ import annotations

import asyncio
import calendar
import statistics
import sys
import tempfile
import time
from datetime import datetime, timedelta
from itertools import pairwise
from pathlib import Path

from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.support import Served, history_as_apart, load_world, moment_of

ok = True
Window = tuple[datetime, datetime]


def verdict(name: str, held: bool, words: str) -> None:
    global ok
    ok &= held
    print(f"{name} {'held' if held else 'NOT HELD'}: {words}")


# -- the proposal: a month back, and the windows of a unit ----------------------------------


def months_back(end: datetime, months: int) -> datetime:
    """``end`` so many calendar months earlier: the same day, or the month's last where it has none."""
    year, month = divmod(end.year * 12 + end.month - 1 - months, 12)
    return end.replace(year=year, month=month + 1, day=min(end.day, calendar.monthrange(year, month + 1)[1]))


def windows(end: datetime, count: int, unit: str, every: int = 1) -> list[Window]:
    """``count`` windows one after another, the last up to ``end``; each from ``end`` itself."""
    if unit == "months":
        ends = [months_back(end, every * back) for back in range(count, -1, -1)]
    else:
        ends = [end - timedelta(days=every * back) for back in range(count, -1, -1)]
    return list(pairwise(ends))


def day(text: str) -> datetime:
    return datetime.fromisoformat(text)


# -- T1 ---------------------------------------------------------------------------------------

BY_HAND = {
    "2026-03-31": ["2026-02-28", "2026-01-31", "2025-12-31"],
    "2024-03-31": ["2024-02-29"],
    "2026-07-01": ["2026-06-01", "2026-05-01"],
    "2026-03-30": ["2026-02-28", "2026-01-30"],
    "2026-01-15": ["2025-12-15"],
}


def t1() -> None:
    wrong = [
        f"{end} - {n}: {months_back(day(end), n):%Y-%m-%d}, by hand {want}"
        for end, wanted in BY_HAND.items()
        for n, want in enumerate(wanted, 1)
        if months_back(day(end), n) != day(want)
    ]
    clock = months_back(day("2026-06-30 21:00:00"), 1) == day("2026-05-30 21:00:00")
    whole = True
    for end in ("2026-03-31", "2026-07-01", "2024-12-31 21:00:00", "2026-08-30"):
        found = windows(day(end), 53, "months")
        whole &= all(a[1] == b[0] for a, b in pairwise(found)) and all(a < b for a, b in found) and found[-1][1] == day(end)
    verdict("T1", not wrong and clock and whole, f"{sum(map(len, BY_HAND.values()))} cases by hand: {len(wrong)} wrong; the hour is kept: {clock}; 53 months back from four ends follow one another with no gap: {whole}" + ("; " + "; ".join(wrong) if wrong else ""))


# -- T2, T3, T5: the worlds on DuckDB -----------------------------------------------------------


def without_none(figures: dict[str, int]) -> dict[str, int]:
    return {name: count for name, count in figures.items() if count}


async def worlds() -> None:
    # T2: the customer world keeps the business's own clock
    with tempfile.TemporaryDirectory() as tmp:
        served = Served(Path(tmp), "musteri", least=1)
        world = load_world("musteri")
        flow, hand = world.flows["lead-to-payment"], world.expected
        june, may = reversed(windows(day(hand["moments"]["as_of"]), 2, "months"))
        wrong = []
        for name, window, at in (("june", june, "as_of"), ("may", may, "june_start")):
            got = await moment_of(served.database, flow, window)
            if without_none(got["inflow"]) != without_none(hand["inflow"]["gives"][name]):
                wrong.append(f"inflow {name}")
            if without_none(got["stock"]) != without_none(hand["stock"]["gives"][at]):
                wrong.append(f"stock at {at}")
            if got["counted"][""] != hand["counted"]["gives"][at]:
                wrong.append(f"counted at {at}")
        verdict("T2", not wrong and (june, may) == ((day("2026-06-01"), day("2026-07-01")), (day("2026-05-01"), day("2026-06-01"))), f"two months back from 2026-07-01 are June and May; entries, standing and counted as held by hand: {not wrong} {wrong or ''}")

    # T3: every moment is what its window read apart gives
    sets = {
        "eight days": lambda end: windows(end, 8, "days"),
        "eight months, the end mid-month": lambda end: windows(end.replace(day=15) if end.day < 15 else end, 8, "months"),
        "eight months, the end on a 31st": lambda end: windows(datetime(2026, 7, 31, end.hour), 8, "months"),
        "53 days": lambda end: windows(end, 53, "days"),
    }
    rows, failed = {}, []
    for name, flow_name in (("tedarik", "supply-chain"), ("musteri", "lead-to-payment")):
        with tempfile.TemporaryDirectory() as tmp:
            served = Served(Path(tmp), name, least=1)
            world = load_world(name)
            placed = gathered(world.flows[flow_name], PLACES[name])
            end = day(world.expected["moments"]["as_of"])
            for label, make in sets.items():
                for by in ("stage", "place"):
                    try:
                        rows[name, label, by] = await history_as_apart(served.database, placed, make(end), by)
                    except AssertionError as error:
                        failed.append(f"{name} {label} by {by}: {str(error)[:80]}")
    lengths = sorted({(b - a).days for a, b in sets["eight months, the end on a 31st"](day("2026-07-01"))})
    verdict("T3", not failed and len(rows) == 16, f"{len(rows)} histories, {sum(rows.values())} rows, each the same as its window read apart; the months from a 31st are {lengths} days long" + ("; " + "; ".join(failed) if failed else ""))

    # T5: a database that keeps another clock than the business's
    with tempfile.TemporaryDirectory() as tmp:
        served = Served(Path(tmp), "tedarik", least=1)
        world = load_world("tedarik")
        flow, hand = world.flows["supply-chain"], world.expected
        m = {k: day(v) for k, v in hand["moments"].items()}
        route = windows(m["as_of"], 2, "months")
        own = [(m["may_start"], m["june_start"]), (m["june_start"], m["as_of"])]
        by_own = [without_none((await moment_of(served.database, flow, w))["inflow"]) for w in own]
        by_route = [without_none((await moment_of(served.database, flow, w))["inflow"]) for w in route]
        by_hand = [without_none(hand["inflow"]["gives"][n]) for n in ("may", "june")]
        print(f"   the world's own months begin at {own[0][0]:%m-%d %H:%M} and {own[1][0]:%m-%d %H:%M}; a month back from {m['as_of']:%m-%d %H:%M} is {route[1][0]:%m-%d %H:%M} and two are {route[0][0]:%m-%d %H:%M}")
        print(f"   entries by the world's own months: may {by_own[0]}, june {by_own[1]}")
        print(f"   entries by the route's months:      may {by_route[0]}, june {by_route[1]}")
        verdict("T5", route != own and by_own == by_hand, f"the route's month is the database clock's month, a day off the world's: {route != own}; with the world's own month starts the entries are those held by hand: {by_own == by_hand}; the figures differ here: {by_route != by_own}")


# -- T4: the time, on PostgreSQL ------------------------------------------------------------------


async def timing() -> None:
    import asyncpg

    from docs.plans.flows.spike.history import measure_build as built
    from truejoin.application.flows import service
    from truejoin.application.flows.service import FlowBlockedError
    from truejoin.application.settings import Settings
    from truejoin.bootstrap import build_container

    records, name = 50_000, "time_trial"
    owner = await asyncpg.connect(database="flows", **built.PG)
    await owner.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
    await owner.execute(f"CREATE DATABASE {name}")
    try:
        grown = await asyncpg.connect(database=name, **built.PG)
        for statement in built.GROWN_ROWS:
            await grown.execute(statement.replace(f"generate_series(1, {built.RECORDS})", f"generate_series(1, {records})"))
        for table in ("grown", "grown_log"):
            await grown.execute(f"ANALYZE {table}")
        print(f"{records} records, PostgreSQL {(await grown.fetchval('SHOW server_version')).split()[0]}")
        await grown.close()
        with tempfile.TemporaryDirectory() as folder:
            settings = Settings(
                databases=[{"name": "grown", "type": "postgresql", "host": built.PG["host"], "port": built.PG["port"], "database": name, "username": built.PG["user"], "password": built.PG["password"]}],
                settings={"flows": {"storage_path": folder, "min_group": 1}},
            )  # fmt: skip
            flows = build_container(settings).flows
            try:
                await flows.certify(built.GROWN, "grown", by="trial")
            except FlowBlockedError as stopped:
                await flows.certify(built.GROWN, "grown", by="trial", accepted=frozenset(r.name for r in stopped.blocking))
            its_own = service._windows
            took: dict[str, float] = {}
            for label, unit, every, count in (("eight weeks", "days", 7, 8), ("eight days", "days", 1, 8), ("eight months", "months", 1, 8), ("53 days", "days", 1, 53)):
                service._windows = lambda end, _e, _c, unit=unit, every=every, count=count: windows(end, count, unit, every)
                await flows.history(built.GROWN.name, "grown", built.END, every=1, count=count)
                rounds = []
                for _ in range(3):
                    start = time.perf_counter()
                    past = await flows.history(built.GROWN.name, "grown", built.END, every=1, count=count)
                    rounds.append(time.perf_counter() - start)
                took[label] = statistics.median(rounds)
                first, last = past.moments[0], past.moments[-1]
                print(f"   {label:13} {took[label]:5.2f} s ({', '.join(f'{r:.2f}' for r in rounds)}); from {first.start:%Y-%m-%d} to {last.end:%Y-%m-%d}; counted at the end {last.counted.value}")
            service._windows = its_own
            weeks = took["eight weeks"]
            verdict("T4", took["eight days"] <= 1.25 * weeks and took["eight months"] <= 1.25 * weeks and took["53 days"] <= 3 * weeks, f"eight days {took['eight days'] / weeks:.2f} and eight months {took['eight months'] / weeks:.2f} times eight weeks (at most 1.25); 53 days {took['53 days'] / weeks:.2f} times (at most 3)")
    finally:
        await owner.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        await owner.close()


if "--timing" in sys.argv:
    asyncio.run(timing())
else:
    t1()
    asyncio.run(worlds())
print("\nall held" if ok else "\nNOT ALL HELD")
