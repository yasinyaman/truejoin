"""Port: the shape of a table, asked of the database that holds it.

Every figure is an aggregate the source works out; rows are not brought over.
A big table is read in part (``sampled`` says so) within a row limit and a
time limit, and a table that cannot be read at all is an error, not an
empty profile.
"""

from __future__ import annotations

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
