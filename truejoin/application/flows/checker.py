"""Checks a flow's definition against its own data, by asking the source database.

Every question is one SELECT the source answers with counts and sums, a row for
each stage, link, object or condition it is about: no row of the database's own
is brought here. What an answer means is the domain's to say
(``domain/flows/checks.py``).

A question the source does not answer (an error, too long a wait, an answer that
does not say what was asked) is reported as a check that failed. It is a ``stop``,
never a pass: a definition is not certified on a check nobody could make.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any

from truejoin.domain.flows import checks
from truejoin.domain.flows.checks import (
    LEAST_GROUP,
    SHARES,
    Check,
    CheckReport,
    CheckResult,
    Shares,
)
from truejoin.domain.flows.flow import Flow
from truejoin.ports.database import SqlReader
from truejoin.ports.dataset_sql import TableFacts
from truejoin.ports.flow_sql import FlowCheckCompiler, FlowQuery

#: How long one question may take before the check gives up on it.
DEFAULT_TIMEOUT_SECONDS = 60.0

Rows = Sequence[Mapping[str, Any]]


class FlowChecker:
    """Asks the source what a flow's definition reads, and judges the answers."""

    def __init__(
        self,
        compiler: FlowCheckCompiler,
        *,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._compiler = compiler
        self._timeout = timeout_seconds

    async def check(
        self,
        flow: Flow,
        source: SqlReader,
        *,
        at: datetime,
        offset_minutes: int,
        least: int = LEAST_GROUP,
        shares: Shares = SHARES,
        schema: Mapping[str, TableFacts] | None = None,
    ) -> CheckReport:
        """Run every check ``flow`` gives enough to run.

        Args:
            at: The moment the stages are read at, for groups too small to show.
            offset_minutes: How far the clock of the people who read the flow is from
                the database's. One offset for the whole year: daylight saving is not seen.
            least: The least objects a stage may hold and not be called small.
            shares: The parts of a whole from which a check warns, and one stops.

        Raises:
            FlowSqlError: If the flow cannot be written as SQL at all.
        """
        given: dict[str, datetime | int] = {"at": at, "minutes": offset_minutes, "least": least}
        results: list[CheckResult] = []
        for (check, subject), query in self._compiler.compile(flow, schema).queries.items():
            try:
                rows = await self._ask(source, query, given)
                results += _judge(flow, check, subject, rows, given, shares)
            except Exception as e:  # noqa: BLE001 - whatever it was, the check was not made
                # Its kind and not its words: a database's error may hold a value of its rows.
                results.append(checks.failed(check, subject, type(e).__name__))
        return CheckReport(tuple(results))

    async def _ask(
        self, source: SqlReader, query: FlowQuery, given: Mapping[str, datetime | int]
    ) -> Rows:
        values = query.bind({name: given[name] for name in query.takes})
        rows = await asyncio.wait_for(source.execute_query(query.sql, values), self._timeout)
        # Oracle and others hand column names back in their own case.
        return [{str(key).lower(): value for key, value in row.items()} for row in rows]


def _judge(
    flow: Flow,
    check: Check,
    subject: str | None,
    rows: Rows,
    given: Mapping[str, Any],
    shares: Shares,
) -> list[CheckResult]:
    """What the answer to one question says. A row it should have and has not is an error."""
    match check:
        case "has_objects":
            entered = {row["stage"] for row in rows if _count(row, "entries")}
            never = [stage.id for stage in flow.stages if stage.id not in entered]
            return [checks.has_objects(_count(rows[0], "objects"), never)]
        case "stages_cover":
            (row,) = rows
            several = _count(row, "in_several") if "in_several" in row else None
            return [checks.stages_cover(_count(row, "in_no_stage"), several)]
        case "order_holds":
            # A stage nothing entered has no row, and nothing that was dropped.
            found = {row["stage"]: (_count(row, "entries"), _count(row, "dropped")) for row in rows}
            dated = [stage.id for stage in flow.stages if stage.at is not None]
            kept = flow.counted_by.backdated == "kept"
            return [
                checks.order_holds(stage, *found.get(stage, (0, 0)), kept, shares)
                for stage in dated
            ]
        case "link_fans":
            most = {(row["link"], row["left_from"]): _count(row, "most") for row in rows}
            return [
                checks.link_fans(link, start, most[link, start], unsaid)
                for (link, start), unsaid in checks.walked(flow).items()
            ]
        case "lines_name_one":
            most = {(row["link"], row["named"]): _count(row, "most") for row in rows}
            return [
                checks.lines_name_one(link, name, most[link, name])
                for link, name in checks.named_by_other(flow)
            ]
        case "routes_reach":
            by_name = _by_name(rows)
            return [
                checks.routes_reach(
                    name, *_counts(by_name[name], "documents", "no_route", "not_counting")
                )
                for name in flow.objects
                if name != flow.follows
            ]
        case "log_orphans":
            by_name = _by_name(rows)
            return [
                checks.log_orphans(name, *_counts(by_name[name], "entries", "gone"))
                for name in flow.logs
            ]
        case "nobodys":
            (row,) = rows
            part, whole = _amount(row, "nobodys"), _amount(row, "whole")
            return [checks.nobodys(subject or "", part, whole, shares)]
        case "excluded":
            placed = {(row["name"], _count(row, "place")): row for row in rows}
            return [
                checks.excluded(
                    name, place, condition.expr, *_counts(placed[name, place], *_OUT_OF_ALL)
                )
                for name, one in flow.objects.items()
                for place, condition in enumerate(one.counts)
            ]
        case "unclaimed":
            by_name = _by_name(rows)
            return [
                checks.unclaimed(table, *_counts(by_name[names[0]], *_OUT_OF_ALL))
                for table, names in checks.claiming(flow).items()
            ]
        case "undated":
            (row,) = rows
            without, looked_at = _counts(row, "undated", "looked_at")
            return [checks.undated(subject or "", without, looked_at, shares)]
        case "units":
            (row,) = rows
            return [checks.units(subject or "", _count(row, "units"))]
        case "small_groups":
            small = {row["stage"] for row in rows}
            stages = [stage.id for stage in flow.stages if stage.id in small]
            return [checks.small_groups(stages, given["least"])]
        case "clock_shift":
            (row,) = rows
            shifted, entries = _counts(row, "shifted", "entries")
            return [checks.clock_shift(shifted, entries, given["minutes"], shares)]


_OUT_OF_ALL = ("rows_out", "rows_all")


def _count(row: Mapping[str, Any], name: str) -> int:
    return int(row[name])


def _counts(row: Mapping[str, Any], *names: str) -> list[int]:
    return [_count(row, name) for name in names]


def _amount(row: Mapping[str, Any], name: str) -> Decimal:
    return Decimal(str(row[name]))


def _by_name(rows: Rows) -> dict[str, Mapping[str, Any]]:
    return {row["name"]: row for row in rows}
