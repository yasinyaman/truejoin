"""Drafts a profile for a fact table the survey found.

Still by shape alone. What it settles: how the lines reach their document,
which column tells one row from another, when the event happened, which
amount is the one the document's own total is made of, and what to break it
down by. What it cannot settle it says so (``unsure``): which rows count is
a matter for the conditions step and, in the end, for a person.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from truejoin.application.dashboards.discovery import (
    DATE_FILLED,
    FactCandidate,
    Survey,
    measures_of,
)
from truejoin.domain.dashboards.identity import output_column
from truejoin.domain.dashboards.pattern import Pattern
from truejoin.domain.dashboards.profile import PROFILE_FORMAT, Profile
from truejoin.domain.dashboards.table_profile import ColumnProfile, TableProfile
from truejoin.ports.database import SqlReader
from truejoin.ports.dataset_sql import DatasetSqlCompiler, DatasetSqlError
from truejoin.ports.table_profiler import TableProfileError, TableProfiler

#: A line amount is the one a total is made of when they agree on this share of documents.
RECONCILED_SHARE = 0.95
#: A breakdown drawn as bars wants few values; more than this goes to a top-N table.
FEW_VALUES = 30
#: Each join further from the fact table makes a breakdown a little less likely the one meant.
HOP = 0.85
#: A value copied onto the row (a status, a code) ranks below the name of a thing pointed at.
RAW_TEXT = 0.7
DIMENSIONS = 4
#: Breakdowns weighed against the data: the best this many by what the catalog says.
WEIGHED = 24
#: Above this many rows the fact table is not grouped two dozen times to rank breakdowns.
WEIGH_MAX_ROWS = 2_000_000
WEIGH_TIMEOUT_SECONDS = 30.0

_PLAIN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_LONG_TEXT = frozenset({"text", "tinytext", "mediumtext", "longtext", "ntext", "clob", "nclob"})
_TEXT_CAST = {
    "postgres": "VARCHAR",
    "mysql": "CHAR",
    "tsql": "VARCHAR(64)",
    "oracle": "VARCHAR2(64)",
}


class DraftError(RuntimeError):
    """A table no profile can be drafted for."""


@dataclass(frozen=True, slots=True)
class Breakdown:
    """Something to break the amounts down by: an expression and the joins it needs."""

    expr: str
    title: str
    values: int
    score: float
    joins: tuple[dict[str, Any], ...]
    evidence: str
    #: The share of rows with a value, as the catalog figures say (part of ``score``).
    filled: float = 1.0


@dataclass(frozen=True, slots=True)
class Draft:
    profile: Profile
    #: Aspects this draft does not vouch for: "rows", "measure", "date".
    unsure: frozenset[str]
    #: For a role, what else was considered, best first: what a person is offered.
    alternatives: dict[str, tuple[str, ...]] = field(default_factory=dict)
    notes: tuple[str, ...] = ()
    #: Every breakdown found, best first, with the joins each needs: the first
    #: four are in the profile, the rest are what a person can swap in.
    breakdowns: tuple[Breakdown, ...] = ()


class _Builder:
    def __init__(self, dialect: str, found: Survey) -> None:
        self.dialect = dialect
        self.found = found
        self.housekeeping = frozenset(found.housekeeping)
        self._aliases = 0

    def column(self, alias: str, name: str) -> str:
        if _PLAIN.match(name):
            return f"{alias}.{name}"
        if self.dialect == "mysql":
            return f"{alias}.`{name.replace('`', '``')}`"
        if self.dialect == "tsql":
            return f"{alias}.[{name.replace(']', ']]')}]"
        return f'{alias}."{name.replace(chr(34), chr(34) * 2)}"'

    def alias(self) -> str:
        self._aliases += 1
        return f"t{self._aliases}"

    def profile_of(self, table: str) -> TableProfile | None:
        return self.found.profiles.get(table)


def _title(name: str) -> str:
    words = name.strip("_").replace("_", " ").strip()
    return words[:1].upper() + words[1:] if words else name


async def draft(
    profiler: TableProfiler,
    found: Survey,
    candidate: FactCandidate,
    *,
    pattern: Pattern,
    dialect: str,
    languages: Sequence[str] = ("en",),
    today: dt.date | None = None,
    compiler: DatasetSqlCompiler | None = None,
    source: SqlReader | None = None,
) -> Draft:
    """A profile for ``candidate``, with what it is unsure of.

    Raises:
        DraftError: When the table has no key to tell its rows apart.
    """
    build = _Builder(dialect, found)
    fact = found.profiles[candidate.table]
    today = today or dt.datetime.now(dt.UTC).date()
    unsure = {"rows"}  # which rows count is not looked into here
    notes: list[str] = []
    alternatives: dict[str, tuple[str, ...]] = {}
    joins: list[dict[str, Any]] = []
    roles: dict[str, dict[str, Any]] = {}

    if not fact.primary_key:
        raise DraftError(f"'{fact.table}' has no primary key: its rows cannot be told apart")
    if len(fact.primary_key) == 1:
        roles["row_id"] = {"expr": build.column("f", fact.primary_key[0])}
    else:
        cast = _TEXT_CAST[dialect]
        parts = [f"CAST({build.column('f', key)} AS {cast})" for key in fact.primary_key]
        roles["row_id"] = {"expr": "CONCAT(" + ", '-', ".join(parts) + ")"}

    document: TableProfile | None = None
    if candidate.document is not None:
        link = candidate.document
        document = found.profiles[link.to_table]
        joins.append(
            {
                "alias": "d",
                "table": link.to_table,
                "match": {link.to_column: build.column("f", link.column)},
                "type": "inner",
                "evidence": {
                    "source": link.evidence,
                    "note": "declared foreign key"
                    if link.evidence == "schema"
                    else "every value of the column is a key of the table",
                },
            }
        )
        roles["document_id"] = {
            "expr": build.column("d", link.to_column),
            "title": {"en": link.to_table},
        }

    # -- when it happened ------------------------------------------------------
    dated = [("d", document.column(name)) for name in candidate.document_dates] if document else []
    dated += [("f", fact.column(name)) for name in candidate.dates]
    if not dated:
        raise DraftError(f"'{fact.table}' has no date, on itself or on its document")
    past = [(a, c) for a, c in dated if (_day(c.maximum) or today) <= today]
    if past and len(past) < len(dated):
        notes.append("dates that run into the future were taken for plans, not events")
    ranked = sorted(
        past or dated, key=lambda pair: (_day(pair[1].maximum) or today, pair[0] != "d")
    )
    exprs = [_date_expr(build.column(alias, column.name), column) for alias, column in ranked]
    roles["date"] = {"expr": exprs[0], "title": {"en": _title(ranked[0][1].name)}}
    if len(exprs) > 1:
        unsure.add("date")
        alternatives["date"] = tuple(exprs[1:])

    # -- which amount ------------------------------------------------------------
    header: dict[str, str] | None = None
    amounts = list(candidate.measures)
    headline, second, sure = amounts[0], None, False
    if document is not None and candidate.document is not None:
        totals = list(measures_of(document, build.housekeeping))
        try:
            compared = await profiler.lines_add_up(
                fact.table, candidate.document.column, amounts,
                document.table, candidate.document.to_column, totals,
            )  # fmt: skip
        except TableProfileError as error:
            notes.append(f"lines could not be compared with their documents: {error}")
            compared = None
        if compared is not None and compared.documents:
            needed = math.ceil(RECONCILED_SHARE * compared.documents)
            made_of = {}
            for (amount, total), agreeing in compared.agreeing.items():
                if agreeing >= needed and amount not in made_of:
                    made_of[amount] = total
            if made_of:
                headline, sure, others = _headline(list(made_of), compared.sums)
                header = {"alias": "d", "total": build.column("d", made_of[headline])}
                alternatives["measure_1"] = tuple(build.column("f", a) for a in others)
                different = [
                    a for a in others if not _close(compared.sums[a], compared.sums[headline])
                ]
                second = different[0] if different else None
            else:
                # Nothing agrees: the amount that comes to the most is the likeliest money.
                headline = max(amounts, key=lambda name: abs(compared.sums[name]))
                notes.append("no line amount adds up to a total of its document")
    # An amount that adds up to its document's total is the right column, and may
    # still be in the wrong unit (a currency per document): that is not looked into
    # here, so the figure is not vouched for yet.
    del sure
    unsure.add("measure")
    roles["measure_1"] = {
        "expr": build.column("f", headline),
        "title": {"en": _title(headline)},
        "evidence": {"source": "reconciliation", "note": "adds up to its document's total"}
        if header
        else {"source": "unstated"},
    }
    rest = [a for a in amounts if a != headline]
    if second is None and rest:
        # Of what is left, a count of things is smaller than a sum of money.
        second = min(rest, key=lambda name: abs(_number(fact.column(name).maximum)))
    if second is not None:
        roles["measure_2"] = {"expr": build.column("f", second), "title": {"en": _title(second)}}

    # -- what to break it down by -------------------------------------------------
    found_dimensions = await _dimensions(profiler, build, fact, document, candidate, languages)
    if compiler is not None and source is not None:
        found_dimensions, weighed = await _weigh(
            compiler, source, dialect, fact, joins, roles["row_id"]["expr"], found_dimensions
        )
        if not weighed:
            notes.append("breakdowns were ranked without looking at how they split the rows")
    chosen = _choose(found_dimensions)
    for number, dimension in enumerate(chosen, start=1):
        roles[f"dimension_{number}"] = {
            "expr": dimension.expr,
            "title": {"en": dimension.title},
            "evidence": {"source": dimension.evidence},
        }
        for join in dimension.joins:
            if join not in joins:
                joins.append(join)
    alternatives["dimensions"] = tuple(d.expr for d in found_dimensions if d not in chosen)[:12]

    profile = Profile.model_validate(
        {
            "format": PROFILE_FORMAT,
            "pattern": pattern.ref,
            "dialect": dialect,
            "fact": {"alias": "f", "table": fact.table},
            "joins": joins,
            "filters": [],
            "roles": {name: role for name, role in roles.items() if name in pattern.roles},
            **({"header": header} if header else {}),
        }
    )
    return Draft(profile, frozenset(unsure), alternatives, tuple(notes), tuple(found_dimensions))


# -- amounts ----------------------------------------------------------------------


def _close(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= max(Decimal("0.01"), abs(b) * Decimal("0.005"))


def _headline(made_of: list[str], sums: dict[str, Decimal]) -> tuple[str, bool, list[str]]:
    """Of the amounts that add up to a total: the one to show, whether that is
    certain, and the others."""
    # Net, tax and gross all add up to their own totals; net + tax = gross tells
    # them apart, and the larger part of the two is the net amount.
    for whole in made_of:
        for part in made_of:
            for other in made_of:
                if len({whole, part, other}) == 3 and _close(sums[part] + sums[other], sums[whole]):
                    if sums[part] >= sums[other]:
                        return part, True, [a for a in made_of if a != part]
    groups: list[list[str]] = []
    for amount in made_of:
        for group in groups:
            if _close(sums[amount], sums[group[0]]):
                group.append(amount)
                break
        else:
            groups.append([amount])
    # Amounts that come to the same are one answer; different sums are a choice.
    groups.sort(key=lambda group: -abs(sums[group[0]]))
    first = groups[0][0]
    return first, len(groups) == 1, [a for a in made_of if a != first]


def _number(value: Any) -> Decimal:
    try:
        return Decimal(str(value))
    except Exception:
        return Decimal(0)


# -- dates ------------------------------------------------------------------------


def _day(value: Any) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def _date_expr(column: str, profile: ColumnProfile) -> str:
    return f"CAST({column} AS DATE)" if profile.kind == "datetime" else column


# -- breakdowns -------------------------------------------------------------------


async def _dimensions(
    profiler: TableProfiler,
    build: _Builder,
    fact: TableProfile,
    document: TableProfile | None,
    candidate: FactCandidate,
    languages: Sequence[str],
) -> list[Breakdown]:
    found: list[Breakdown] = []
    link_column = candidate.document.column if candidate.document else None
    sources = [("f", fact, 1.0)] + ([("d", document, 0.9)] if document else [])
    skip_tables = {fact.table} | ({document.table} if document else set())

    for alias, table, near in sources:
        rows = table.rows_read
        pointing = {reference.column for reference in table.references}
        for column in table.columns:
            if (
                column.name in build.housekeeping
                or column.name in table.primary_key
                or column.name in pointing
                or (alias == "f" and column.name == link_column)
                or column.personal
                or column.kind != "text"
                or column.db_type.lower() in _LONG_TEXT
                or (column.filled_share(rows) or 0) < 0.5
                or (column.distinct or 0) < 2
                # Different on nearly every row: a number of the document, not a group of them.
                or (column.distinct_share(rows) or 0) > DATE_FILLED
            ):
                continue
            found.append(
                Breakdown(
                    build.column(alias, column.name),
                    _title(column.name),
                    column.distinct or 0,
                    near * RAW_TEXT * (column.filled_share(rows) or 0),
                    (),
                    "data",
                    column.filled_share(rows) or 0,
                )  # fmt: skip
            )
        for reference in table.references:
            column = table.column(reference.column)
            target = build.profile_of(reference.table)
            if (
                target is None
                or reference.table in skip_tables
                or reference.column in build.housekeeping
                or (column.filled_share(rows) or 0) < 0.5
                or (column.distinct or 0) < 2
            ):
                continue
            first = build.alias()
            join = {
                "alias": first,
                "table": reference.table,
                "match": {reference.to_column: build.column(alias, reference.column)},
                "evidence": {"source": "schema", "note": "declared foreign key"},
            }
            label = await _label(profiler, build, first, target, languages)
            if label is not None:
                expr, more = label
                found.append(
                    Breakdown(
                        expr,
                        _title(reference.table),
                        column.distinct or 0,
                        near * (column.filled_share(rows) or 0),
                        (join, *more),
                        "schema",
                        column.filled_share(rows) or 0,
                    )  # fmt: skip
                )
            # One step further: what the thing pointed at is itself grouped by.
            holder, holder_alias, holder_joins = _holder(build, first, target)
            for onward in holder.references:
                further = build.profile_of(onward.table)
                onward_column = holder.column(onward.column)
                if (
                    further is None
                    or onward.table in skip_tables
                    or onward.table in (reference.table, holder.table)
                    or onward.column in build.housekeeping
                    or (onward_column.filled_share(holder.rows_read) or 0) < 0.5
                    or (onward_column.distinct or 0) < 2
                ):
                    continue
                second = build.alias()
                onward_join = {
                    "alias": second,
                    "table": onward.table,
                    "match": {onward.to_column: build.column(holder_alias, onward.column)},
                    "evidence": {"source": "schema", "note": "declared foreign key"},
                }
                label = await _label(profiler, build, second, further, languages)
                if label is not None:
                    expr, more = label
                    found.append(
                        Breakdown(
                            expr,
                            _title(onward.table),
                            min(onward_column.distinct or 0, column.distinct or 0),
                            near * HOP * (column.filled_share(rows) or 0),
                            (join, *holder_joins, onward_join, *more),
                            "schema",
                            column.filled_share(rows) or 0,
                        )  # fmt: skip
                    )
    found.sort(key=lambda d: (-d.score, d.expr))
    return found


def _delegate(build: _Builder, table: TableProfile) -> tuple[str, TableProfile, str] | None:
    """A table that keeps its description in another, one row to one: where, and through what."""
    for reference in table.references:
        column = table.column(reference.column)
        target = build.profile_of(reference.table)
        if (
            target is not None
            and reference.table != table.table
            and reference.column not in build.housekeeping
            and (column.filled_share(table.rows_read) or 0) > DATE_FILLED
            and (column.distinct_share(table.rows_read) or 0) > DATE_FILLED
        ):
            return reference.column, target, reference.to_column
    return None


def _usable(table: TableProfile) -> list[ColumnProfile]:
    return [
        c
        for c in table.columns
        if c.name not in table.primary_key
        and not c.personal
        and c.db_type.lower() not in _LONG_TEXT
    ]


def _conventional(build: _Builder, table: TableProfile) -> ColumnProfile | None:
    """The column this schema keeps names in everywhere, if the table has it."""
    for column in _usable(table):
        if column.name in build.housekeeping and column.kind in ("text", "json"):
            return column
    return None


def _named_column(build: _Builder, table: TableProfile) -> ColumnProfile | None:
    """The column that names a row of ``table``, if it has one.

    The schema's own convention first. Failing that, a text column that
    differs on nearly every row; failing that, a JSON column nearly every row
    fills (a name kept per language).
    """
    rows = table.rows_read
    conventional = _conventional(build, table)
    if conventional is not None:
        return conventional
    for column in _usable(table):
        if column.kind == "text" and (column.distinct_share(rows) or 0) > DATE_FILLED:
            return column
    for column in _usable(table):
        if column.kind == "json" and (column.filled_share(rows) or 0) > DATE_FILLED:
            return column
    return None


def _holder(
    build: _Builder, alias: str, table: TableProfile
) -> tuple[TableProfile, str, tuple[dict[str, Any], ...]]:
    """``table``, or the table it delegates its description to, with the join that gets there.

    A table with the schema's naming column describes itself. One without it
    that points, one row to one, at a table that has it (a variant at its
    product, a login at its person) is described there. Only then does a
    column that merely looks like a name count.
    """
    if _conventional(build, table) is not None:
        return table, alias, ()
    delegate = _delegate(build, table)
    if delegate is not None:
        through, target, key = delegate
        good = _conventional(build, target) or (
            None if _named_column(build, table) else _named_column(build, target)
        )
        if good is not None:
            inner = build.alias()
            join = {
                "alias": inner,
                "table": target.table,
                "match": {key: build.column(alias, through)},
                "evidence": {"source": "schema", "note": "declared foreign key"},
            }
            return target, inner, (join,)
    return table, alias, ()


async def _label(
    profiler: TableProfiler,
    build: _Builder,
    alias: str,
    table: TableProfile,
    languages: Sequence[str],
) -> tuple[str, tuple[dict[str, Any], ...]] | None:
    """The expression that names a row of ``table``, and any join it needs."""
    holder, holder_alias, joins = _holder(build, alias, table)
    column = _named_column(build, holder)
    if column is None:
        return None
    named = build.column(holder_alias, column.name)
    if column.kind == "text":
        return named, joins
    if build.dialect != "postgres":
        return None
    try:
        keys = await profiler.json_keys(holder.table, column.name)
    except TableProfileError:
        return None
    if not keys:
        return None
    wanted = [k for lang in languages for k in keys if k.lower().startswith(lang.lower())]
    wanted = list(dict.fromkeys(wanted)) or [keys[0]]
    parts = [f"{named}->>'{key}'" for key in wanted if "'" not in key]
    if not parts:
        return None
    return (parts[0] if len(parts) == 1 else f"COALESCE({', '.join(parts)})"), joins


async def _weigh(
    compiler: DatasetSqlCompiler,
    source: SqlReader,
    dialect: str,
    fact: TableProfile,
    base_joins: list[dict[str, Any]],
    row_id: str,
    found: list[Breakdown],
) -> tuple[list[Breakdown], bool]:
    """Re-rank breakdowns by how they split the rows: one aggregate each, no value read.

    A breakdown where one value holds nearly every row says nothing; one most
    rows lack says little; and one with a group for nearly every row is the
    rows over again. The measure is the evenness of the split (entropy over
    its maximum), times the share of rows that have a value, times the share
    of rows that share their group with another. Two columns that split the
    rows identically (a code and its name) are one breakdown: the first stays.
    """
    if fact.rows > WEIGH_MAX_ROWS:
        return found, False
    log = "LOG" if dialect == "tsql" else "LN"
    column = output_column(dialect, "x")
    weighed: list[Breakdown] = []
    splits: set[tuple[int, float, float]] = set()
    asked = False
    for dimension in found[:WEIGHED]:
        joins = [*base_joins, *(j for j in dimension.joins if j not in base_joins)]
        try:
            probe = Profile.model_validate(
                {
                    "format": PROFILE_FORMAT,
                    "pattern": "probe@0",
                    "dialect": dialect,
                    "fact": {"alias": "f", "table": fact.table},
                    "joins": joins,
                    "roles": {"row_id": {"expr": row_id}},
                }
            )
            dataset = compiler.compile(probe, extra={"x": dimension.expr})
            rows = await asyncio.wait_for(
                source.execute_query(
                    f"SELECT COUNT(*) AS k, SUM(g.n) AS filled, SUM(g.n * {log}(g.n)) AS nlogn, "
                    f"(SELECT COUNT(*) FROM ({dataset.sql}) a) AS everything "
                    f"FROM (SELECT COUNT(*) AS n FROM ({dataset.sql}) q "
                    f"WHERE {column} IS NOT NULL GROUP BY {column}) g"
                ),
                WEIGH_TIMEOUT_SECONDS,
            )
        except (DatasetSqlError, ValueError, TimeoutError):
            continue
        except Exception:  # the database refused this one: leave it out, keep the rest
            continue
        asked = True
        row = {str(key).lower(): value for key, value in rows[0].items()}
        groups, filled, everything = (
            int(row["k"] or 0),
            float(row["filled"] or 0),
            float(row["everything"] or 0),
        )
        if groups < 2 or not filled or not everything:
            continue
        split = (groups, filled, round(float(row["nlogn"] or 0), 6))
        if split in splits:
            continue
        splits.add(split)
        entropy = math.log(filled) - float(row["nlogn"] or 0) / filled
        evenness = max(0.0, min(1.0, entropy / math.log(groups))) * (1 - groups / filled)
        near = dimension.score / max(_fill_of(dimension), 1e-9)
        weighed.append(
            Breakdown(
                dimension.expr,
                dimension.title,
                groups,
                near * (filled / everything) * evenness,
                dimension.joins,
                dimension.evidence,
                dimension.filled,
            )  # fmt: skip
        )
    if not asked:
        return found, False
    weighed.sort(key=lambda d: (-d.score, d.expr))
    return weighed, True


def _fill_of(dimension: Breakdown) -> float:
    return dimension.filled or 1.0


def _choose(found: list[Breakdown]) -> list[Breakdown]:
    """The best four, those with few values first: the first two are drawn as bars."""
    chosen: list[Breakdown] = []
    for dimension in found:  # best first
        if len(chosen) == DIMENSIONS:
            break
        if dimension.expr not in [c.expr for c in chosen]:
            chosen.append(dimension)
    return sorted(chosen, key=lambda d: d.values > FEW_VALUES)
