"""What a table looks like from its catalog entry and one pass over its rows.

Discovery reads tables through this and nothing else: the shape of each
column (its kind, how often it is empty, how many different values it has,
the range of a number or a date), never the rows themselves. A column that
looks personal is profiled like any other but no value of it is kept.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

ColumnKind = Literal["integer", "number", "date", "datetime", "text", "boolean", "json", "other"]

_KINDS: tuple[tuple[ColumnKind, re.Pattern[str]], ...] = (
    ("boolean", re.compile(r"^(bool|boolean|bit)\b")),
    ("json", re.compile(r"^(json|jsonb)\b")),
    ("datetime", re.compile(r"^(timestamp|datetime|smalldatetime)")),
    ("date", re.compile(r"^date\b")),
    ("integer", re.compile(r"^(tinyint|smallint|mediumint|int|integer|bigint|serial|bigserial|hugeint)\b")),
    ("number", re.compile(r"^(numeric|decimal|dec|number|double|float|real|money|smallmoney)")),
    ("text", re.compile(r"^(char|character|varchar|nvarchar|nchar|text|tinytext|mediumtext|longtext|ntext|citext|uuid|uniqueidentifier|string|enum|bpchar|clob|nclob|varchar2|nvarchar2)")),
)  # fmt: skip


#: NUMBER(8), DECIMAL(10,0), NUMERIC(10, 0): fixed point with nothing after the point.
_FIXED_POINT = re.compile(r"(number|numeric|decimal|dec)\b", re.IGNORECASE)
_WHOLE = re.compile(r"^(number|numeric|decimal|dec)\s*\(\s*\d+\s*(,\s*0\s*)?\)")


def kind_of(db_type: str, scale: int | None = None) -> ColumnKind:
    """The kind of a column, from the type its database gives it."""
    lowered = (db_type or "").strip().lower()
    for kind, pattern in _KINDS:
        if pattern.search(lowered):
            # A fixed-point number with nothing after the point is an integer in all
            # but name, as Oracle declares keys (NUMBER(8)) and as DuckDB then reads
            # them (DECIMAL(8,0)). Kept apart, such keys were taken for amounts.
            if kind == "number" and (
                (scale == 0 and lowered.startswith("number")) or _WHOLE.search(lowered)
            ):
                return "integer"
            return kind
    return "other"


@dataclass(frozen=True, slots=True)
class ColumnProfile:
    name: str
    kind: ColumnKind
    db_type: str
    #: Of the rows read: how many are empty, how many different values there are.
    #: None when the database was not asked (a kind that cannot be counted) or
    #: could not answer.
    nulls: int | None = None
    distinct: int | None = None
    #: The range of a number or a date; None for other kinds and for personal columns.
    minimum: Any = None
    maximum: Any = None
    #: Looks like personal data by its name: counted, never quoted.
    personal: bool = False

    @property
    def whole_fixed_point(self) -> bool:
        """An integer its database declares as fixed point: a key as Oracle keeps
        them, or an amount kept without decimals."""
        return self.kind == "integer" and bool(_FIXED_POINT.match(self.db_type.strip()))

    def filled_share(self, rows: int) -> float | None:
        """The share of rows read where this column has a value."""
        if self.nulls is None or rows == 0:
            return None
        return 1 - self.nulls / rows

    def distinct_share(self, rows: int) -> float | None:
        """Different values per filled row: 1.0 is a key, near 0 is a category."""
        if self.distinct is None or self.nulls is None or rows - self.nulls <= 0:
            return None
        return self.distinct / (rows - self.nulls)


@dataclass(frozen=True, slots=True)
class Reference:
    """This table's column pointing at another table's key.

    ``declared`` says the database states it as a foreign key. One that is not
    was supposed from the data and the column's name, and may be wrong.
    """

    column: str
    table: str
    to_column: str
    declared: bool = True
    #: Not declared, and a person said it is right when asked.
    confirmed: bool = False
    #: Not declared: an approved catalog says so, and the data bears it out here.
    catalogued: bool = False


@dataclass(frozen=True, slots=True)
class TableProfile:
    table: str
    #: The planner's estimate of the whole table; None when it has none.
    rows_estimate: int | None
    #: How many rows the figures below were worked out from.
    rows_read: int
    #: Whether that was a part of the table and not all of it.
    sampled: bool
    columns: tuple[ColumnProfile, ...]
    primary_key: tuple[str, ...] = ()
    references: tuple[Reference, ...] = ()
    #: Why some figure is missing, in words, when one is.
    notes: tuple[str, ...] = ()

    @property
    def declares_keys(self) -> bool:
        """Whether the database itself says what any column here points at."""
        return any(reference.declared for reference in self.references)

    @property
    def rows(self) -> int:
        """The best figure for how many rows the table has."""
        if self.sampled and self.rows_estimate:
            return max(self.rows_estimate, self.rows_read)
        return self.rows_read

    def column(self, name: str) -> ColumnProfile:
        for column in self.columns:
            if column.name == name:
                return column
        raise KeyError(name)


@dataclass(frozen=True, slots=True)
class ValueCount:
    value: Any
    rows: int
