"""The worlds the flow tests run on: chains of documents, and their flows worked out by hand.

As the dashboards' worlds (``bench.discovery.worlds``), with a flow definition where
those have a profile. Nothing parses the definition yet beyond its YAML.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import sqlglot
import yaml
from sqlglot import exp

FIXTURES = Path(__file__).parent / "fixtures"
WORLDS = ("tedarik", "musteri")


@dataclass(frozen=True)
class FlowWorld:
    name: str
    dialect: str
    statements: tuple[str, ...]
    #: Each table's columns, as the schema writes them.
    columns: dict[str, frozenset[str]]
    flow: dict[str, Any]
    expected: dict[str, Any]

    def reference(self, sql: str, **moments: str) -> str:
        """A reference query as it runs: ``visits`` before it, its moments filled in."""
        for name, moment in moments.items():
            sql = sql.replace(f":{name}", f"'{moment}'")
        return f"{self.expected['visits']} {sql}"


def load_world(name: str) -> FlowWorld:
    folder = FIXTURES / name
    flow = yaml.safe_load((folder / "flow.yaml").read_text(encoding="utf-8"))
    expected = yaml.safe_load((folder / "expected.yaml").read_text(encoding="utf-8"))
    dialect = expected["dialect"]
    assert flow["dialect"] == dialect, name
    statements: list[str] = []
    columns: dict[str, frozenset[str]] = {}
    for file in ("schema.sql", "data.sql"):
        for tree in sqlglot.parse((folder / file).read_text(encoding="utf-8"), dialect=dialect):
            if tree is None:
                continue
            statements.append(tree.sql(dialect=dialect))
            if isinstance(tree, exp.Create):
                columns[tree.find(exp.Table).name] = frozenset(
                    column.name for column in tree.find_all(exp.ColumnDef)
                )
    return FlowWorld(name, dialect, tuple(statements), columns, flow, expected)
