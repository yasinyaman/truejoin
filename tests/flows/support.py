"""The worlds the flow tests run on: chains of documents, and their flows worked out by hand.

As the dashboards' worlds (``bench.discovery.worlds``), with flow definitions where those
have a profile: ``<world>/flows/<name>.yaml``, one file for each object a flow follows.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import sqlglot
import yaml
from sqlglot import exp

from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.domain.flows.flow import Flow

FIXTURES = Path(__file__).parent / "fixtures"
WORLDS = ("tedarik", "musteri")


@dataclass(frozen=True)
class FlowWorld:
    name: str
    dialect: str
    statements: tuple[str, ...]
    #: Each table's columns, as the schema writes them.
    columns: dict[str, frozenset[str]]
    #: Its definitions, by name.
    flows: dict[str, Flow]
    expected: dict[str, Any]

    @property
    def flow(self) -> Flow:
        """The flow most of the figures are of: the one that follows what they count."""
        return self.following(self.expected["follows"])

    def following(self, name: str) -> Flow:
        (flow,) = (flow for flow in self.flows.values() if flow.follows == name)
        return flow

    def reference(self, sql: str, **moments: str) -> str:
        """A reference query as it runs: ``visits`` before it, its moments filled in."""
        for name, moment in moments.items():
            sql = sql.replace(f":{name}", f"'{moment}'")
        return f"{self.expected['visits']} {sql}"


def load_world(name: str) -> FlowWorld:
    folder = FIXTURES / name
    flows = {
        file.stem: read_flow(file.read_text(encoding="utf-8"), file.name)
        for file in sorted((folder / "flows").glob("*.yaml"))
    }
    expected = yaml.safe_load((folder / "expected.yaml").read_text(encoding="utf-8"))
    dialect = expected["dialect"]
    assert flows and all(flow.dialect == dialect for flow in flows.values()), name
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
    return FlowWorld(name, dialect, tuple(statements), columns, flows, expected)
