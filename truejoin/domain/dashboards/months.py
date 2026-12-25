"""Whole calendar months, counted back from today, as each dialect writes them.

The dashboard is read on days to come, so the months are worked out by the
database when it is asked: the last one that is over, and the one it is held
against. The month still running is in neither.
"""

from __future__ import annotations

from typing import Literal

from truejoin.domain.dashboards.pattern import Against

#: The first day of the month ``{n}`` before this one.
_START = {
    "postgres": "DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '{n} month'",
    "mysql": "DATE_SUB(DATE_SUB(CURRENT_DATE, INTERVAL (DAYOFMONTH(CURRENT_DATE) - 1) DAY), "
    "INTERVAL {n} MONTH)",
    "tsql": "DATEADD(month, -{n}, DATEFROMPARTS(YEAR(GETDATE()), MONTH(GETDATE()), 1))",
    "oracle": "ADD_MONTHS(TRUNC(CURRENT_DATE, 'MONTH'), -{n})",
}
#: How many months before this one the earlier of the two is.
MONTHS_BACK: dict[Against, int] = {"month": 2, "year": 13}


def in_month(dialect: str, date: str, part: Literal["last", "before"], against: Against) -> str:
    """The condition that ``date`` is in the month ``part`` means."""
    back = 1 if part == "last" else MONTHS_BACK[against]
    first, after = (_START[dialect].format(n=n) for n in (back, back - 1))
    return f"{date} >= {first} AND {date} < {after}"
