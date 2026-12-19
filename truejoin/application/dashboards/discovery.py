"""Finds the tables a dashboard of events could be made from, by their shape.

Nothing here knows a product, a table or a column by name. A table is read
through its profile: which columns are numbers worth adding up, which are
dates of the business (as against the dates every table carries), and which
other table its rows belong to.

The unit is a **document** and its **lines**. A document is a table whose
rows have an amount and a date (an order, an invoice, a movement). Its lines
are a table with amounts whose every row points at one document. Where a
document has lines, the lines are the finer grain and the better fact table;
the document comes with them as a join.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from truejoin.domain.dashboards.table_profile import ColumnProfile, TableProfile
from truejoin.ports.table_profiler import TableProfileError, TableProfiler

#: A column name carried by more than this share of the tables is housekeeping
#: (who made the row and when), not something the business recorded.
HOUSEKEEPING_SHARE = 0.5
#: Below this many tables a name's frequency says nothing.
HOUSEKEEPING_MIN_TABLES = 8
#: A measure or a date is one where most rows have a value.
MEASURE_FILLED = 0.5
DATE_FILLED = 0.9
#: Measures beyond this many no longer make a table a better candidate.
MEASURES_COUNTED = 6
#: More tables than this are not profiled: the biggest by the planner's estimate are.
MAX_TABLES_PROFILED = 600
#: Candidates shown.
DEFAULT_LIMIT = 8


@dataclass(frozen=True, slots=True)
class Link:
    """Every row of ``table`` points, through ``column``, at a row of ``to_table``."""

    table: str
    column: str
    to_table: str
    to_column: str
    #: "schema": the database declares it. "data": every value was found there.
    evidence: str


@dataclass(frozen=True, slots=True)
class FactCandidate:
    table: str
    rows: int
    measures: tuple[str, ...]
    #: Dates of the business on the table itself.
    dates: tuple[str, ...]
    #: The document these rows are lines of, and how they reach it; None for a
    #: table that is its own document.
    document: Link | None
    #: Dates the document carries, for lines that have none of their own.
    document_dates: tuple[str, ...]
    score: float
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Survey:
    """What was looked at to rank the candidates, and what was left out."""

    candidates: tuple[FactCandidate, ...]
    tables_seen: int
    tables_with_rows: int
    housekeeping: tuple[str, ...]
    notes: tuple[str, ...]
    #: Every table that was read, for the steps that follow.
    profiles: Mapping[str, TableProfile] = field(default_factory=dict, repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class _Shape:
    profile: TableProfile
    measures: tuple[str, ...]
    dates: tuple[str, ...]

    @property
    def is_document(self) -> bool:
        return bool(self.measures and self.dates)


def housekeeping_columns(profiles: Iterable[TableProfile]) -> frozenset[str]:
    """Column names so common across the schema that they describe no table in particular."""
    profiles = list(profiles)
    if len(profiles) < HOUSEKEEPING_MIN_TABLES:
        return frozenset()
    seen = Counter(column.name for profile in profiles for column in profile.columns)
    return frozenset(n for n, count in seen.items() if count > HOUSEKEEPING_SHARE * len(profiles))


def measures_of(profile: TableProfile, housekeeping: frozenset[str]) -> tuple[str, ...]:
    """Number columns that vary and are mostly filled: worth adding up."""
    rows = profile.rows_read
    return tuple(
        c.name
        for c in _own(profile, housekeeping)
        if c.kind == "number"
        and (c.filled_share(rows) or 0) > MEASURE_FILLED
        and (c.distinct or 0) > 1
    )


def dates_of(profile: TableProfile, housekeeping: frozenset[str]) -> tuple[str, ...]:
    """Dates nearly every row has, that are not the housekeeping ones."""
    rows = profile.rows_read
    return tuple(
        c.name
        for c in _own(profile, housekeeping)
        if c.kind in ("date", "datetime")
        and (c.filled_share(rows) or 0) > DATE_FILLED
        and (c.distinct or 0) > 1
    )


def _own(profile: TableProfile, housekeeping: frozenset[str]) -> list[ColumnProfile]:
    return [
        c
        for c in profile.columns
        if c.name not in housekeeping and c.name not in profile.primary_key
    ]


async def survey(profiler: TableProfiler, *, limit: int = DEFAULT_LIMIT) -> Survey:
    """Profile the database's tables and rank what a dashboard could be made from."""
    notes: list[str] = []
    estimates = await profiler.tables()
    wanted = [name for name, rows in estimates.items() if rows is None or rows > 0]
    if len(wanted) > MAX_TABLES_PROFILED:
        wanted.sort(key=lambda name: -(estimates[name] or 0))
        notes.append(
            f"{len(wanted) - MAX_TABLES_PROFILED} of {len(wanted)} tables were not looked at "
            f"(the {MAX_TABLES_PROFILED} with most rows were)"
        )
        wanted = wanted[:MAX_TABLES_PROFILED]

    profiles: dict[str, TableProfile] = {}
    unreadable = 0
    for name in wanted:
        try:
            profile = await profiler.profile(name)
        except TableProfileError:
            unreadable += 1
            continue
        if profile.rows_read > 0:
            profiles[name] = profile
    if unreadable:
        notes.append(f"{unreadable} tables could not be read and were left out")

    housekeeping = housekeeping_columns(profiles.values())
    shapes = {
        name: _Shape(profile, measures_of(profile, housekeeping), dates_of(profile, housekeeping))
        for name, profile in profiles.items()
    }
    documents = {name: shape for name, shape in shapes.items() if shape.is_document}

    candidates: list[FactCandidate] = []
    with_lines: set[str] = set()
    for shape in shapes.values():
        if not shape.measures:
            continue
        link = await _document_of(profiler, shape, documents, housekeeping)
        if link is not None:
            with_lines.add(link.to_table)
            candidates.append(_candidate(shape, link, documents[link.to_table]))
    for name, shape in documents.items():
        # A document with lines is offered through them, unless it is itself a line.
        if name not in with_lines and not any(c.table == name for c in candidates):
            candidates.append(_candidate(shape, None, None))

    candidates.sort(key=lambda c: (-c.score, c.table))
    return Survey(
        candidates=tuple(candidates[:limit]),
        tables_seen=len(estimates),
        tables_with_rows=len(profiles),
        housekeeping=tuple(sorted(housekeeping)),
        notes=tuple(notes),
        profiles=profiles,
    )


def _candidate(shape: _Shape, link: Link | None, document: _Shape | None) -> FactCandidate:
    profile = shape.profile
    counted = min(len(shape.measures), MEASURES_COUNTED)
    score = math.log2(1 + profile.rows) * counted
    reasons = [f"{profile.rows} rows", f"{len(shape.measures)} amounts"]
    if link is not None and document is not None:
        reasons.append(
            f"lines of {link.to_table} ({document.profile.rows} rows) through {link.column} "
            f"({'declared' if link.evidence == 'schema' else 'every value found there'})"
        )
    if shape.dates:
        reasons.append(f"dated by {', '.join(shape.dates[:3])}")
    elif document is not None:
        reasons.append(f"dated by its document: {', '.join(document.dates[:3])}")
    return FactCandidate(
        table=profile.table,
        rows=profile.rows,
        measures=shape.measures,
        dates=shape.dates,
        document=link,
        document_dates=document.dates if document is not None else (),
        score=round(score, 2),
        reasons=tuple(reasons),
    )


async def _document_of(
    profiler: TableProfiler,
    shape: _Shape,
    documents: Mapping[str, _Shape],
    housekeeping: frozenset[str],
) -> Link | None:
    """The document ``shape``'s rows are lines of, if there is exactly one best."""
    profile = shape.profile
    found: list[Link] = []
    for reference in profile.references:
        target = documents.get(reference.table)
        if target is None or reference.table == profile.table:
            continue
        column = profile.column(reference.column)
        if (column.filled_share(profile.rows_read) or 0) > DATE_FILLED and _more_lines(
            profile, target
        ):
            found.append(
                Link(
                    profile.table, reference.column, reference.table, reference.to_column, "schema"
                )
            )

    if not found and not profile.references:
        # No foreign key declared: a column whose every value is a key of a document.
        # Only for keys that are text: a number is "found" in any table long enough.
        for name, target in documents.items():
            key = target.profile.primary_key
            if name == profile.table or len(key) != 1 or not _more_lines(profile, target):
                continue
            key_column = target.profile.column(key[0])
            if key_column.kind != "text":
                continue
            for column in _own(profile, housekeeping):
                if (
                    column.kind != "text"
                    or column.personal
                    or (column.filled_share(profile.rows_read) or 0) <= DATE_FILLED
                    or not column.distinct
                    or column.distinct > target.profile.rows
                ):
                    continue
                try:
                    values, missing = await profiler.missing_from(
                        profile.table, column.name, name, key[0]
                    )
                except TableProfileError:
                    continue
                if values and missing == 0:
                    found.append(Link(profile.table, column.name, name, key[0], "data"))

    if not found:
        return None

    # Lines may point at several documents: an invoice line at its invoice and at
    # the order it was made from. They belong to the one they cover: nearly every
    # invoice has lines, while only some orders were invoiced.
    def covered(link: Link) -> float:
        target = documents[link.to_table].profile
        return min(1.0, (profile.column(link.column).distinct or 0) / max(target.rows, 1))

    found.sort(
        key=lambda link: (
            -round(covered(link), 2),
            -documents[link.to_table].profile.rows,
            link.to_table,
            link.column,
        )
    )
    return found[0]


def _more_lines(lines: TableProfile, document: _Shape) -> bool:
    return lines.rows >= document.profile.rows
