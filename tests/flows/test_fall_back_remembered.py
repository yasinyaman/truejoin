"""A source that did not give a whole read in one statement is not asked for it again at once.

What is remembered is of one database, one definition and one view of it, for ten minutes by
the service's clock. Nothing but the way a read goes, and so how long it takes, depends on it.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.support import EVER, Served, load_world, moments_of
from tests.flows.test_read_at_once import (
    FIGURES,
    METRICS,
    SAID,
    SUPPLY,
    broken,
    figures_asked,
    is_whole,
)
from tests.flows.test_routes import JUNE, Site
from truejoin.application.flows import service
from truejoin.domain.flows.flow import Flow

PLACED = gathered(SUPPLY, PLACES["tedarik"])
WORK = load_world("tedarik").flows["work-orders"]
WINDOW = moments_of(JUNE)
MINUTES = 10


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 24, 9, 0)

    def __call__(self) -> datetime:
        return self.now

    def pass_(self, **time: float) -> None:
        self.now += timedelta(**time)


class Remembering:
    """The service over the supply world, on a clock of the test's own."""

    def __init__(self, folder: Path) -> None:
        self.served, self.clock = Served(folder, "tedarik", least=1), Clock()
        object.__setattr__(self.served.flows, "clock", self.clock)

    async def certified(self, *flows: Flow) -> Remembering:
        for flow in flows:
            await self.served.flows.certify(flow, "tedarik", by="ayse")
        return self

    def fails(self, fails: bool = True) -> None:
        self.served.factory.before = broken if fails else None

    async def tried(self, flow: Flow = PLACED, by="stage", database: str = "tedarik") -> bool:
        """Read once: whether the one statement was asked."""
        asked = len(self.served.database.asked)
        whole = 0
        before = self.served.factory.before

        async def counted(statement: str) -> None:
            nonlocal whole
            whole += is_whole(statement)
            if before is not None:
                await before(statement)

        self.served.factory.before = counted
        try:
            await self.served.flows.read(flow.name, database, WINDOW["from"], WINDOW["to"], by=by)
        finally:
            self.served.factory.before = before
        ways = figures_asked(self.served, asked)
        # Asked once at the most, and the figures one by one unless it gave them.
        assert whole in (0, 1) and (ways == [True] or True not in ways)
        return bool(whole)


@pytest.fixture
def here(tmp_path: Path) -> Remembering:
    return Remembering(tmp_path)


async def test_the_next_read_after_a_fall_back_does_not_try(here: Remembering) -> None:
    await here.certified(PLACED)
    here.fails()
    assert [await here.tried() for _ in range(3)] == [True, False, False]


async def test_it_is_tried_again_when_the_time_has_passed(here: Remembering) -> None:
    await here.certified(PLACED)
    here.fails()
    assert await here.tried()
    here.clock.pass_(minutes=MINUTES, seconds=-1)
    assert not await here.tried()  # and a read that did not try makes the time no longer
    here.clock.pass_(seconds=1)
    assert await here.tried()
    # It failed again: the time starts again.
    here.clock.pass_(minutes=MINUTES, seconds=-1)
    assert not await here.tried()
    here.clock.pass_(seconds=1)
    assert await here.tried()


async def test_a_read_that_is_given_whole_forgets(here: Remembering) -> None:
    await here.certified(PLACED)
    here.fails()
    assert [await here.tried(), await here.tried()] == [True, False]
    here.fails(False)
    assert not await here.tried()  # the source is well, and nobody knows yet
    here.clock.pass_(minutes=MINUTES)
    assert [await here.tried() for _ in range(3)] == [True] * 3


async def test_the_time_is_from_when_it_failed(here: Remembering) -> None:
    await here.certified(PLACED)

    async def slowly(statement: str) -> None:
        if is_whole(statement):
            here.clock.pass_(minutes=2)
        await broken(statement)

    here.served.factory.before = slowly
    assert await here.tried()
    here.clock.pass_(minutes=MINUTES, seconds=-1)
    assert not await here.tried()


async def test_a_clock_set_back_does_not_make_it_longer(here: Remembering) -> None:
    # The service's clock is the machine's: it goes back an hour in autumn.
    await here.certified(PLACED)
    here.fails()
    assert [await here.tried(), await here.tried()] == [True, False]
    here.clock.pass_(hours=-1)
    assert await here.tried()


async def test_another_flow_and_the_other_view_are_tried(here: Remembering) -> None:
    await here.certified(PLACED, WORK)
    here.fails()
    assert [await here.tried(), await here.tried()] == [True, False]
    here.fails(False)
    assert [await here.tried(by="place"), await here.tried(WORK)] == [True, True]
    assert not await here.tried()


async def test_a_flow_that_says_no_place_has_one_view(here: Remembering) -> None:
    # The two are one statement: what is known of the one is known of the other.
    await here.certified(SUPPLY)
    here.fails()
    assert [await here.tried(SUPPLY), await here.tried(SUPPLY, by="place")] == [True, False]


async def test_another_database_is_tried(here: Remembering) -> None:
    await here.certified(PLACED)
    (first,) = here.served.settings.databases
    here.served.container.settings.databases.append(first.model_copy(update={"name": "branch"}))
    here.fails()
    assert [await here.tried(), await here.tried()] == [True, False]
    assert [await here.tried(database="branch") for _ in range(2)] == [True, False]


async def test_another_definition_of_the_name_is_tried_whatever_is_shown_of_it(
    here: Remembering, monkeypatch: pytest.MonkeyPatch
) -> None:
    await here.certified(PLACED)
    here.fails()
    assert [await here.tried(), await here.tried()] == [True, False]
    here.fails(False)
    await here.certified(changed(PLACED, measures={}))
    # The twelve characters people are shown can be the same for two.
    monkeypatch.setattr(Flow, "digest", property(lambda _: "0" * 12))
    assert await here.tried()


async def test_a_new_service_remembers_nothing(here: Remembering, tmp_path: Path) -> None:
    await here.certified(PLACED)
    here.fails()
    assert [await here.tried(), await here.tried()] == [True, False]
    # As a new generation of the settings: another service over the same kept flows.
    anew = Remembering(tmp_path)
    anew.fails()
    assert [await anew.tried(), await anew.tried()] == [True, False]


async def test_what_is_remembered_is_bounded_and_the_oldest_goes(
    here: Remembering, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert 1 < service.FALL_BACKS_KEPT <= 1000
    monkeypatch.setattr(service, "FALL_BACKS_KEPT", 2)
    await here.certified(PLACED, WORK)
    here.fails()
    assert await here.tried()
    assert await here.tried(by="place")
    here.clock.pass_(minutes=MINUTES)
    assert await here.tried()  # it failed again, and is now the later of the two
    here.clock.pass_(minutes=1)
    assert await here.tried(WORK)
    assert [await here.tried(), await here.tried(WORK)] == [False, False]
    assert len(here.served.flows.fell_back) == 2
    assert await here.tried(by="place")


async def test_a_caller_who_goes_away_leaves_nothing_remembered(here: Remembering) -> None:
    await here.certified(PLACED)
    reached = asyncio.Event()

    async def held(statement: str) -> None:
        reached.set()
        await asyncio.Event().wait()

    here.served.factory.before = held
    reading = asyncio.create_task(here.tried())
    await reached.wait()
    reading.cancel()
    with pytest.raises(asyncio.CancelledError):
        await reading
    here.fails(False)
    assert await here.tried()


async def test_a_failure_seen_before_the_caller_went_away_is_remembered(
    here: Remembering,
) -> None:
    # It was the source's, whoever still waits for the figures that are asked after it.
    await here.certified(PLACED)
    reached = asyncio.Event()

    async def then_held(statement: str) -> None:
        await broken(statement)
        if "tj_" in statement:
            reached.set()
            await asyncio.Event().wait()

    here.served.factory.before = then_held
    reading = asyncio.create_task(here.tried())
    await reached.wait()
    reading.cancel()
    with pytest.raises(asyncio.CancelledError):
        await reading
    here.fails(False)
    assert not await here.tried()


def test_the_answer_the_event_and_the_log(tmp_path: Path, caplog) -> None:
    site = Site(tmp_path, least=3)
    whole = site.get(METRICS)
    site.served.factory.before = broken
    asked = len(site.served.database.asked)
    with caplog.at_level(logging.DEBUG, logger="truejoin"):
        fell = site.get(METRICS)
        (told,) = [one.getMessage() for one in caplog.records if SAID in one.getMessage()]
        assert "tedarik" in told and "(RuntimeError)" in told
        caplog.clear()
        skipped = site.get(METRICS)
        assert not [one for one in caplog.records if one.name.startswith("truejoin.application")]
    # The one statement fails before it is counted as asked: neither read has it here.
    assert figures_asked(site.served, asked) == [False] * (2 * FIGURES)
    assert [one.status_code for one in (whole, fell, skipped)] == [200] * 3
    assert whole.text == fell.text == skipped.text
    events = [
        {k: v for k, v in event.items() if k not in ("at", "timestamp", "ts", "request_id")}
        for event in site.served.events()
    ]
    assert len(events) == 3 and events[0] == events[1] == events[2]


async def test_a_history_is_not_judged_by_it(here: Remembering) -> None:
    # It is one statement and has no other way.
    await here.certified(PLACED)
    here.fails()
    assert await here.tried()
    here.fails(False)
    past = await here.served.flows.history(PLACED.name, "tedarik", moments_of(EVER)["to"])
    assert past.moments
    assert not await here.tried()
