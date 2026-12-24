"""Which fall-back is worth remembering: every one (today), a time-out only (A), or whatever
was waited for a second or longer (B). Thresholds: THRESHOLDS.md beside this, written first.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/fallback-kinds/trial.py

The package's code is not changed: the rule is written here, around the one place that asks
the one statement (``Flows._asked``). The source's four states stand in that statement's
place; the harness (the grown case, the flow, the read) is the earlier trial's
(``spike/fallback-memory/trial.py``). Real PostgreSQL 16 on 127.0.0.1:5544, a made-up account.
"""

from __future__ import annotations

import asyncio
import importlib.util
import statistics
import sys
import tempfile
import time
from dataclasses import fields, replace
from pathlib import Path

import asyncpg

spec = importlib.util.spec_from_file_location(
    "fb_trial", Path("docs/plans/flows/spike/fallback-memory/trial.py")
)
t = importlib.util.module_from_spec(spec)
sys.modules["fb_trial"] = t
spec.loader.exec_module(t)

from truejoin.application.flows.service import Flows, _figures  # noqa: E402
from truejoin.ports.flow_sql import FlowQuery  # noqa: E402

AGAIN = 4
WORTH = 1.0  # rule B: a failure waited for this long is remembered
CUT_AFTER, LOST_AFTER = 1.2, 0.3
STATES = {
    "a": FlowQuery("SELECT pg_sleep(60) AS figure", ("figure",)),  # never ends
    "b": FlowQuery("SELECT 1/0 AS figure", ("figure",)),  # fails at once
    "c": FlowQuery("SELECT pg_sleep(61) AS figure", ("figure",)),  # the server ends it
    "d": FlowQuery("SELECT pg_sleep(62) AS figure", ("figure",)),  # its connection is lost
}
WORDS = {
    "a": "never ends (the service's patience runs out)",
    "b": "fails at once",
    "c": f"ended by the server after {CUT_AFTER} s",
    "d": f"its connection lost after {LOST_AFTER} s",
}
RULES = {
    "today": lambda error, took: True,
    "A": lambda error, took: isinstance(error, TimeoutError),
    "B": lambda error, took: isinstance(error, TimeoutError) or took >= WORTH,
}
ok = True


def verdict(name: str, held: bool, words: str) -> None:
    global ok
    ok &= held
    print(f"{name} {'held' if held else 'NOT HELD'}: {words}")


class Ruled(Flows):
    """The service, remembering a fall-back by ``rule``; ``state`` is what is wrong at the source."""

    def begin(self, rule: str) -> Ruled:
        for name, value in (
            ("rule", rule), ("state", None), ("fell", {}), ("seen", []), ("failed", []),
            ("never_whole", False),
        ):  # fmt: skip
            object.__setattr__(self, name, value)
        return self

    def set(self, **what) -> None:
        for name, value in what.items():
            object.__setattr__(self, name, value)

    async def _asked(self, flow, by, ask, least, database):
        key = (database, flow.definition, by)
        since = self.fell.get(key)
        if self.never_whole or (since is not None and time.monotonic() - since < t.REMEMBERED):
            return await _figures(flow, by, ask, least)
        whole = ask
        if self.state is not None:
            compiled = replace(ask.compiled, whole=replace(ask.compiled.whole, query=STATES[self.state]))
            whole = replace(ask, compiled=compiled)
        self.seen.append("tried")
        start = time.monotonic()
        side = asyncio.create_task(ended_by_the_server(self.state))
        try:
            figures = await _figures(flow, by, await whole.at_once(), least)
            self.fell.pop(key, None)
            return figures
        except Exception as error:
            took = time.monotonic() - start
            self.failed.append((type(error).__name__, took))
            if RULES[self.rule](error, took):
                self.fell[key] = time.monotonic()
            self.seen.append("fell back")
        finally:
            await side
        return await _figures(flow, by, ask, least)


async def ended_by_the_server(state: str | None) -> None:
    """What a statement_timeout (c) or a lost connection (d) does, from a side connection."""
    if state not in ("c", "d"):
        return
    await asyncio.sleep(CUT_AFTER if state == "c" else LOST_AFTER)
    call = "pg_cancel_backend" if state == "c" else "pg_terminate_backend"
    mark = STATES[state].sql.split(" AS ")[0].removeprefix("SELECT ")
    side = await asyncpg.connect(database=t.NAME, **t.PG)
    try:
        await side.execute(
            f"SELECT {call}(pid) FROM pg_stat_activity "
            f"WHERE pid <> pg_backend_pid() AND state = 'active' AND query LIKE '%{mark}%'"
        )
    finally:
        await side.close()


async def measured(folder: str) -> None:
    settings = t.Settings(
        databases=[{
            "name": "grown", "type": "postgresql", "host": t.PG["host"], "port": t.PG["port"],
            "database": t.NAME, "username": t.PG["user"], "password": t.PG["password"],
        }],
        settings={"flows": {"storage_path": folder}},
    )  # fmt: skip
    made = t.build_container(settings).flows
    try:
        await made.certify(t.FLOW, "grown", by="trial")
    except t.FlowBlockedError as stopped:
        await made.certify(
            t.FLOW, "grown", by="trial", accepted=frozenset(r.name for r in stopped.blocking)
        )

    def service(rule: str) -> Ruled:
        given = {one.name: getattr(made, one.name) for one in fields(Flows) if one.init}
        return Ruled(**{**given, "query_seconds": t.PATIENCE}).begin(rule)

    figures: set[str] = set()

    async def read(flows: Ruled) -> t.Read:
        one = await t.read(flows)
        figures.add(one.figures)
        return one

    warm = service("today")
    await read(warm)
    warm.set(never_whole=True)
    plain = statistics.median([(await read(warm)).took for _ in range(5)])
    warm.set(never_whole=False)
    whole = statistics.median([(await read(warm)).took for _ in range(3)])
    print(f"a statement a figure, the one statement never tried: {plain:.2f} s (median of 5)")
    print(f"the one statement: {whole:.2f} s (median of 3); patience {t.PATIENCE} s, remembered {t.REMEMBERED} s\n")
    bound = t.TIMES * plain

    kinds: dict[str, tuple[str, float]] = {}
    lasting: dict[tuple[str, str], list[t.Read]] = {}
    after: dict[tuple[str, str], t.Read] = {}
    once: dict[tuple[str, str], t.Read] = {}
    for rule in RULES:
        print(f"rule {rule}")
        for state in STATES:
            flows = service(rule)
            flows.set(state=state)
            three = [await read(flows) for _ in range(3)]
            kinds.setdefault(state, flows.failed[0])
            flows.set(state=None)
            well = await read(flows)
            lasting[rule, state], after[rule, state] = three, well
            print(f"   {state} lasting: {'; '.join(map(str, three))}   then well: {well}")
        for state in ("b", "d"):
            flows = service(rule)
            flows.set(state=state)
            first = await read(flows)
            flows.set(state=None)
            once[rule, state] = await read(flows)
            print(f"   {state} once:    {first}   then well: {once[rule, state]}")

    print("\nwhat arrives where the fall-back is decided")
    for state, (kind, took) in kinds.items():
        print(f"   {state} {WORDS[state]}: {kind} after {took:.2f} s")
    verdict(
        "K1",
        kinds["a"][0] == "TimeoutError"
        and kinds["a"][1] >= t.PATIENCE
        and all(kinds[s][0] != "TimeoutError" for s in "bcd"),
        "; ".join(f"{s} {k} {took:.2f} s" for s, (k, took) in kinds.items()),
    )
    waited = [s for s in STATES if kinds[s][1] >= WORTH]
    print(f"   waited for {WORTH} s or longer: {', '.join(waited)}")
    for rule in ("A", "B"):
        print(f"\nrule {rule}")
        verdict(
            "K2",
            once[rule, "b"].way == "whole" and once["today", "b"].way == "apart",
            f"after one failure at once, the source well: {once[rule, 'b']} (today: {once['today', 'b']})",
        )
        slow = {
            s: lasting[rule, s][1:]
            for s in waited
            if not all(r.way == "apart" and r.took <= bound for r in lasting[rule, s][1:])
        }
        verdict(
            "K3",
            not slow,
            "second and third reads, "
            + "; ".join(f"{s}: {', '.join(map(str, lasting[rule, s][1:]))}" for s in waited)
            + f" (bound {bound:.2f} s)",
        )
        cheap = lasting[rule, "b"]
        verdict(
            "K4",
            all(r.way == "fell back" and r.took <= bound for r in cheap),
            f"b lasting: {', '.join(map(str, cheap))} (bound {bound:.2f} s)",
        )
        verdict(
            "K5",
            once[rule, "d"].way == "whole",
            f"after a lost connection the read gave its figures; then well: {once[rule, 'd']}",
        )
    print()
    verdict("K6", len(figures) == 1, f"{len(figures)} different figures over every read")

    # -- The second count, added after the first run and not a threshold written before it.
    # The first run's bound stood on a service that had read many times; the reads it was
    # held against were the second and third of a service just made, which take longer
    # whatever the rule (the first run's "today" rows show it). Here like is held to like:
    # the second and third reads of services just made, several of each, by their median.
    print(f"\nthe second count (added after the first run): {AGAIN} services just made of each")

    async def young(rule: str, **what) -> tuple[list[float], set[str]]:
        took: list[float] = []
        ways: set[str] = set()
        for _ in range(AGAIN):
            flows = service(rule)
            flows.set(**what)
            for one in [await read(flows) for _ in range(3)][1:]:
                took.append(one.took)
                ways.add(one.way)
        return took, ways

    base, _ = await young("today", never_whole=True)
    middle = statistics.median(base)
    print(
        f"   a statement a figure, second and third reads: median {middle:.2f} s "
        f"(from {min(base):.2f} to {max(base):.2f}); bound {t.TIMES * middle:.2f} s"
    )
    for rule in ("A", "B"):
        for name, state, way in (("K3", "a", "apart"), ("K3", "c", "apart"), ("K4", "b", "fell back")):
            took, ways = await young(rule, state=state)
            here = statistics.median(took)
            held = ways == {way} and here <= t.TIMES * middle
            print(
                f"   rule {rule} {name} {state}: {'held' if held else 'NOT HELD'}: {', '.join(sorted(ways))}; "
                f"median {here:.2f} s (from {min(took):.2f} to {max(took):.2f})"
            )
    verdict("K6", len(figures) == 1, f"{len(figures)} different figures over every read, the second count's too")


async def main() -> None:
    owner = await asyncpg.connect(database="flows", **t.PG)
    await owner.execute(f"DROP DATABASE IF EXISTS {t.NAME}")
    await owner.execute(f"CREATE DATABASE {t.NAME}")
    try:
        grown = await asyncpg.connect(database=t.NAME, **t.PG)
        version = (await grown.fetchval("SHOW server_version")).split()[0]
        print(f"{t.SIZE} records, PostgreSQL {version}")
        for statement in t.GROWN_ROWS:
            await grown.execute(
                statement.replace(f"generate_series(1, {t.RECORDS})", f"generate_series(1, {t.SIZE})")
            )
        for table in ("grown", "grown_log"):
            await grown.execute(f"ANALYZE {table}")
        await grown.close()
        with tempfile.TemporaryDirectory() as folder:
            await measured(folder)
    finally:
        await owner.execute(f"DROP DATABASE IF EXISTS {t.NAME} WITH (FORCE)")
        await owner.close()
    print("\nall held" if ok else "\nNOT ALL HELD")


asyncio.run(main())
