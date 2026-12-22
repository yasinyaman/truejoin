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

import dataclasses
import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from truejoin.domain.dashboards.table_profile import ColumnProfile, Reference, TableProfile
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
#: A number is "found" among the keys of any table long enough, so a link through
#: number keys that the database does not declare is believed only when the lines
#: add up to the document's own total: on this many documents with a total that
#: is not zero, and on this share of them.
PROVEN_DOCUMENTS = 3
PROVEN_SHARE = 0.9
#: How many such links are put to that test for one table, best covered first.
LINKS_TRIED = 3
#: What a table that may be some document's lines, with nothing to show it, is
#: worth beside one whose document is known.
UNSHOWN = 0.6
#: How many tables are offered for one column when a person is asked.
SHORTLIST = 3


@dataclass(frozen=True, slots=True)
class Link:
    """Every row of ``table`` points, through ``column``, at a row of ``to_table``."""

    table: str
    column: str
    to_table: str
    to_column: str
    #: "schema": the database declares it. "data": every value was found there.
    #: "reconciliation": that, and the lines add up to the document's total.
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
    #: Where no document could be shown to be this table's: the documents whose
    #: key holds every value of one of its columns, best covered first. A
    #: person picks, or says none.
    possible: tuple[Link, ...] = ()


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
    #: Tables whose links a person was asked about: nothing more is supposed of them.
    asked: frozenset[str] = frozenset()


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
    profiles = {
        name: _with_whole_amounts(profile, profiles, housekeeping)
        for name, profile in profiles.items()
    }
    shapes = {
        name: _Shape(profile, measures_of(profile, housekeeping), dates_of(profile, housekeeping))
        for name, profile in profiles.items()
    }
    documents = {name: shape for name, shape in shapes.items() if shape.is_document}
    dated = {name: shape for name, shape in shapes.items() if shape.dates}

    candidates: list[FactCandidate] = []
    with_lines: set[str] = set()
    for shape in shapes.values():
        if not shape.measures:
            continue
        link = await _document_of(profiler, shape, documents, housekeeping)
        if link is not None:
            with_lines.add(link.to_table)
            candidates.append(_candidate(shape, link, documents[link.to_table]))
        elif not shape.profile.references:
            # Where nothing shows whose lines these are, a table with a date and no
            # amount of its own may be their document too (an order that keeps no total).
            possible = await _possible_documents(profiler, shape, dated, housekeeping)
            if possible:
                candidates.append(
                    _candidate(
                        shape,
                        None,
                        None if shape.dates else dated[possible[0].to_table],
                        possible,
                    )
                )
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


def _with_whole_amounts(
    profile: TableProfile, profiles: Mapping[str, TableProfile], housekeeping: frozenset[str]
) -> TableProfile:
    """``profile`` with its fixed-point whole columns read as amounts (yen kept as
    ``NUMERIC(12,0)``), where it keeps no amount with decimals and their values
    cannot be another table's keys, which Oracle declares the same way."""
    # shortcut: a table that also keeps a rate with decimals stays as it is; weigh the
    # columns by size if such schemas turn up.
    if measures_of(profile, housekeeping):
        return profile
    keys = [
        key
        for name, other in profiles.items()
        if name != profile.table and len(other.primary_key) == 1
        if (key := other.column(other.primary_key[0])).kind == "integer" and key.minimum is not None
    ]
    pointing = {reference.column for reference in profile.references}

    def amount(column: ColumnProfile) -> bool:
        return (
            column.whole_fixed_point
            and column.maximum is not None
            and column.name not in pointing
            and column.name not in profile.primary_key
            and not any(column.maximum <= key.maximum for key in keys)
        )

    return dataclasses.replace(
        profile,
        columns=tuple(
            dataclasses.replace(c, kind="number") if amount(c) else c for c in profile.columns
        ),
    )


_SAID_BY = {
    "schema": "declared",
    "data": "every value found there",
    "reconciliation": "every value found there, and the lines add up to its total",
}


def _candidate(
    shape: _Shape,
    link: Link | None,
    document: _Shape | None,
    possible: Sequence[Link] = (),
) -> FactCandidate:
    profile = shape.profile
    counted = min(len(shape.measures), MEASURES_COUNTED)
    score = math.log2(1 + profile.rows) * counted
    reasons = [f"{profile.rows} rows", f"{len(shape.measures)} amounts"]
    if link is not None and document is not None:
        reasons.append(
            f"lines of {link.to_table} ({document.profile.rows} rows) through {link.column} "
            f"({_SAID_BY[link.evidence]})"
        )
    if shape.dates:
        reasons.append(f"dated by {', '.join(shape.dates[:3])}")
    elif document is not None:
        reasons.append(f"dated by its document: {', '.join(document.dates[:3])}")
    if possible:
        tables = ", ".join(dict.fromkeys(link.to_table for link in possible))
        reasons.append(f"may be lines of {tables}: nothing shows it, you will be asked")
        if not shape.dates:
            score *= UNSHOWN
    return FactCandidate(
        table=profile.table,
        rows=profile.rows,
        measures=shape.measures,
        dates=shape.dates,
        document=link,
        document_dates=document.dates if document is not None else (),
        score=round(score, 2),
        reasons=tuple(reasons),
        possible=tuple(possible),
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

    numbered: list[tuple[str, str, ColumnProfile]] = []
    if not found and not profile.references:
        # No foreign key declared: a column whose every value is a key of a document.
        # Only for keys that are text: a number is "found" in any table long enough.
        for name, target in documents.items():
            key = target.profile.primary_key
            if name == profile.table or len(key) != 1 or not _more_lines(profile, target):
                continue
            key_column = target.profile.column(key[0])
            if key_column.kind != "text":
                if key_column.kind == "integer":
                    numbered.append((name, key[0], key_column))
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
            found = await _proven_by_sums(profiler, shape, documents, housekeeping, numbered)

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


async def offers(
    profiler: TableProfiler,
    profiles: Mapping[str, TableProfile],
    housekeeping: frozenset[str],
    table: str,
    only: Mapping[str, object] | None = None,
) -> dict[str, list[tuple[Reference, float, bool]]]:
    """For each whole-number column of ``table`` that could point somewhere: the
    tables whose key holds every one of its values, with the share of that
    table's rows it reaches and whether it is named after that key. Those
    named after the key come first, then the best covered.

    Being on this list shows nothing: a small number is a key of every long
    table. It is what a person, or a model, is given to pick from.
    """
    profile = profiles[table]
    found: dict[str, list[tuple[Reference, float, bool]]] = {}
    for column in profile.columns:
        if (
            column.kind != "integer"
            # A key of one column points nowhere; one column of a key of several
            # (an order's number on its lines) does.
            or (column.name,) == tuple(profile.primary_key)
            or column.name in housekeeping
            or not column.distinct
            or column.minimum is None
        ):
            continue
        fitting: list[tuple[Reference, float, bool]] = []
        # Zero is nobody's key: where a column's least value is 0, that is "none".
        none = 1 if column.minimum == 0 else 0
        for name, other in profiles.items():
            if (only is not None and name not in only) or len(other.primary_key) != 1:
                continue
            key = other.column(other.primary_key[0])
            if (
                name == table
                or key.kind != "integer"
                or key.minimum is None
                or (none and key.minimum <= 0)
                or (column.minimum < key.minimum and not none)
                or column.maximum > key.maximum
                or column.distinct - none > other.rows
            ):
                continue
            try:
                values, missing = await profiler.missing_from(table, column.name, name, key.name)
            except TableProfileError:
                continue
            if values > none and missing == none:
                fitting.append(
                    (
                        Reference(column.name, name, key.name, declared=False),
                        min(1.0, column.distinct / max(other.rows, 1)),
                        _named_after(column.name, key.name, name),
                    )
                )
        if fitting:
            fitting.sort(key=lambda f: (not f[2], -round(f[1], 2), f[0].table))
            found[column.name] = fitting
    return found


async def _possible_documents(
    profiler: TableProfiler,
    shape: _Shape,
    documents: Mapping[str, _Shape],
    housekeeping: frozenset[str],
) -> list[Link]:
    """Documents ``shape``'s rows may be lines of, where nothing shows which."""
    longer = {name: d for name, d in documents.items() if _more_lines(shape.profile, d)}
    profiles = {shape.profile.table: shape.profile, **{n: d.profile for n, d in longer.items()}}
    found = await offers(profiler, profiles, housekeeping, shape.profile.table)
    best = [
        (
            covered,
            Link(
                shape.profile.table, reference.column, reference.table, reference.to_column, "data"
            ),
        )
        for fitting in found.values()
        for reference, covered, _ in fitting
        # Lines fill their document's key: every row has one.
        if (shape.profile.column(reference.column).filled_share(shape.profile.rows_read) or 0)
        > DATE_FILLED
    ]
    best.sort(key=lambda b: (-round(b[0], 2), b[1].to_table, b[1].column))
    return [link for _, link in best[:SHORTLIST]]


async def _proven_by_sums(
    profiler: TableProfiler,
    shape: _Shape,
    documents: Mapping[str, _Shape],
    housekeeping: frozenset[str],
    numbered: Sequence[tuple[str, str, ColumnProfile]],
) -> list[Link]:
    """Links through number keys that the lines' own amounts bear out."""
    profile = shape.profile
    possible: list[tuple[float, Link]] = []
    for name, key, key_column in numbered:
        target = documents[name].profile
        for column in _own(profile, housekeeping):
            if (
                column.kind != "integer"
                or column.name in profile.primary_key
                or (column.filled_share(profile.rows_read) or 0) <= DATE_FILLED
                or not column.distinct
                or column.distinct > target.rows
                or column.minimum is None
                or key_column.minimum is None
                or column.minimum < key_column.minimum
                or column.maximum > key_column.maximum
            ):
                continue
            try:
                values, missing = await profiler.missing_from(profile.table, column.name, name, key)
            except TableProfileError:
                continue
            if values and missing == 0:
                covered = min(1.0, column.distinct / max(target.rows, 1))
                possible.append(
                    (covered, Link(profile.table, column.name, name, key, "reconciliation"))
                )

    possible.sort(key=lambda p: (-p[0], p[1].to_table, p[1].column))
    proven: list[Link] = []
    for _, link in possible[:LINKS_TRIED]:
        try:
            compared = await profiler.lines_add_up(
                profile.table,
                link.column,
                shape.measures[:MEASURES_COUNTED],
                link.to_table,
                link.to_column,
                documents[link.to_table].measures[:MEASURES_COUNTED],
            )
        except TableProfileError:
            continue
        if any(
            told >= PROVEN_DOCUMENTS and agreed >= PROVEN_SHARE * told
            for told, agreed in compared.telling.values()
        ):
            proven.append(link)
    return proven


_WORD = re.compile(r"[a-z0-9]+")
#: Letters two words must share from their start to count as one word cut short.
SHORTENED = 4


def _words(name: str) -> list[str]:
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name)
    return _WORD.findall(spaced.lower())


def _named_after(column: str, key: str, table: str) -> bool:
    """Whether ``column`` reads as "``table``'s ``key``": it ends with the key's
    name, and every word before that is a word of the table's name (or one of
    them shortened)."""
    mine, theirs = _words(column), _words(key)
    if not theirs or len(mine) <= len(theirs) or mine[-len(theirs) :] != theirs:
        return False
    table_words = _words(table)

    def same(one: str, other: str) -> bool:
        if one == other:
            return True
        # The column shortens the table's word, never the other way: a
        # "salesman" is not a "sale".
        short, long = one, other
        if not SHORTENED <= len(short) < len(long) or short[0] != long[0]:
            return False
        # Cut short ("categ") or with letters left out ("tmpl"): its letters, in order.
        rest = iter(long)
        return all(letter in rest for letter in short)

    return all(any(same(word, other) for other in table_words) for word in mine[: -len(theirs)])


async def supposed_references(
    profiler: TableProfiler,
    profiles: Mapping[str, TableProfile],
    housekeeping: frozenset[str],
    table: str,
) -> tuple[Reference, ...]:
    """What ``table``'s whole-number columns point at, for a table that declares nothing.

    A number is found among the keys of any table long enough, so being found
    is not enough: the column must also be named after that table's key, and
    after no other table that holds its values. Measured against a schema whose
    declared keys were hidden, 97 in 100 of what this says is what was declared
    and it finds three in ten: it is a supposition, marked as one.
    """
    profile = profiles[table]
    found: list[Reference] = []
    for column in profile.columns:
        if (
            column.kind != "integer"
            or column.name in profile.primary_key
            or column.name in housekeeping
            or not column.distinct
            or column.minimum is None
        ):
            continue
        fitting: list[Reference] = []
        for name, other in profiles.items():
            if len(other.primary_key) != 1:
                continue
            key = other.column(other.primary_key[0])
            if (
                key.kind != "integer"
                or key.minimum is None
                or column.minimum < key.minimum
                or column.maximum > key.maximum
                or column.distinct > other.rows
                or not _named_after(column.name, key.name, name)
            ):
                continue
            try:
                values, missing = await profiler.missing_from(table, column.name, name, key.name)
            except TableProfileError:
                continue
            if values and missing == 0:
                fitting.append(Reference(column.name, name, key.name, declared=False))
        if len(fitting) > 1:
            # "partner" fits a table of partners and one of partners' banks: it
            # names the one whose name says least beside it.
            spelled = set(_words(column.name))
            beside = {r.table: len(set(_words(r.table)) - spelled) for r in fitting}
            least = min(beside.values())
            fitting = [r for r in fitting if beside[r.table] == least]
        if len(fitting) == 1:
            found.append(fitting[0])
    return tuple(found)


def _more_lines(lines: TableProfile, document: _Shape) -> bool:
    return lines.rows >= document.profile.rows
