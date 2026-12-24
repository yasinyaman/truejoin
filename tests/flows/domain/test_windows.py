"""The windows of a history: so many days or calendar months long, counted from the last one's end."""

from __future__ import annotations

from datetime import datetime, timedelta
from itertools import pairwise

import pytest

from truejoin.domain.flows.windows import months_back, windows_back

#: So many months before each, written by hand before any of it was tried
#: (docs/plans/flows/spike/time/THRESHOLDS.md, T1).
BY_HAND = [
    ("2026-03-31", 1, "2026-02-28"),
    ("2026-03-31", 2, "2026-01-31"),
    ("2026-03-31", 3, "2025-12-31"),
    ("2024-03-31", 1, "2024-02-29"),
    ("2026-07-01", 1, "2026-06-01"),
    ("2026-07-01", 2, "2026-05-01"),
    ("2026-03-30", 1, "2026-02-28"),
    ("2026-03-30", 2, "2026-01-30"),
    ("2026-01-15", 1, "2025-12-15"),
]
day = datetime.fromisoformat


@pytest.mark.parametrize(("end", "months", "gives"), BY_HAND)
def test_a_month_back_is_the_same_day_or_the_months_last(end, months, gives) -> None:
    assert months_back(day(end), months) == day(gives)


def test_the_hour_is_kept() -> None:
    assert months_back(day("2026-06-30 21:00"), 1) == day("2026-05-30 21:00")
    assert months_back(day("2026-03-31 23:59:58.000007"), 1) == day("2026-02-28 23:59:58.000007")


@pytest.mark.parametrize("end", ["2026-03-31", "2026-07-01", "2024-12-31 21:00", "2026-08-30"])
@pytest.mark.parametrize("every", [1, 3])
def test_53_of_months_follow_one_another_with_no_gap(end, every) -> None:
    windows = windows_back(day(end), 53, every, "months")
    assert len(windows) == 53 and windows[-1][1] == day(end)
    assert all(start < until for start, until in windows)
    assert all(earlier[1] == later[0] for earlier, later in pairwise(windows))
    # Each is counted from the end itself: a short month on the way shortens none before it.
    assert windows[0][0] == months_back(day(end), 53 * every)


def test_an_end_on_the_first_gives_whole_calendar_months() -> None:
    assert windows_back(day("2026-07-01"), 3, 1, "months") == [
        (day("2026-04-01"), day("2026-05-01")),
        (day("2026-05-01"), day("2026-06-01")),
        (day("2026-06-01"), day("2026-07-01")),
    ]


def test_days_are_so_many_days() -> None:
    end = day("2026-07-01")
    week = timedelta(days=7)
    assert windows_back(end, 2, 7, "days") == [(end - 2 * week, end - week), (end - week, end)]
    assert windows_back(end, 1, 1, "days") == [(day("2026-06-30"), end)]


@pytest.mark.parametrize("unit", ["days", "months"])
def test_what_would_begin_before_the_year_1_is_an_overflow(unit) -> None:
    with pytest.raises(OverflowError):
        windows_back(day("0001-01-20"), 53, 1, unit)
