"""The windows a history is read over: one after another, each so many days or calendar months
long, and the last up to a moment that is given.

A month here is the calendar's, by the moment's own clock: a month before the first of July is
the first of June, however many days that is. A flow's moments are on its database's clock, so
where that is not the clock its business goes by, a month begins where the database's says.
"""

from __future__ import annotations

import calendar
from datetime import datetime, timedelta
from itertools import pairwise
from typing import Literal

Unit = Literal["days", "months"]


def months_back(end: datetime, months: int) -> datetime:
    """``end`` so many calendar months earlier, at its hour: the same day of the month, or the
    month's last where it has none.

    Raises:
        OverflowError: That is before the year 1.
    """
    year, month = divmod(end.year * 12 + end.month - 1 - months, 12)
    if year < 1:
        raise OverflowError("date value out of range")
    last = calendar.monthrange(year, month + 1)[1]
    return end.replace(year=year, month=month + 1, day=min(end.day, last))


def windows_back(
    end: datetime, count: int, every: int, unit: Unit
) -> list[tuple[datetime, datetime]]:
    """``count`` windows of ``every`` days or months, oldest first, the last up to ``end``.

    Each is counted from ``end`` itself and not from the one after it: up to a 31st, a short
    month on the way does not make the months before it end on its last day.

    Raises:
        OverflowError: The first would begin before the year 1.
    """

    def back(times: int) -> datetime:
        if unit == "months":
            return months_back(end, every * times)
        return end - timedelta(days=every * times)

    return list(pairwise(back(times) for times in range(count, -1, -1)))
