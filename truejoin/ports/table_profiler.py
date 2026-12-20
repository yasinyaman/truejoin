"""Port: the shape of a table, asked of the database that holds it.

Every figure is an aggregate the source works out; rows are not brought over.
A big table is read in part (``sampled`` says so) within a row limit and a
time limit, and a table that cannot be read at all is an error, not an
empty profile.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol

from truejoin.domain.dashboards.formulas import Formula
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
        only: tuple[str, Any] | None = None,
    ) -> LinesAgainstDocuments:
        """Add up each of ``amounts`` over the lines of every document and say,
        for each pair with one of the document's ``totals``, on how many
        documents the two agree (to rounding). With ``only`` (a column and a
        value), the lines that have that value there and no others.

        This is how a line amount is recognised as the one a document's total
        is made of, without knowing either by name.

        Raises:
            TableProfileError: When the comparison cannot be made.
        """
        ...

    async def formulas_add_up(
        self,
        lines: str,
        link: str,
        formulas: Sequence[Formula],
        document: str,
        key: str,
        totals: Sequence[str],
    ) -> LinesAgainstDocuments:
        """``lines_add_up`` for amounts that are worked out, not kept: each
        formula, under its label, added up over the lines of every document and
        compared with each of the document's ``totals``.

        Raises:
            TableProfileError: When the comparison cannot be made.
        """
        ...

    async def formulas_add_up_by(
        self,
        lines: str,
        link: str,
        formulas: Sequence[Formula],
        document: str,
        key: str,
        totals: Sequence[str],
        by: str,
    ) -> dict[Any, LinesAgainstDocuments]:
        """``formulas_add_up`` over the lines that have each value of ``by``
        apart: the lines of an invoice that are goods, without its deposit lines,
        may add up to its total when all its lines do not. Never by a personal
        column.

        Raises:
            TableProfileError: When the comparison cannot be made.
        """
        ...

    async def lines_add_up_by(
        self,
        lines: str,
        link: str,
        amount: str,
        document: str,
        key: str,
        total: str,
        by: str,
    ) -> dict[Any, tuple[int, int]]:
        """The same comparison for one pair, taking only the lines with each
        value of ``by`` in turn: value to (documents with such lines, documents
        where those lines alone come to the total).

        When all lines together do not add up and the lines of one kind do,
        that kind is what the document's total is made of.
        """
        ...

    async def totals_related(
        self, table: str, one: str, other: str, rates: Sequence[str]
    ) -> dict[str, tuple[int, int, int]]:
        """For each of ``rates``: on how many rows of ``table`` the two amounts
        differ at all, on how many of those ``other`` is ``one`` times the
        rate, and on how many ``one`` divided by it.

        This is how the same amount kept in two currencies is recognised, and
        which way the rate between them goes.
        """
        ...

    async def ranges_by(
        self, table: str, by: str, columns: Sequence[str], limit: int = 12
    ) -> dict[Any, tuple[int, dict[str, tuple[Any, Any]]]]:
        """For each value of ``by`` (the most frequent ``limit``): how many rows
        have it, and the least and the greatest of each of ``columns`` there."""
        ...

    async def amounts_where_filled(
        self, table: str, column: str, amounts: Sequence[str]
    ) -> tuple[int, dict[str, Decimal]]:
        """How many rows have a value in ``column``, and what each of ``amounts``
        comes to on those rows in absolute terms.

        Rows that are marked as something and carry no amount (a heading, a
        note) are not lines of the document in the sense a total means.
        """
        ...

    async def products_match(
        self, table: str, factors: Sequence[str], amounts: Sequence[str]
    ) -> tuple[int, dict[tuple[str, str, str], int]]:
        """How many rows were read, and for each two of ``factors`` and each of
        ``amounts``, on how many rows the two multiplied give the amount.

        A line's amount is a quantity times a price: the pair that multiplies
        to it is that quantity and that price, whatever they are called.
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
    #: The same pairs, counting only documents whose total is not zero: (such
    #: documents, those of them where the two agree). Nothing equal to nothing
    #: says nothing about whether the lines are this document's.
    telling: dict[tuple[str, str], tuple[int, int]] = field(default_factory=dict)
