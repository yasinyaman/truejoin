"""Port: the shape of a table, asked of the database that holds it.

Every figure is an aggregate the source works out; rows are not brought over.
A big table is read in part (``sampled`` says so) within a row limit and a
time limit, and a table that cannot be read at all is an error, not an
empty profile.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from truejoin.domain.dashboards.table_profile import TableProfile, ValueCount


class TableProfileError(RuntimeError):
    """A table that could not be profiled: unknown, unreadable, or too slow."""


class TableProfiler(Protocol):
    async def tables(self) -> dict[str, int | None]:
        """Every table to consider, with the planner's row estimate (None when unknown)."""
        ...

    async def outline(self, table: str) -> TableProfile:
        """The catalog's view of ``table`` only: columns, kinds, keys. No row is read."""
        ...

    async def profile(self, table: str) -> TableProfile:
        """``table`` with each column's figures, from one pass over its rows.

        Raises:
            TableProfileError: When the table is not there or cannot be read.
        """
        ...

    async def values(self, table: str, column: str, limit: int = 12) -> tuple[ValueCount, ...]:
        """The most frequent values of a column, most frequent first.

        Meant for a column with few different values (a status, a kind).

        Raises:
            TableProfileError: For a personal column: its values are not quoted.
        """
        ...

    async def missing_from(self, table: str, column: str, other: str, key: str) -> tuple[int, int]:
        """How many different values ``table.column`` has, and how many of them
        are not a value of ``other.key``.

        (n, 0) with n above zero says every value points at a row of ``other``:
        what a foreign key would say, for a database that declares none.

        Raises:
            TableProfileError: When the two cannot be compared (their types, a
                collation, a refusal).
        """
        ...

    async def lines_add_up(
        self,
        lines: str,
        link: str,
        amounts: Sequence[str],
        document: str,
        key: str,
        totals: Sequence[str],
    ) -> LinesAgainstDocuments:
        """Add up each of ``amounts`` over the lines of every document and say,
        for each pair with one of the document's ``totals``, on how many
        documents the two agree (to rounding).

        This is how a line amount is recognised as the one a document's total
        is made of, without knowing either by name.

        Raises:
            TableProfileError: When the comparison cannot be made.
        """
        ...

    async def json_keys(self, table: str, column: str, limit: int = 50) -> tuple[str, ...]:
        """The keys of a column that holds JSON objects, most frequent first.

        For a name kept once per language. Reads at most ``limit`` values of
        the column; never of a personal one.
        """
        ...


@dataclass(frozen=True, slots=True)
class LinesAgainstDocuments:
    #: Documents that have lines among the rows read.
    documents: int
    #: (line amount, document total) to the number of documents where they agree.
    agreeing: dict[tuple[str, str], int]
    #: Each line amount added up over all the lines read.
    sums: dict[str, Decimal]
