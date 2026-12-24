"""Remembering that a source did not give a whole read in one statement: tried.

Run from the checkout, with nothing else running:
``PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/fallback-memory/trial.py``
(a PostgreSQL 16 on 127.0.0.1:5544 with the made-up sample account ``flows``, which may create
a database). ``THRESHOLDS.md`` was committed before this ran.

Nothing in the package is changed. The service is the product's, and the remembering is wrapped
here around the one place that asks the one statement (``Flows._asked``). A source that never
finishes is a ``pg_sleep`` in that statement's place. The patience is 2 seconds and a fall-back is
remembered for 4, counted from the moment it happened. The grown case is
``spike/sameday/measure.py``'s, at 6,000 records: a statement a figure then takes a second or so.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import statistics
import tempfile
import time
from dataclasses import dataclass, fields, replace
from typing import Any

import asyncpg

from docs.plans.flows.spike.sameday.measure import GROWN, GROWN_ROWS, RECORDS
from tests.flows.adapters.test_places import gathered
from truejoin.application.flows.service import FlowBlockedError, Flows, _Asking
from truejoin.application.settings import Settings
from truejoin.bootstrap import build_container
from truejoin.domain.flows.flow import Flow
from truejoin.ports.flow_sql import FlowQuery

PG = {"host": "127.0.0.1", "port": 5544, "user": "flows", "password": "flows"}  # made-up account
NAME = "fallback_trial"
SIZE = 6_000
PATIENCE, REMEMBERED = 2.0, 4.0
TIMES = 1.25
END = dt.datetime(2026, 7, 1)
START = END - dt.timedelta(days=30)

#: The flow of the measurements, its stages in places so that it has two views, and another
#: definition over the same tables.
FLOW = gathered(GROWN, {"desk": ["new", "open"], "sale": ["quoted", "ordered", "paid"]})
OTHER = Flow.model_validate(GROWN.model_dump(by_alias=True) | {"name": "other", "measures": {}})
NEVER = FlowQuery("SELECT pg_sleep(60) AS figure", ("figure",))

Key = tuple[str, str, str]


class Source:
    """What is wrong at the source: the reads whose one statement it never finishes."""

    def __init__(self) -> None:
        self.never: set[tuple[str, str]] = set()


@dataclass(frozen=True, slots=True)
class Watched(_Asking):
    """What asks the one statement, telling when it was asked for and when it came to nothing."""

    told: Any = None

    async def at_once(self) -> _Asking:
        self.told("tried")
        try:
            # Not super(): a dataclass with slots is made anew, and is not the class this names.
            return await _Asking.at_once(self)
        except Exception:
            self.told("fell back")
            raise


class Trial(Flows):
    """The service, told what is wrong at the source. Remembers a fall-back only when it is to."""

    def begin(self, source: Source, remembers: bool) -> Trial:
        object.__setattr__(self, "source", source)
        object.__setattr__(self, "remembers", remembers)
        object.__setattr__(self, "fell", {})
        object.__setattr__(self, "seen", [])
        return self

    async def _asked(self, flow, by, ask, least, database):
        key: Key = (database, flow.definition, by)
        compiled = ask.compiled
        if (flow.name, by) in self.source.never:
            compiled = replace(compiled, whole=replace(compiled.whole, query=NEVER))
        since = self.fell.get(key)
        if self.remembers and since is not None and time.monotonic() - since < REMEMBERED:
            compiled = replace(compiled, reads_whole=False)

        def told(what: str) -> None:
            self.seen.append(what)
            if what == "fell back":
                self.fell[key] = time.monotonic()

        given = {one.name: getattr(ask, one.name) for one in fields(_Asking)}
        figures = await super()._asked(
            flow, by, Watched(**{**given, "compiled": compiled}, told=told), least, database
        )
        if self.seen[-1:] == ["tried"]:  # and it did not fall back
            self.fell.pop(key, None)
        return figures


@dataclass(frozen=True)
class Read:
    took: float
    way: str  # "whole", "apart" (the one statement not tried) or "fell back"
    figures: str

    def __str__(self) -> str:
        return f"{self.took:5.2f} s {self.way}"


async def read(flows: Trial, flow: Flow = FLOW, by: str = "stage") -> Read:
    flows.seen.clear()
    start = time.perf_counter()
    figures = (await flows.read(flow.name, "grown", START, END, by=by)).figures
    took = time.perf_counter() - start
    way = {(): "apart", ("tried",): "whole", ("tried", "fell back"): "fell back"}[tuple(flows.seen)]
    return Read(took, way, repr(figures))


def verdict(name: str, held: bool, words: str) -> None:
    print(f"   {name}: {'held' if held else 'NOT HELD'} ({words})")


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
    made = build_container(settings).flows
    assert made is not None
    for flow in (FLOW, OTHER):
        try:
            await made.certify(flow, "grown", by="trial")
        except FlowBlockedError as stopped:  # made-up rows: what they stop is no matter here
            names = frozenset(result.name for result in stopped.blocking)
            print(f"{flow.name}: certified past {', '.join(sorted(names))}")
            await made.certify(flow, "grown", by="trial", accepted=names)

    def service(source: Source, remembers: bool) -> Trial:
        given = {one.name: getattr(made, one.name) for one in fields(Flows) if one.init}
        return Trial(**{**given, "query_seconds": PATIENCE}).begin(source, remembers)

    every: dict[tuple[str, str], list[Read]] = {}

    async def noted(flows: Trial, flow: Flow = FLOW, by: str = "stage") -> Read:
        one = await read(flows, flow, by)
        every.setdefault((flow.name, by), []).append(one)
        return one

    views = [(FLOW, "stage"), (FLOW, "place"), (OTHER, "stage")]

    print("\na read of a source that is well")
    well = service(Source(), False)
    whole = []
    for flow, by in views:
        await noted(well, flow, by)  # the statements are written, the pages read
        whole.append(await noted(well, flow, by))
        print(f"   {flow.name} by {by}: {whole[-1]}")
    # A statement a figure, the one statement never tried: remembered from before for good.
    plain_service = service(Source(), True)
    for flow, by in views:
        plain_service.fell["grown", flow.definition, by] = float("inf")
        await noted(plain_service, flow, by)
    rounds = [await noted(plain_service) for _ in range(5)]
    plain = statistics.median(one.took for one in rounds)
    print(f"   grown by stage, the one statement never tried: {', '.join(map(str, rounds))}")
    print(f"   the median, 'plain': {plain:.2f} s")

    def pays(one: Read) -> bool:
        return one.way == "fell back" and one.took >= PATIENCE + plain / TIMES

    print("\nM1 three reads in a row, the one statement never done")
    sick = Source()
    sick.never.add((FLOW.name, "stage"))
    today_service = service(sick, False)
    today = [await noted(today_service) for _ in range(3)]
    print(f"   today:      {', '.join(map(str, today))}")
    keeps = service(sick, True)
    kept = [await noted(keeps) for _ in range(3)]
    print(f"   remembered: {', '.join(map(str, kept))}")
    m1 = all(map(pays, today)) and pays(kept[0])
    m1 = m1 and all(one.way == "apart" and one.took <= TIMES * plain for one in kept[1:])

    print("\nM2 the time passes")

    async def passed() -> None:
        (since,) = keeps.fell.values()
        await asyncio.sleep(max(0.0, since + REMEMBERED - time.monotonic()) + 0.1)

    await passed()
    again = await noted(keeps)
    print(f"   still never done, after the time: {again}")
    sick.never.clear()
    within = await noted(keeps)
    print(f"   the source is well, within the time: {within}")
    await passed()
    after = [await noted(keeps) for _ in range(2)]
    print(f"   and after it, two reads: {', '.join(map(str, after))}")
    print(f"   remembered then: {len(keeps.fell)}")
    m2 = pays(again) and all(one.way == "whole" for one in after) and not keeps.fell

    print("\nM3 one flow's one view never done, the others well")
    sick.never.add((FLOW.name, "stage"))
    one_sick = service(sick, True)
    fallen = await noted(one_sick)
    print(f"   grown by stage: {fallen}")
    others = [await noted(one_sick, flow, by) for flow, by in views[1:]]
    for (flow, by), one in zip(views[1:], others, strict=True):
        print(f"   {flow.name} by {by}: {one}")
    still = await noted(one_sick)
    print(f"   grown by stage again: {still}")

    print("\nM4 a new service, the old one remembering")
    fresh = service(sick, True)
    held_before = len(one_sick.fell)
    first = await noted(fresh)
    print(f"   the old one remembers {held_before}; the new one's first read: {first}")
    m4 = held_before == 1 and pays(first)

    print("\nthe figures")
    same = True
    for (name, by), reads in every.items():
        kinds = len({one.figures for one in reads})
        ways = sorted({one.way for one in reads})
        same = same and kinds == 1
        print(f"   {name} by {by}: {len(reads)} reads ({', '.join(ways)}), {kinds} answer(s)")
    m3 = same and fallen.way == "fell back" and still.way == "apart"
    m3 = m3 and all(one.way == "whole" for one in others)

    print("\nthresholds")
    worst = max(one.took for one in kept[1:])
    verdict(
        "M1",
        m1,
        f"today {', '.join(f'{one.took:.2f}' for one in today)} s; remembered "
        f"{', '.join(f'{one.took:.2f}' for one in kept)} s; the slower of the last two is "
        f"{worst / plain:.2f} times plain, at most {TIMES}",
    )
    verdict("M2", m2, f"tried again {again.took:.2f} s; then {after[0]}, {after[1]}")
    verdict("M3", m3, f"the same figures: {same}; the others: {', '.join(o.way for o in others)}")
    verdict("M4", m4, f"{first}")


async def main() -> None:
    owner = await asyncpg.connect(database="flows", **PG)
    await owner.execute(f"DROP DATABASE IF EXISTS {NAME}")
    await owner.execute(f"CREATE DATABASE {NAME}")
    try:
        grown = await asyncpg.connect(database=NAME, **PG)
        version = (await grown.fetchval("SHOW server_version")).split()[0]
        print(f"{SIZE} records, PostgreSQL {version}; patience {PATIENCE} s, remembered {REMEMBERED} s")
        for statement in GROWN_ROWS:
            await grown.execute(
                statement.replace(f"generate_series(1, {RECORDS})", f"generate_series(1, {SIZE})")
            )
        rows = [await grown.fetchval(f"SELECT count(*) FROM {t}") for t in ("grown", "grown_log")]
        assert rows == [SIZE, 3 * SIZE], rows
        for table in ("grown", "grown_log"):
            await grown.execute(f"ANALYZE {table}")
        await grown.close()
        with tempfile.TemporaryDirectory() as folder:
            await measured(folder)
    finally:
        await owner.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
        await owner.close()


if __name__ == "__main__":
    asyncio.run(main())
