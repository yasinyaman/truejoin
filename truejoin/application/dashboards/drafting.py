"""Drafts a profile for a fact table the survey found.

Still by shape alone. What it settles: how the lines reach their document,
which column tells one row from another, when the event happened, which
amount is the one the document's own total is made of, and what to break it
down by. What it cannot settle it says so (``unsure``): which rows count is
a matter for the conditions step and, in the end, for a person.
"""

from __future__ import annotations

import asyncio
import dataclasses
import datetime as dt
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from itertools import zip_longest
from typing import Any

from truejoin.application.dashboards.discovery import (
    DATE_FILLED,
    FactCandidate,
    Survey,
    _words,
    supposed_references,
)
from truejoin.application.dashboards.reconciliation import settle
from truejoin.domain.dashboards.identity import output_column
from truejoin.domain.dashboards.pattern import Pattern
from truejoin.domain.dashboards.profile import PROFILE_FORMAT, Profile
from truejoin.domain.dashboards.questions import Choice, Question
from truejoin.domain.dashboards.table_profile import ColumnProfile, Reference, TableProfile
from truejoin.ports.database import SqlReader
from truejoin.ports.dataset_sql import DatasetSqlCompiler, DatasetSqlError
from truejoin.ports.table_profiler import TableProfileError, TableProfiler

#: A breakdown drawn as bars wants few values; more than this goes to a top-N table.
FEW_VALUES = 30
#: Each join further from the fact table makes a breakdown a little less likely the one meant.
HOP = 0.85
#: A value copied onto the row (a status, a code) ranks below the name of a thing pointed at.
RAW_TEXT = 0.7
#: What a breakdown through a link the database does not declare is worth beside
#: one it does, how far such links are followed, and for how many tables.
#: What another column of a joined table is worth beside the table's label, and
#: how many of them are offered for one table.
ATTRIBUTE = 0.85
ATTRIBUTES = 4
ATTRIBUTES_FURTHER = 2
SUPPOSED = 0.8
SUPPOSED_STEPS = 4
SUPPOSED_TABLES = 40
DIMENSIONS = 4
#: How many columns that could name a row are read to find the one people read.
READABLE_TRIED = 4
#: Breakdowns weighed against the data: the best this many by what the catalog says.
WEIGHED = 40
#: Above this many rows the fact table is not grouped two dozen times to rank breakdowns.
WEIGH_MAX_ROWS = 2_000_000
WEIGH_TIMEOUT_SECONDS = 30.0
#: How many pairs of breakdowns with groups of the same sizes are compared.
TWINS_COMPARED = 40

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
    #: Another breakdown that splits the rows exactly as this one does (a code
    #: and its name; two things that go together in this data). It is offered,
    #: and not chosen beside its twin.
    same_as: str | None = None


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
    #: What a person is asked, in order; each settles one of ``unsure``.
    questions: tuple[Question, ...] = ()


class _Builder:
    def __init__(self, dialect: str, found: Survey, names: Mapping[str, str] | None = None) -> None:
        self.dialect = dialect
        self.found = found
        #: An approved catalog's names for tables, in the profile's language.
        self.names: Mapping[str, str] = names or {}
        self.housekeeping = frozenset(found.housekeeping)
        self.profiles = dict(found.profiles)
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
        return self.profiles.get(table)

    async def suppose(self, profiler: TableProfiler, tables: Sequence[str]) -> None:
        """For each of ``tables`` that declares no foreign key, and for what they
        then turn out to point at (two steps), suppose its references."""
        looked: set[str] = set()
        level = list(tables)
        for _ in range(SUPPOSED_STEPS):
            onward: list[str] = []
            for name in level:
                profile = self.profiles.get(name)
                if profile is None or name in looked or len(looked) >= SUPPOSED_TABLES:
                    continue
                looked.add(name)
                if not profile.declares_keys and name not in self.found.asked:
                    # A column an approved catalog links is left as the catalog says.
                    linked = {reference.column for reference in profile.references}
                    supposed = tuple(
                        reference
                        for reference in await supposed_references(
                            profiler, self.profiles, self.housekeeping, name
                        )
                        if reference.column not in linked
                    )
                    if supposed:
                        profile = dataclasses.replace(
                            profile, references=(*profile.references, *supposed)
                        )
                        self.profiles[name] = profile
                onward += [reference.table for reference in profile.references]
            level = onward


def _titled(reference: Reference, names: Mapping[str, str] | None = None) -> str:
    """What to call the thing a column points at.

    An approved catalog's name for the table comes first (``names``): a reviewer
    wrote it for people to read.

    The column says it better than the table does: ``partner_id`` of a table
    ``res_partner`` is a partner, ``categ_id`` a category (the table spells the
    word out), and ``salesman_id`` of a table of users is a salesman. A column
    that is not named "something, then the key" leaves only the table's name.
    """
    if names and names.get(reference.table):
        return names[reference.table]
    mine, key = _words(reference.column), _words(reference.to_column)
    if not key or len(mine) <= len(key) or mine[-len(key) :] != key:
        return _title(reference.table)
    table = _words(reference.table)
    said: list[str] = []
    for word in mine[: -len(key)]:
        full = next((t for t in table if t == word), None) or next(
            (
                t
                for t in table
                if 4 <= len(word) < len(t) and word[0] == t[0] and _in_order(word, t)
            ),
            word,
        )
        said.append(full)
    return _title(" ".join(said))


def _told_apart(
    found: Sequence[Breakdown], tables: Mapping[str, str], names: Mapping[str, str]
) -> list[Breakdown]:
    """``found``, those of one title told apart by the way to each: the region of a
    customer's city and the region of a sales rep are "Region (City)" and "Region
    (Sales rep)", not two charts and two filters called "Region".

    ``tables`` names the table of the fact's and the document's aliases.
    """
    alike: dict[str, list[int]] = {}
    for place, one in enumerate(found):
        if one.same_as is None:  # a twin is not offered: it needs no name of its own
            alike.setdefault(one.title, []).append(place)
    told = list(found)
    for title, places in alike.items():
        if len(places) == 1:
            continue
        ways = [_ways(found[place], tables, names) for place in places]
        for said in zip_longest(*ways, fillvalue=""):
            if len(set(said)) == len(said):
                break
        else:
            said = tuple(found[place].expr for place in places)
        for place, way in zip(places, said, strict=True):
            if way:
                told[place] = replace(found[place], title=f"{title} ({way})")
    return told


def _ways(one: Breakdown, tables: Mapping[str, str], names: Mapping[str, str]) -> list[str]:
    """What the way to ``one`` may be called, best first: the tables it comes from, the
    nearest first, then the columns that lead to it."""
    held = {**tables, **{join["alias"]: join["table"] for join in one.joins}}
    links = [next(iter(join["match"].values())).partition(".") for join in reversed(one.joins)]
    return [
        *(names.get(held[alias]) or _title(held[alias]) for alias, _, _ in links),
        *(_title(column.strip('"`[]')) for _, _, column in links),
    ]


def _in_order(short: str, long: str) -> bool:
    rest = iter(long)
    return all(letter in rest for letter in short)


def _how(reference: Reference) -> dict[str, str]:
    if reference.declared:
        return {"source": "schema", "note": "declared foreign key"}
    if reference.catalogued:
        return {
            "source": "catalog",
            "note": "not declared: approved catalog, borne out by the data",
        }
    if reference.confirmed:
        return {"source": "human", "note": "not declared: confirmed when asked"}
    return {"source": "data", "note": "not declared: named after that key, every value found"}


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
    names: Mapping[str, str] | None = None,
) -> Draft:
    """A profile for ``candidate``, with what it is unsure of.

    Raises:
        DraftError: When the table has no key to tell its rows apart.
    """
    build = _Builder(dialect, found, names)
    fact = found.profiles[candidate.table]
    today = today or dt.datetime.now(dt.UTC).date()
    unsure: set[str] = set()
    questions: list[Question] = []
    notes: list[str] = []
    alternatives: dict[str, tuple[str, ...]] = {}
    joins: list[dict[str, Any]] = []
    roles: dict[str, dict[str, Any]] = {}

    if not fact.primary_key:
        raise DraftError(f"'{fact.table}' has no primary key: its rows cannot be told apart")
    if len(fact.primary_key) == 1:
        roles["row_id"] = {
            "expr": build.column("f", fact.primary_key[0]),
            "evidence": {"source": "schema", "note": "primary key"},
        }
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
                    "note": {
                        "schema": "declared foreign key",
                        "human": "not declared: said when asked",
                    }.get(link.evidence, "every value of the column is a key of the table"),
                },
            }
        )
        roles["document_id"] = {
            "expr": build.column("d", link.to_column),
            "title": {"en": build.names.get(link.to_table) or _title(link.to_table)},
            "evidence": {"source": link.evidence},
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
    roles["date"] = {
        "expr": exprs[0],
        "title": {"en": _title(ranked[0][1].name)},
        "evidence": {"source": "data", "note": "a date nearly every row has, not in the future"},
    }
    if len(exprs) > 1:
        unsure.add("date")
        alternatives["date"] = tuple(exprs[1:])
        questions.append(
            Question(
                about="date",
                ask="Which date is when it happened?",
                choices=tuple(
                    Choice(
                        label=expr,
                        roles={"date": {"expr": expr, "title": {"en": _title(pair[1].name)}}},
                    )
                    for expr, pair in zip(exprs, ranked, strict=True)
                ),
            )
        )

    # -- which amount, which rows ------------------------------------------------
    # A schema that declares no keys still has columns that point somewhere: they
    # are supposed first, so that one of them is not taken for a state or a kind.
    await build.suppose(profiler, [fact.table] + ([document.table] if document else []))
    fact = build.profiles[fact.table]
    document = build.profiles[document.table] if document else None
    settled = await settle(
        profiler, build.column, build.profiles, build.housekeeping, fact, document, candidate,
        build.alias,
    )  # fmt: skip
    notes += settled.notes
    unsure |= settled.unsure
    questions += settled.questions
    header = {"alias": "d", "total": settled.total} if settled.total else None
    roles["measure_1"] = {
        "expr": settled.measure,
        "title": {"en": _title(settled.headline)},
        "evidence": {"source": "reconciliation", "note": "adds up to its document's total"}
        if header
        else {"source": "unstated"},
        **({"unit": settled.unit} if settled.unit else {}),
    }
    joins += [join for join in settled.unit_joins if join not in joins]
    alternatives["measure_1"] = tuple(build.column("f", name) for name in settled.others)
    # The second figure is not another reading of the first (its tax, its gross,
    # the same in another currency): of what is left, a count of things is smaller
    # than a sum of money.
    rest = [n for n in candidate.measures if n != settled.headline and n not in settled.others]
    second = settled.quantity or (
        min(rest, key=lambda name: abs(_number(fact.column(name).maximum))) if rest else None
    )
    if second is not None:
        roles["measure_2"] = {"expr": build.column("f", second), "title": {"en": _title(second)}}

    # -- what to break it down by -------------------------------------------------
    found_dimensions = await _dimensions(profiler, build, fact, document, candidate, languages)
    if compiler is not None and source is not None:
        found_dimensions, weighed = await _weigh(
            compiler, source, dialect, fact, joins, roles["row_id"]["expr"], found_dimensions,
            settled.filters,
        )  # fmt: skip
        if not weighed:
            notes.append("breakdowns were ranked without looking at how they split the rows")
    tables = {"f": fact.table} | ({"d": document.table} if document else {})
    found_dimensions = _told_apart(found_dimensions, tables, build.names)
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
    supposed = [
        dimension.title
        for dimension in chosen
        if any(join["evidence"]["source"] == "data" for join in dimension.joins)
    ]
    if supposed:
        notes.append(
            f"{', '.join(supposed)}: reached through a link the database does not declare "
            "(the column is named after that table's key and every value is a key there); "
            "it is right about 97 times in 100, so look at these breakdowns"
        )

    profile = Profile.model_validate(
        {
            "format": PROFILE_FORMAT,
            "pattern": pattern.ref,
            "dialect": dialect,
            "fact": {
                "alias": "f",
                "table": fact.table,
                "title": {"en": build.names.get(fact.table) or _title(fact.table)},
            },
            "joins": joins,
            "filters": settled.filters,
            "roles": {name: role for name, role in roles.items() if name in pattern.roles},
            **({"header": header} if header else {}),
        }
    )
    # Rows first, then the amount, then the date: the order a person is asked in.
    order = {"rows": 0, "measure": 1, "date": 2}
    questions.sort(key=lambda question: order.get(question.about, 9))
    return Draft(
        profile, frozenset(unsure), alternatives, tuple(notes), tuple(found_dimensions),
        tuple(questions),
    )  # fmt: skip


# -- amounts ----------------------------------------------------------------------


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
                "evidence": _how(reference),
            }
            label = await _label(profiler, build, first, target, languages)
            if label is not None:
                expr, more = label
                found.append(
                    Breakdown(
                        expr,
                        _titled(reference, build.names),
                        column.distinct or 0,
                        near * _trust(reference) * (column.filled_share(rows) or 0),
                        (join, *more),
                        _source(reference),
                        column.filled_share(rows) or 0,
                    )  # fmt: skip
                )
            # What else that table says of the thing in words: a customer's city,
            # a product's group, its name beside its code. Offered, after the label.
            said = expr if label is not None else None
            told = [
                other
                for other in _usable(target)
                if other.kind == "text"
                and other.name not in build.housekeeping
                and other.name not in target.primary_key
                and (other.distinct or 0) >= 2
                and (other.filled_share(target.rows_read) or 0) >= 0.5
                and build.column(first, other.name) != said
            ]
            told.sort(key=lambda other: (other.distinct or 0) > FEW_VALUES)
            for other in told[:ATTRIBUTES]:
                found.append(
                    Breakdown(
                        build.column(first, other.name),
                        f"{_titled(reference, build.names)} {_title(other.name).lower()}",
                        min(other.distinct or 0, column.distinct or 0),
                        near * ATTRIBUTE * _trust(reference) * (column.filled_share(rows) or 0),
                        (join,),
                        _source(reference),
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
                    "evidence": _how(onward),
                }
                label = await _label(profiler, build, second, further, languages)
                if label is not None:
                    expr, more = label
                    found.append(
                        Breakdown(
                            expr,
                            _titled(onward, build.names),
                            min(onward_column.distinct or 0, column.distinct or 0),
                            near
                            * HOP
                            * _trust(reference)
                            * _trust(onward)
                            * (column.filled_share(rows) or 0),
                            (join, *holder_joins, onward_join, *more),
                            _source(reference, onward),
                            column.filled_share(rows) or 0,
                        )  # fmt: skip
                    )
                # And what else that table says in words (a country's name beside its code).
                said = label[0] if label is not None else None
                told = [
                    other
                    for other in _usable(further)
                    if other.kind == "text"
                    and other.name not in build.housekeeping
                    and other.name not in further.primary_key
                    and (other.distinct or 0) >= 2
                    and (other.filled_share(further.rows_read) or 0) >= 0.5
                    and build.column(second, other.name) != said
                ]
                told.sort(key=lambda other: (other.distinct or 0) > FEW_VALUES)
                for other in told[:ATTRIBUTES_FURTHER]:
                    found.append(
                        Breakdown(
                            build.column(second, other.name),
                            f"{_titled(onward, build.names)} {_title(other.name).lower()}",
                            min(other.distinct or 0, onward_column.distinct or 0),
                            near
                            * HOP
                            * ATTRIBUTE
                            * _trust(reference)
                            * _trust(onward)
                            * (column.filled_share(rows) or 0),
                            (join, *holder_joins, onward_join),
                            _source(reference, onward),
                            column.filled_share(rows) or 0,
                        )  # fmt: skip
                    )
                # And once more: a line's product, its model, the model's category.
                for third in further.references:
                    beyond = build.profile_of(third.table)
                    third_column = further.column(third.column)
                    if (
                        beyond is None
                        or third.table in skip_tables
                        or third.table in (reference.table, holder.table, onward.table)
                        or third.column in build.housekeeping
                        or (third_column.filled_share(further.rows_read) or 0) < 0.5
                        or (third_column.distinct or 0) < 2
                    ):
                        continue
                    last = build.alias()
                    third_join = {
                        "alias": last,
                        "table": third.table,
                        "match": {third.to_column: build.column(second, third.column)},
                        "evidence": _how(third),
                    }
                    label = await _label(profiler, build, last, beyond, languages)
                    if label is not None:
                        expr, more = label
                        found.append(
                            Breakdown(
                                expr,
                                _titled(third, build.names),
                                min(
                                    third_column.distinct or 0,
                                    onward_column.distinct or 0,
                                    column.distinct or 0,
                                ),
                                near
                                * HOP
                                * HOP
                                * _trust(reference)
                                * _trust(onward)
                                * _trust(third)
                                * (column.filled_share(rows) or 0),
                                (join, *holder_joins, onward_join, third_join, *more),
                                _source(reference, onward, third),
                                column.filled_share(rows) or 0,
                            )  # fmt: skip
                        )
    found.sort(key=lambda d: (-d.score, d.expr))
    return found


def _source(*references: Reference) -> str:
    """What a breakdown reached through ``references`` rests on."""
    if all(reference.declared for reference in references):
        return "schema"
    if all(reference.declared or reference.catalogued for reference in references):
        return "catalog"
    if all(r.declared or r.confirmed or r.catalogued for r in references):
        return "human"
    return "data"


def _trust(reference: Reference) -> float:
    return 1.0 if reference.declared or reference.confirmed or reference.catalogued else SUPPOSED


def _delegate(
    build: _Builder, table: TableProfile
) -> tuple[str, TableProfile, str, Reference] | None:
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
            return reference.column, target, reference.to_column, reference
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
        through, target, key, reference = delegate
        good = _conventional(build, target) or (
            None if _named_column(build, table) else _named_column(build, target)
        )
        if good is not None:
            inner = build.alias()
            join = {
                "alias": inner,
                "table": target.table,
                "match": {key: build.column(alias, through)},
                "evidence": _how(reference),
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
    if column.kind == "text" and _conventional(build, holder) is None:
        column = await _readable(profiler, holder, column)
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


async def _readable(
    profiler: TableProfiler, table: TableProfile, first: ColumnProfile
) -> ColumnProfile:
    """Of the text columns that differ on nearly every row (a code and a name),
    the one people read: most of its values have a space in them. A code
    (C00012, SP-000431) seldom does, a name (Maden suyu 1 l) mostly does."""
    rows = table.rows_read
    unique = [
        c
        for c in _usable(table)
        if c.kind == "text" and (c.distinct_share(rows) or 0) > DATE_FILLED
    ]
    if len(unique) < 2:
        return first
    best, most = first, -1.0
    for column in unique[:READABLE_TRIED]:
        try:
            values = await profiler.values(table.table, column.name, limit=12)
        except TableProfileError:
            continue
        said = [str(v.value) for v in values if v.value is not None]
        share = sum(" " in value.strip() for value in said) / len(said) if said else 0.0
        if share > most:
            best, most = column, share
    return best


async def _weigh(
    compiler: DatasetSqlCompiler,
    source: SqlReader,
    dialect: str,
    fact: TableProfile,
    base_joins: list[dict[str, Any]],
    row_id: str,
    found: list[Breakdown],
    filters: Sequence[dict[str, Any]] = (),
) -> tuple[list[Breakdown], bool]:
    """Re-rank breakdowns by how they split the rows: one aggregate each, no value read.

    A breakdown where one value holds nearly every row says nothing; one most
    rows lack says little; and one with a group for nearly every row is the
    rows over again. The measure is the evenness of the split (entropy over
    its maximum), times the share of rows that have a value, times the share
    of rows that share their group with another. Two columns that put the
    same rows together (a code and its name) are one breakdown: the first is
    chosen and the other is offered beside it.
    """
    if fact.rows > WEIGH_MAX_ROWS:
        return found, False
    log = "LOG" if dialect == "tsql" else "LN"
    column = output_column(dialect, "x")
    weighed: list[Breakdown] = []
    splits: dict[tuple[int, float, float], list[Breakdown]] = {}
    compared = 0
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
                    # On the rows that count: a column a condition fixes splits nothing.
                    "filters": list(filters),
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
        # Groups of the same sizes may be the same groups (a code and its name) or
        # a coincidence of little data: only the same groups make a twin.
        twin: str | None = None
        for earlier in splits.setdefault(split, []):
            if compared >= TWINS_COMPARED:
                break
            compared += 1
            if await _same_groups(
                compiler, source, dialect, fact, base_joins, row_id, earlier, dimension, groups,
                filters,
            ):  # fmt: skip
                twin = earlier.expr
                break
        if twin is None:
            splits[split].append(dimension)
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
                twin,
            )  # fmt: skip
        )
    if not asked:
        return found, False
    weighed.sort(key=lambda d: (-d.score, d.expr))
    return weighed, True


async def _same_groups(
    compiler: DatasetSqlCompiler,
    source: SqlReader,
    dialect: str,
    fact: TableProfile,
    base_joins: list[dict[str, Any]],
    row_id: str,
    one: Breakdown,
    other: Breakdown,
    groups: int,
    filters: Sequence[dict[str, Any]] = (),
) -> bool:
    """Whether two breakdowns with ``groups`` groups each put the same rows together."""
    joins = list(base_joins)
    for join in (*one.joins, *other.joins):
        if join not in joins:
            joins.append(join)
    x, y = output_column(dialect, "x"), output_column(dialect, "y")
    try:
        probe = Profile.model_validate(
            {
                "format": PROFILE_FORMAT,
                "pattern": "probe@0",
                "dialect": dialect,
                "fact": {"alias": "f", "table": fact.table},
                "joins": joins,
                "filters": list(filters),
                "roles": {"row_id": {"expr": row_id}},
            }
        )
        dataset = compiler.compile(probe, extra={"x": one.expr, "y": other.expr})
        rows = await asyncio.wait_for(
            source.execute_query(
                f"SELECT COUNT(*) AS pairs FROM (SELECT {x}, {y} FROM ({dataset.sql}) q "
                f"WHERE {x} IS NOT NULL OR {y} IS NOT NULL GROUP BY {x}, {y}) g"
            ),
            WEIGH_TIMEOUT_SECONDS,
        )
    except Exception:  # cannot be compared: not known to be the same
        return False
    row = {str(key).lower(): value for key, value in rows[0].items()}
    return int(row["pairs"] or 0) == groups


def _fill_of(dimension: Breakdown) -> float:
    return dimension.filled or 1.0


def _choose(found: list[Breakdown]) -> list[Breakdown]:
    """The best four, those with few values first: the first two are drawn as bars."""
    chosen: list[Breakdown] = []
    for dimension in found:  # best first
        if len(chosen) == DIMENSIONS:
            break
        if dimension.same_as is None and dimension.expr not in [c.expr for c in chosen]:
            chosen.append(dimension)
    return sorted(chosen, key=lambda d: d.values > FEW_VALUES)


def offered_breakdowns(found: Sequence[Breakdown], limit: int = 12) -> list[Breakdown]:
    """What a person picks the breakdowns from: the best first, one of each pair
    that splits the rows the same way, at most ``limit``."""
    offered: list[Breakdown] = []
    for dimension in found:
        if dimension.same_as is None and dimension.expr not in [o.expr for o in offered]:
            offered.append(dimension)
        if len(offered) == limit:
            break
    return offered


def with_breakdowns(profile: Profile, picked: Sequence[Breakdown]) -> Profile:
    """``profile`` broken down by ``picked`` (at most four; those with few values
    first, as the pattern draws the first two as bars), keeping only the joins
    that something still reads: a join nothing reads could still drop rows."""
    if len(picked) > DIMENSIONS:
        raise ValueError(f"at most {DIMENSIONS} breakdowns")
    data = profile.model_dump(mode="json", exclude_none=True, exclude={"certification"})
    roles = {k: v for k, v in data["roles"].items() if not k.startswith("dimension_")}
    joins = list(data["joins"])
    ordered = sorted(picked, key=lambda d: d.values > FEW_VALUES)
    for number, dimension in enumerate(ordered, start=1):
        roles[f"dimension_{number}"] = {
            "expr": dimension.expr,
            "title": {"en": dimension.title},
            "evidence": {"source": "human", "note": "picked from the breakdowns found"},
        }
        for join in dimension.joins:
            # One draft gives one alias one table: a join kept under its alias is this one.
            held = next((j for j in joins if j["alias"] == join["alias"]), None)
            if held is None:
                joins.append(dict(join))
            elif held["table"] != join["table"]:
                raise ValueError(f"alias '{join['alias']}' names two tables")
    data["roles"] = roles

    def reads(alias: str, texts: Sequence[str]) -> bool:
        pattern = re.compile(rf"(?<![\w.]){re.escape(alias)}\.")
        return any(pattern.search(text) for text in texts)

    # Drop joins nothing reads, until none is left to drop (one may read another).
    while True:
        texts = [str(role.get(part, "")) for role in roles.values() for part in ("expr", "unit")]
        texts += [str(f.get("expr", "")) for f in data.get("filters", [])]
        header = data.get("header") or {}
        texts += [str(v) for v in header.values()]
        texts += [str(v) for join in joins for v in join["match"].values()]
        idle = [join for join in joins if not reads(join["alias"], texts)]
        if not idle:
            break
        joins = [join for join in joins if join not in idle]
    data["joins"] = joins
    return Profile.model_validate(data)
