"""What checking a profile against its own data found.

A check is one question asked of the source database, answered in one row.
Its outcome is ``pass``, ``info`` (a figure the person approving should see),
``warn`` (look at this) or ``stop``: a profile with a stop is not certified
until it is fixed or the stop is accepted by name, with a reason.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal

Outcome = Literal["pass", "info", "warn", "stop"]

#: The lines may differ from their headers by rounding, not by more.
HEADER_TOLERANCE = Decimal("0.005")
HEADER_TOLERANCE_ABSOLUTE = Decimal("0.01")
#: A breakdown where more than this share of rows has no label is worth a look.
LABEL_NULLS_WARN = Decimal("0.05")


@dataclass(frozen=True, slots=True)
class CheckResult:
    name: str
    outcome: Outcome
    message: str
    #: The figures the message was written from, for a screen to show.
    detail: dict[str, Any] = field(default_factory=dict)
    #: The role or the condition it is about, when it is about one.
    subject: str | None = None


@dataclass(frozen=True, slots=True)
class CheckReport:
    results: tuple[CheckResult, ...]

    def of(self, name: str, subject: str | None = None) -> CheckResult:
        """The result of one check (about ``subject``, when it has several)."""
        for result in self.results:
            if result.name == name and (subject is None or result.subject == subject):
                return result
        raise KeyError(f"no result of {name}" + (f" about {subject}" if subject else ""))

    @property
    def stops(self) -> tuple[CheckResult, ...]:
        return tuple(r for r in self.results if r.outcome == "stop")

    @property
    def warnings(self) -> tuple[CheckResult, ...]:
        return tuple(r for r in self.results if r.outcome == "warn")

    @property
    def units(self) -> dict[str, str]:
        """What each measure is counted in, where every row that counts says the same."""
        return {
            r.subject: str(r.detail["unit"]).strip()
            for r in self.results
            if r.name == "unit_mixed" and r.subject and r.detail.get("unit") is not None
        }

    def blocking(self, accepted: frozenset[str] = frozenset()) -> tuple[CheckResult, ...]:
        """The stops nobody accepted: while there is one, the profile stays a draft."""
        return tuple(r for r in self.stops if r.name not in accepted)


def within_tolerance(lines: Decimal, header: Decimal) -> bool:
    """Whether the lines add up to their headers, give or take rounding."""
    difference = abs(lines - header)
    if difference <= HEADER_TOLERANCE_ABSOLUTE:
        return True
    return header != 0 and difference / abs(header) <= HEADER_TOLERANCE


def share(part: Decimal, whole: Decimal) -> Decimal | None:
    """``part`` of ``whole`` as a fraction of four places, or None of nothing."""
    if whole == 0:
        return None
    return (part / whole).quantize(Decimal("0.0001"))
