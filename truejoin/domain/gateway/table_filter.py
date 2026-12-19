"""Which of a database's tables are served: an allow list, then a deny list.

A database behind a business application can hold hundreds of tables of which
a handful are of any use to a reader. ``included`` names those, by name or by a
shell pattern (``sale_*``); with none given, every table is a candidate.
``excluded`` then removes tables by their exact name, as it always has.
"""

from collections.abc import Iterable, Sequence
from fnmatch import fnmatchcase


def _matches(table: str, pattern: str) -> bool:
    # Folded on both sides: Oracle reports ORDERS for what a person writes as orders.
    return fnmatchcase(table.casefold(), pattern.casefold())


def select_tables(
    tables: Iterable[str], included: Sequence[str] = (), excluded: Iterable[str] = ()
) -> list[str]:
    """``tables`` that pass both lists, in the order the database gave them."""
    denied = set(excluded)
    return [
        table
        for table in tables
        if table not in denied
        and (not included or any(_matches(table, pattern) for pattern in included))
    ]


def unmatched_patterns(tables: Iterable[str], included: Sequence[str]) -> list[str]:
    """The entries of ``included`` no table answers to: a typo, or a table that is gone."""
    names = list(tables)
    return [p for p in included if not any(_matches(table, p) for table in names)]
