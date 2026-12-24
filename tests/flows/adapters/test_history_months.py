"""A history of calendar months: the statement of a history of weeks, its windows bound to months.

What a month back is, is held in ``domain/test_windows.py``.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from tests.flows.adapters.test_flow_rules import reading
from tests.flows.adapters.test_history import as_of
from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from tests.flows.support import FlowWorld, Window, history_as_apart, load_world, moment_of
from truejoin.domain.flows.windows import windows_back


def months_in(world: FlowWorld, day: int) -> list[Window]:
    """Eight months up to a day of July, at the hour the world is read at."""
    return windows_back(datetime(2026, 7, day, as_of(world).hour), 8, 1, "months")


def test_the_months_up_to_a_31st_are_of_three_lengths() -> None:
    windows = months_in(load_world("musteri"), 31)
    assert [(end - start).days for start, end in windows] == [31, 31, 28, 31, 30, 31, 30, 31]


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("day", [15, 31])
@pytest.mark.parametrize("by", ["stage", "place"])
@pytest.mark.parametrize("name", PLACES)
async def test_each_month_is_what_the_statements_apart_give_there(name, by, day, dialect) -> None:
    world = load_world(name)
    flow = gathered(world.flow, PLACES[name], dialect=dialect)
    held = await history_as_apart(reading(world, dialect), flow, months_in(world, day), by)
    assert held > 20


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_two_months_up_to_the_first_of_july_are_june_and_may_by_hand(dialect) -> None:
    # The customer world keeps the business's own clock: its months are the calendar's.
    world = load_world("musteri")
    hand, database = world.expected, reading(world, dialect)
    flow = changed(world.flow, dialect=dialect)
    may, june = windows_back(datetime(2026, 7, 1), 2, 1, "months")
    for window, month, ends_at in ((may, "may", "june_start"), (june, "june", "as_of")):
        assert await moment_of(database, flow, window) == {
            "counted": {"": hand["counted"]["gives"][ends_at]},
            "stock": {s: n for s, n in hand["stock"]["gives"][ends_at].items() if n},
            "inflow": {s: n for s, n in hand["inflow"]["gives"][month].items() if n},
        }


async def test_a_database_on_another_clock_has_its_months_begin_by_that_clock() -> None:
    # The supply world keeps UTC and its business is in Istanbul: a month back from the end of
    # June there is a day before the end of May. The world's own months, said, are its own.
    world = load_world("tedarik")
    june = world.expected["windows"]["june"]
    (window,) = windows_back(as_of(world), 1, 1, "months")
    assert window == (datetime(2026, 5, 30, 21), datetime(2026, 6, 30, 21))
    assert str(window[0]) != june["from"] and str(window[1]) == june["to"]
