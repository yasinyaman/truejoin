"""The counting rules a flow's definition may set, each from a closed set of values.

Every setting is a choice the counting has to make and firms make differently. The value
written first is what a definition that says nothing is counted by. A value is here only
when its figures were worked out by hand, in two worlds, before it was written
(``docs/plans/flows/spike/tuning/``): nothing here is an expression, and what is not in a
set is refused when the file is read.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

#: The settings and their values, the default first.
SETTINGS: dict[str, tuple[str, ...] | range] = {
    "entry": ("first", "last"),
    "backdated": ("dropped", "kept"),
    "days": ("elapsed", "calendar"),
    "due_day": ("start", "end"),
    "grace_days": range(366),
    "shared": ("by_line", "equal"),
}
DEFAULTS: dict[str, str | int] = {name: values[0] for name, values in SETTINGS.items()}


class RulesError(ValueError):
    """A setting there is none of, or a value that is not one of its own."""


@dataclass(frozen=True, slots=True)
class Rules:
    """One value for each setting: what a flow is counted by."""

    #: The document a dated stage is entered with. A stage read from a log is entered at
    #: every row that says so, whatever this is.
    entry: Literal["first", "last"] = "first"
    #: A dated entry after a further dated stage: left out, or counted where its date puts it.
    backdated: Literal["dropped", "kept"] = "dropped"
    #: The days of a move: by the clock, or the day it was left less the day it was entered.
    days: Literal["elapsed", "calendar"] = "elapsed"
    #: What a due date that keeps only the day means: the start of that day or its end.
    due_day: Literal["start", "end"] = "start"
    #: How many days after its due date an entry is still in time.
    grace_days: int = 0
    #: How a record is divided among the ones it leads to: by its lines' share, or evenly.
    shared: Literal["by_line", "equal"] = "by_line"


def said_rules(given: Any, place: str = "rules") -> dict[str, str | int]:
    """``given``, held to the settings there are and to each one's values.

    ``place`` is what a refusal calls it.

    Raises:
        RulesError: With the setting, and the values it may have.
    """
    if not isinstance(given, Mapping):
        raise RulesError(f"{place}: a mapping of settings to values: {_every_setting()}")
    said: dict[str, str | int] = {}
    for name, value in given.items():
        if not isinstance(name, str) or name not in SETTINGS:
            raise RulesError(f"{place}: no setting {shown_key(name)}; there are {_every_setting()}")
        # By its type too: True is 1 to Python, and 2.0 is 2.
        wanted = int if isinstance(SETTINGS[name], range) else str
        if type(value) is not wanted or value not in SETTINGS[name]:
            raise RulesError(f"{place}.{name}: {shown(value)} is not one of {_values(name)}")
        said[name] = value
    return said


def shown(value: object) -> str:
    """``value`` of a file as a refusal quotes it: in one short line, nothing it nests, and
    no character a terminal would act on."""
    if isinstance(value, Mapping | list | tuple | set):
        return "what is no single value"
    # Not written out to be shortened: Python refuses to write a number of 4,300 digits.
    if isinstance(value, int) and abs(value) >= 10**60:
        return "a number of more than 60 digits"
    text = str(value) if isinstance(value, str | int | float) else type(value).__name__
    text = text if len(text) <= 60 else f"{text[:60]}…"
    return repr(text) if isinstance(value, str) else text


def shown_key(key: object) -> str:
    """A key of a file, as :func:`shown` quotes a text: whatever YAML took it for."""
    return shown(shown(key) if isinstance(key, int) else str(key))


def quoted(name: str) -> str:
    """The name a file gives something, in quotes: whole as long as a flow's may be, and as
    :func:`shown` writes it when it is longer or holds what is not to be printed."""
    return f"'{name}'" if name.isprintable() and len(name) <= 100 else shown(name)


def counted_by(said: Mapping[str, str | int]) -> Rules:
    """What a flow that says ``said`` is counted by."""
    whole: dict[str, Any] = {**DEFAULTS, **said}
    return Rules(**whole)


def not_default(said: Mapping[str, str | int]) -> dict[str, str | int]:
    """Those of ``said`` that change something."""
    return {name: value for name, value in said.items() if value != DEFAULTS[name]}


def _values(name: str) -> str:
    values = SETTINGS[name]
    if isinstance(values, range):
        return f"the whole numbers {values[0]} to {values[-1]}"
    return ", ".join(values)


def _every_setting() -> str:
    return "; ".join(f"{name} ({_values(name)})" for name in SETTINGS)
