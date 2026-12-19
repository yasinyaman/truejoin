"""The fingerprint of what a profile needs of a database, to know that database again.

A profile certified on one installation of a product fits the next one, and
there is no reason to ask its questions twice. Two installations are told to
be the same by the tables the profile reads: their names, their columns and
each column's kind (a number, a date, text). No database name, no schema
name and no row is part of it.

Two fingerprints, for two degrees of sameness:

* ``needed``: the columns the profile reads, with their kinds. Equal means
  the profile can run as it is.
* ``whole``: every column of the tables it reads. Equal means nothing about
  those tables differs; unequal with ``needed`` equal means an installation
  that was added to (a customised one), which may still be fine.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

Match = Literal["exact", "compatible", "none"]


@dataclass(frozen=True, slots=True)
class Fingerprint:
    needed: str
    whole: str

    def against(self, other: Fingerprint | None) -> Match:
        """How a database with fingerprint ``other`` compares with the one this was taken on."""
        if other is None or other.needed != self.needed:
            return "none"
        return "exact" if other.whole == self.whole else "compatible"


def _digest(value: object) -> str:
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def fingerprint_of(
    touched: Mapping[str, frozenset[str]], kinds: Mapping[str, Mapping[str, str]]
) -> Fingerprint | None:
    """The fingerprint of a database for a profile that reads ``touched``.

    ``kinds`` is what the database's catalog says: table to column to kind.
    None when the database lacks a table or a column the profile reads: it
    is then not the same database in any sense that matters.
    """
    needed, whole = [], []
    for table in sorted(touched):
        have = kinds.get(table)
        if have is None:
            return None
        folded = {name.casefold(): kind for name, kind in have.items()}
        for column in sorted(touched[table], key=str.casefold):
            kind = folded.get(column.casefold())
            if kind is None:
                return None
            needed.append([table, column.casefold(), kind])
        whole.append([table, sorted([name, kind] for name, kind in folded.items())])
    return Fingerprint(_digest(needed), _digest(whole))
