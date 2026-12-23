"""What checking a flow against its own data can say, and when it says it.

A check is one question the source database answers; here its figures become a
result, in the language the dashboards' checks speak: ``pass``, ``info`` (a
figure the person certifying should see), ``warn`` (look at this) or ``stop``.
A flow with a stop is not certified until it is fixed or the stop is accepted by
name. A check that could not be made is a stop nobody can accept: :func:`blocking`
says so, and is what a flow is certified by, not the report's own ``blocking``.

That what entered a stage less what left it is the change in its stock is no
check: all three are read from the same visits, so it holds whatever the
definition says.

No check sees a condition that was never written. An object that should not
count then moves whole from stage to stage, and everything still adds up.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, get_args

from truejoin.domain.dashboards.checks import CheckReport, CheckResult, Outcome, share
from truejoin.domain.flows.flow import Flow

__all__ = ["CHECKS", "Check", "CheckReport", "CheckResult", "Outcome"]

Check = Literal[
    "has_objects", "stages_cover", "order_holds", "link_fans", "lines_name_one", "routes_reach",
    "log_orphans", "nobodys", "excluded", "unclaimed", "undated", "units", "small_groups", "clock_shift",
]  # fmt: skip
CHECKS: tuple[Check, ...] = get_args(Check)


@dataclass(frozen=True, slots=True)
class Shares:
    """The parts of a whole from which a check says more; one equal to a share has passed it.

    An installation sets them (``settings.flows.checks``). They change what a check says and
    no figure, so they are no part of a flow's definition.

    Raises:
        ValueError: Unless ``0 < warn <= stop <= 1``.
    """

    #: What is off is worth a look from this part of the whole on.
    warn: Decimal = Decimal("0.2")
    #: Dates that go backwards for this part of a stage's entries: the stages are in the
    #: wrong order.
    stop: Decimal = Decimal("0.5")

    def __post_init__(self) -> None:
        # A NaN of a Decimal is not compared but raises.
        if not (self.warn.is_finite() and self.stop.is_finite() and self._in_order()):
            raise ValueError(
                f"0 < warn_share <= stop_share <= 1 has to hold, and they are {self.warn} and "
                f"{self.stop}"
            )

    def _in_order(self) -> bool:
        return 0 < self.warn <= self.stop <= 1


#: What an installation that says nothing grades by.
SHARES = Shares()
#: Fewer objects than this in a stage can point at one of them.
LEAST_GROUP = 5
#: A document is divided in numbers with a fraction, and its parts add up to it but for this.
ROUNDING = Decimal("1e-9")


def walked(flow: Flow) -> dict[tuple[str, str], bool]:
    """Each link some route walks, with the object it is left from.

    True where a measure's documents are divided along it with no share to say
    how: by the number of lines, or not at all where a record names the next
    one itself, and each it names is given the whole. A flow whose rules say
    ``shared: equal`` has said how for every link: among the different records
    a record leads to, the ones it names itself too.
    """
    said = flow.counted_by.shared == "equal"
    measured = {measure.object for measure in flow.measures.values() if not said}
    found: dict[tuple[str, str], bool] = {}
    for name, one in flow.objects.items():
        for route in one.via:
            at = name
            for step in route:
                link = flow.links[step]
                forward = at == link.from_
                if link.through is not None:
                    weighed = link.through.share is not None
                else:
                    weighed = link.share is not None and not forward
                unsaid = name in measured and not weighed
                found[step, at] = found.get((step, at), False) or unsaid
                at = link.to if forward else link.from_
    return found


def named_by_other(flow: Flow) -> list[tuple[str, str]]:
    """Each link through lines some route walks, with the object it arrives at, where the
    lines name that object's records by other than its key.

    By its key a line names one record. By anything else it may name several, and each is
    given the line's whole part. At the end a walk leaves from nothing is given: what two
    records share there leads each of them on, with its own amount.
    """
    found = []
    for name, start in walked(flow):
        link = flow.links[name]
        if link.through is None:
            continue
        reached, columns = link.to, link.through.to
        if start != link.from_:
            reached, columns = link.from_, link.through.from_
        if list(columns.values()) != [flow.objects[reached].key]:
            found.append((name, reached))
    return found


def claiming(flow: Flow) -> dict[str, tuple[str, ...]]:
    """The objects that read each table some object reads."""
    found: dict[str, tuple[str, ...]] = {}
    for name, one in flow.objects.items():
        found[one.table] = (*found.get(one.table, ()), name)
    return found


def failed(check: Check, subject: str | None, why: str) -> CheckResult:
    """A check the source did not answer: nothing is known, so it is never a pass."""
    message = f"The source did not answer it ({why}): nothing is known of it"
    return CheckResult(check, "stop", message, {"failed": why}, subject)


def blocking(
    report: CheckReport, accepted: frozenset[str] = frozenset()
) -> tuple[CheckResult, ...]:
    """What keeps a flow from being certified: the stops nobody accepted, and every failed check.

    To accept a check is to have seen what it found and to take it. One that was
    not made found nothing to take: it blocks until it is asked again and answered.
    """
    return tuple(r for r in report.stops if "failed" in r.detail or r.name not in accepted)


def has_objects(objects: int, never_entered: Sequence[str]) -> CheckResult:
    detail = {
        "objects": objects,
        "stages_never_entered": len(never_entered),
        "stages": list(never_entered),
    }
    if not objects:
        return CheckResult("has_objects", "stop", "No object counts", detail)
    if never_entered:
        message = f"Nothing ever entered {', '.join(never_entered)}"
        return CheckResult("has_objects", "warn", message, detail)
    return CheckResult(
        "has_objects", "pass", f"{objects} objects count, and every stage was entered", detail
    )


def stages_cover(in_no_stage: int, in_several: int | None = None) -> CheckResult:
    """``in_several`` is of a flow of today's states only: the others pass through several."""
    detail = {"in_no_stage": in_no_stage}
    if in_several is not None:
        detail["in_several"] = in_several
    if in_several:
        message = f"{in_several} objects stand in more than one stage at once"
        return CheckResult("stages_cover", "stop", message, detail)
    if in_no_stage:
        message = f"{in_no_stage} objects that count stand in no stage"
        return CheckResult("stages_cover", "warn", message, detail)
    return CheckResult("stages_cover", "pass", "Every object that counts has a stage", detail)


def order_holds(
    stage: str, entries: int, dropped: int, kept: bool = False, shares: Shares = SHARES
) -> CheckResult:
    """``dropped``: entered after a further stage, by the day where either keeps only that.

    Documents dated the same day are in no wrong order: nothing says which came first.
    ``kept``: the flow's rules count such entries. They are graded like the dropped ones, and
    only the sentence differs: that many of them mean stages in the wrong order whatever the
    rules do with them, and a rule may come from a preset the certifier did not write.
    """
    outcome = _by_share(Decimal(dropped), Decimal(entries), shares)
    if dropped and dropped >= shares.stop * entries:
        outcome = "stop"
    if not dropped:
        message = f"No date goes backwards in {entries} entries"
    elif kept:
        message = (
            f"{dropped} of {entries} entries came after a further stage, and are counted where "
            "their dates put them (rules: backdated: kept)"
        )
    else:
        message = f"{dropped} of {entries} entries came after a further stage and are not counted"
    detail = {"entries": entries, "kept" if kept and dropped else "dropped": dropped}
    return CheckResult("order_holds", outcome, message, detail, stage)


def link_fans(link: str, start: str, most: int, unsaid: bool) -> CheckResult:
    """``unsaid``: a measure is divided along it, and no share says how (:func:`walked`)."""
    detail = {"from": start, "most": most}
    if most <= 1:
        message = f"Each {start} leads to one record at most"
        return CheckResult("link_fans", "pass", message, detail, link)
    message = f"One {start} leads to as many as {most} records"
    if unsaid:
        message += ", and no share says how a measure is divided among them"
    return CheckResult("link_fans", "warn" if unsaid else "info", message, detail, link)


def lines_name_one(link: str, name: str, most: int) -> CheckResult:
    """``most``: the records of ``name`` that count and that one line of ``link`` names."""
    detail = {"object": name, "most": most}
    if most <= 1:
        message = f"No line names more than one record of {name} that counts"
        return CheckResult("lines_name_one", "pass", message, detail, link)
    message = (
        f"One line names as many as {most} records of {name} that count, by what is not their "
        "key, and each is given the line's whole part"
    )
    return CheckResult("lines_name_one", "stop", message, detail, link)


def routes_reach(name: str, documents: int, no_route: int, not_counting: int) -> CheckResult:
    detail = {"documents": documents, "no_route": no_route, "not_counting": not_counting}
    if no_route:
        message = f"{no_route} of {documents} documents that count leave by no route"
        return CheckResult("routes_reach", "warn", message, detail, name)
    if not_counting:
        message = f"{not_counting} of {documents} lead only to what does not count or is not there"
        return CheckResult("routes_reach", "info", message, detail, name)
    return CheckResult("routes_reach", "pass", f"All {documents} reach an object", detail, name)


def log_orphans(log: str, rows: int, gone: int) -> CheckResult:
    detail = {"rows": rows, "gone": gone}
    message = f"{gone} of {rows} rows are about an object that is not there"
    return CheckResult("log_orphans", "info" if gone else "pass", message, detail, log)


def nobodys(measure: str, part: Decimal, whole: Decimal, shares: Shares = SHARES) -> CheckResult:
    """``part`` and ``whole`` are of the sizes of the amounts: a refund hides no sale."""
    if part <= whole * ROUNDING:
        part = Decimal(0)
    detail = {"nobodys": _text(part), "whole": _text(whole), "share": _share(part, whole)}
    message = f"{_text(part)} of {_text(whole)} is nobody's, and in no amount"
    return CheckResult("nobodys", _by_share(part, whole, shares), message, detail, measure)


def excluded(name: str, index: int, condition: str, rows_out: int, rows: int) -> CheckResult:
    detail = {"object": name, "condition": condition, "rows_out": rows_out, "rows": rows}
    message = f"'{condition}' leaves out {rows_out} of {rows} rows"
    return CheckResult("excluded", "info", message, detail, f"objects.{name}.counts[{index}]")


def unclaimed(table: str, rows_out: int, rows: int) -> CheckResult:
    detail = {"rows_out": rows_out, "rows": rows}
    message = f"{rows_out} of {rows} rows are no object's"
    return CheckResult("unclaimed", "info" if rows_out else "pass", message, detail, table)


def undated(subject: str, without: int, looked_at: int, shares: Shares = SHARES) -> CheckResult:
    """``subject`` is ``late.<stage>`` or ``measures.<name>``: the two may share a name."""
    detail = {"undated": without, "of": looked_at}
    message = f"{without} of {looked_at} have no date, and are left out"
    outcome = _by_share(Decimal(without), Decimal(looked_at), shares)
    return CheckResult("undated", outcome, message, detail, subject)


def units(measure: str, different: int) -> CheckResult:
    detail = {"units": different}
    if different > 1:
        message = f"It adds up {different} different units"
        return CheckResult("units", "stop", message, detail, measure)
    return CheckResult("units", "pass", "It is in one unit", detail, measure)


def small_groups(stages: Sequence[str], least: int) -> CheckResult:
    """Which stages, and never how many stand there: that is what a small group gives away."""
    detail = {"stages": list(stages), "least": least}
    if not stages:
        message = f"No stage holds fewer than {least} objects"
        return CheckResult("small_groups", "pass", message, detail)
    message = f"Fewer than {least} objects stand in {', '.join(stages)}"
    return CheckResult("small_groups", "info", message, detail)


def clock_shift(shifted: int, entries: int, minutes: int, shares: Shares = SHARES) -> CheckResult:
    """One offset for every date: a zone that changes its clocks is off by an hour for part of a year."""
    detail = {"shifted": shifted, "entries": entries, "offset_minutes": minutes}
    message = (
        f"{shifted} of {entries} entries fall on another day {minutes} minutes from the "
        "database's clock (one offset all year: no daylight saving)"
    )
    outcome = _by_share(Decimal(shifted), Decimal(entries), shares)
    return CheckResult("clock_shift", outcome, message, detail)


def _by_share(part: Decimal, whole: Decimal, shares: Shares) -> Outcome:
    if not part:
        return "pass"
    return "warn" if part >= whole * shares.warn else "info"


def _share(part: Decimal, whole: Decimal) -> str | None:
    found = share(part, whole)
    return None if found is None else str(found)


def _text(value: Decimal) -> str:
    """A figure to four places, without the zeros after the last that says something."""
    rounded = value.quantize(Decimal("0.0001"))
    whole = rounded.to_integral()
    return str(whole if rounded == whole else rounded.normalize())
