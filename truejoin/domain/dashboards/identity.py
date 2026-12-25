"""Who a published dashboard is, so that publishing twice makes one, not two.

Every object a publication creates (the dataset, each chart, the dashboard)
gets a uuid worked out from what it is, never drawn at random. The identity
is of the database connection the dashboard reads and the table it is about;
the pattern's version is no part of it, so a newer pattern replaces the
dashboard it made before rather than standing beside it.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

_ROOT = uuid.uuid5(uuid.NAMESPACE_URL, "https://truejoin.dev/dashboards/0")
#: How the address of every published dashboard begins.
SLUG_PREFIX = "tj-"
_NOT_SLUG = re.compile(r"[^a-z0-9]+")


def output_column(dialect: str, name: str) -> str:
    """A column of a profile's dataset, quoted as its compiler wrote it."""
    mark = "`" if dialect == "mysql" else '"'
    return f"{mark}{name}{mark}"


@dataclass(frozen=True, slots=True)
class Identity:
    """The stable names of one dashboard on one database connection."""

    database: str
    pattern: str
    fact_table: str
    variant: str = ""

    @property
    def _namespace(self) -> uuid.UUID:
        key = "\x1f".join((self.database, self.pattern, self.fact_table, self.variant))
        return uuid.uuid5(_ROOT, key)

    def _of(self, kind: str) -> str:
        return str(uuid.uuid5(self._namespace, kind))

    @property
    def dataset(self) -> str:
        return self._of("dataset")

    @property
    def dashboard(self) -> str:
        return self._of("dashboard")

    def chart(self, name: str) -> str:
        return self._of(f"chart/{name}")

    def filter(self, role: str) -> str:
        return "NATIVE_FILTER-" + self._of(f"filter/{role}")[:13]

    @property
    def short(self) -> str:
        """Eight characters that tell two dashboards of like-named tables apart."""
        return self._namespace.hex[:8]

    @property
    def slug(self) -> str:
        """The dashboard's address: readable, and unique through ``short``."""
        table = _NOT_SLUG.sub("-", self.fact_table.lower()).strip("-")[:40] or "table"
        return f"{SLUG_PREFIX}{self.pattern}-{table}-{self.short}"

    @property
    def dataset_name(self) -> str:
        table = _NOT_SLUG.sub("_", self.fact_table.lower()).strip("_")[:40] or "table"
        return f"tj_{self.pattern}_{table}_{self.short}"
