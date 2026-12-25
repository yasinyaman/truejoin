"""Whose days a flow's days are, where its database keeps another clock.

A database kept in UTC says 22:30 on the last of May for what a business in Istanbul did at
half past one on the first of June. A definition that says its clock is read on the
business's: every moment as it is read, so that the days the counting goes by, windows and
lateness are its own. One that says none is read as the database writes it. How it was tried,
and what else was: ``docs/plans/flows/spike/time-zone/``.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BaseModel, ConfigDict

#: The dialects a clock can be said in: the others were not tried, and name their zones and
#: their functions otherwise.
SAYS_CLOCK = frozenset({"postgres"})

#: As the time zone database writes its names. Never ``UTC+3`` and the like, which engines
#: read the other way round.
_ZONE = re.compile(r"UTC|[A-Z][A-Za-z_]+(/[A-Z][A-Za-z_-]+){1,2}")


def _a_zone(name: str) -> str:
    if _ZONE.fullmatch(name):
        try:
            ZoneInfo(name)
        except (KeyError, ValueError, OSError):  # not found is a KeyError
            pass
        else:
            return name
    said = name if name.isprintable() and len(name) <= 60 else "that"
    raise ValueError(f"no time zone '{said}': one is named as Europe/Istanbul is, or UTC")


Zone = Annotated[str, AfterValidator(_a_zone)]


class FlowClock(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    #: Whose midnight a day begins at.
    day: Zone
    #: What a column that carries no time zone was written by. One that carries one says it
    #: itself, and one that keeps only the day is a day, whoever reads it.
    columns: Zone

    def on(self, moment: datetime) -> datetime:
        """``moment``, on this server's clock where it says no other, as this clock has it."""
        return moment.astimezone(ZoneInfo(self.day)).replace(tzinfo=None)

    def __str__(self) -> str:
        return f"{self.day}, from columns kept in {self.columns}"
