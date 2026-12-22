"""The worlds the flow tests run on: chains of documents, and their flows worked out by hand.

As the dashboards' worlds (``bench.discovery.worlds``), with flow definitions where those
have a profile: ``<world>/flows/<name>.yaml``, one file for each object a flow follows.

``check_flow`` holds a flow's compiled SQL to every figure of its world, and
``check_the_checks`` what its checks say to ``spike/checks/hand.yaml``. The unit tests run
them on DuckDB and the integration tests on the real engine: the same statements, the same
figures.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import sqlglot
import yaml
from sqlglot import exp

from bench.discovery.worlds import ENGINE_OF, DuckDbSpeaking, money
from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.flows.checker import FlowChecker
from truejoin.domain.flows.checks import CheckReport, Outcome
from truejoin.domain.flows.flow import Flow
from truejoin.ports.flow_sql import FlowQuery

FIXTURES = Path(__file__).parent / "fixtures"
WORLDS = ("tedarik", "musteri")
#: A window that holds everything there is.
EVER = {"from": "1900-01-01", "to": "2100-01-01"}
#: What each check should say, worked out from the worlds' rows and committed before
#: anything asked it.
CHECKS_BY_HAND: dict[str, Any] = yaml.safe_load(
    (
        Path(__file__).parents[2] / "docs" / "plans" / "flows" / "spike" / "checks" / "hand.yaml"
    ).read_text(encoding="utf-8")
)
#: The outcomes, from the one that says least.
SAYS: tuple[Outcome, ...] = ("pass", "info", "warn", "stop")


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
    def tables(self) -> tuple[str, ...]:
        """Its tables, in the order the schema creates them."""
        return tuple(self.columns)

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


class BindingDuckDb(DuckDbSpeaking):
    """A ``DuckDbSpeaking`` that takes values, bound as the gateway of its engine binds them."""

    async def execute_query(
        self, query: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        self.asked.append(query)
        cursor = self._connection.execute(*self.bound(query, params))
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]

    def bound(self, query: str, params: dict[str, Any] | None) -> tuple[str, list[Any]]:
        sql, values = bind_named_params(query, params, ENGINE_OF[self.dialect])
        if self.dialect == "mysql" and values:
            sql = sql.replace("%s", "?").replace("%%", "%")
        (translated,) = sqlglot.transpile(sql, read=self.dialect, write="duckdb")
        return translated, values


def moments_of(written: dict[str, str]) -> dict[str, datetime]:
    """Moments as ``expected.yaml`` writes them, as values to bind."""
    return {name: datetime.fromisoformat(moment) for name, moment in written.items()}


async def ask(database: Any, query: FlowQuery, **moments: str) -> dict[str, Decimal | None]:
    """What a compiled query returns, by stage or move, without the zeros.

    A query of one figure answers under the name ``""``, and one of several
    figures of one thing (the late share) under the names of its columns.
    """
    rows = await database.execute_query(query.sql, query.bind(moments_of(moments)))
    got: dict[str, Decimal | None] = {}
    for row in rows:
        # Oracle and others hand column names back in their own case.
        assert tuple(str(name).lower() for name in row) == query.columns
        if query.columns[0] == "late_share":
            return _several(query.columns, row)
        *names, figure = row.values()
        name = " > ".join(names)
        assert name not in got, (name, query.sql)
        got[name] = money(figure)
    return {name: figure for name, figure in got.items() if figure or not name}


def _several(columns: tuple[str, ...], row: dict[str, Any]) -> dict[str, Decimal | None]:
    return {name: money(value) for name, value in zip(columns, row.values(), strict=True)}


async def _hand_written(database: Any, sql: str) -> dict[str, Decimal | None]:
    """The same of a reference query."""
    got: dict[str, Decimal | None] = {}
    for row in await database.execute_query(sql):
        *names, figure = row.values()
        got[names[0] if names else ""] = money(figure)
    return {name: figure for name, figure in got.items() if figure or not name}


async def check_flow(world: FlowWorld, flow: Flow, database: Any) -> list[str]:
    """Hold each figure of ``flow`` to the one worked out by hand and to its reference query.

    Returns the names of the figures it held.
    """
    compiled = SqlglotFlowCompiler().compile(flow)
    held: list[str] = []

    async def same(name: str, query: FlowQuery, gives: Any, reference: str, **moments: str) -> None:
        by_hand = gives if isinstance(gives, dict) else {"": gives}
        expected = {key: money(value) for key, value in by_hand.items()}
        expected = {key: value for key, value in expected.items() if value or not key}
        got = await ask(database, query, **moments)
        assert got == expected, name
        assert got == await _hand_written(database, reference), f"{name}: the reference query"
        held.append(name)

    if flow.follows != world.expected["follows"]:
        today = world.expected["snapshots"]
        assert flow.follows == today["object"]
        for figure in ("counted", "stock"):
            written = today[figure]
            await same(figure, compiled.query(figure), written["gives"], written["sql"])
        return held

    def by_hand(figure: str, **moments: str) -> str:
        return world.reference(world.expected[figure]["sql"], **moments)

    for figure in ("counted", "stock"):
        for name, gives in world.expected[figure]["gives"].items():
            at = {"at": world.expected["moments"][name]}
            await same(
                f"{figure}.{name}", compiled.query(figure), gives, by_hand(figure, **at), **at
            )
    for figure in ("inflow", "outflow", "transitions"):
        for name, gives in world.expected[figure]["gives"].items():
            window = world.expected["windows"][name]
            query = compiled.query(figure)
            await same(f"{figure}.{name}", query, gives, by_hand(figure, **window), **window)
    for measure in flow.measures:
        for name, gives in world.expected[measure]["gives"].items():
            at = {"at": world.expected["moments"][name]}
            query = compiled.query("amount", measure)
            await same(f"{measure}.{name}", query, gives, by_hand(measure, **at), **at)
        if flow.measures[measure].at:
            written = world.expected[measure]["undated"]
            query = compiled.query("undated", measure)
            await same(f"{measure}.undated", query, written["gives"], written["sql"])

    # Each written over everything there is, and again (``within``) over each window.
    windows = world.expected["windows"]
    for name, window in {"": EVER, **windows}.items():
        days = await ask(database, compiled.query("days"), **window)
        for move, written in world.expected["median_days"].items():
            said = written["within"] if name else written
            gives = said["gives"][name] if name else said["gives"]
            reference = await _hand_written(database, world.reference(said["sql"], **window))
            assert days[move] == money(gives) == reference[""], (move, name)
            held.append(f"days.{move}.{name}")
    for late in flow.late:
        written = world.expected["late"][late.stage]
        query = compiled.query("late", late.stage)
        share = await ask(database, query, **EVER)
        reference = await _hand_written(database, world.reference(written["sql"]))
        assert share["late_share"] == money(written["gives"]) == reference[""], late.stage
        held.append(f"late.{late.stage}")
        for name, window in windows.items():
            within = written["within"]
            got = await ask(database, query, **window)
            assert got == {key: money(value) for key, value in within["gives"][name].items()}, name
            (row,) = await database.execute_query(world.reference(within["sql"], **window))
            assert got == _several(query.columns, row), f"{late.stage}.{name}: the reference query"
            held.append(f"late.{late.stage}.{name}")
    return held


# -- the checks ------------------------------------------------------------------------


async def report_on(world: FlowWorld, flow: Flow, database: Any, **given: Any) -> CheckReport:
    """What the checks say of ``flow``, read at the world's last moment."""
    asked = {"at": datetime.fromisoformat(world.expected["moments"]["as_of"]), "offset_minutes": 0}
    return await FlowChecker(SqlglotFlowCheckCompiler()).check(flow, database, **(asked | given))


def said_of(report: CheckReport) -> dict[str, Outcome]:
    """The most each check says, over everything it is about."""
    said: dict[str, Outcome] = {}
    for result in report.results:
        said[result.name] = max(said.get(result.name, "pass"), result.outcome, key=SAYS.index)
    return said


def figures_of(report: CheckReport, name: str) -> Any:
    """The figures of one check, in the shape ``hand.yaml`` writes them."""
    found = [(result.subject, result.detail) for result in report.results if result.name == name]
    assert not any("failed" in detail for _, detail in found), found
    match name:
        case "has_objects":
            ((_, detail),) = found
            return {key: detail[key] for key in ("objects", "stages_never_entered")}
        case "stages_cover":
            ((_, detail),) = found
            return detail
        case "order_holds":
            return {stage: detail for stage, detail in found if detail["dropped"]}
        case "link_fans":
            return {link: detail["most"] for link, detail in found if detail["most"] > 1}
        case "routes_reach":
            return dict(found)
        case "log_orphans":
            return {log: [detail["gone"], detail["rows"]] for log, detail in found}
        case "nobodys":
            return {
                measure: [str(money(detail["nobodys"])), str(money(detail["whole"]))]
                for measure, detail in found
            }
        case "excluded":
            return {
                f"{detail['object']}: {detail['condition']}": [detail["rows_out"], detail["rows"]]
                for _, detail in found
            }
        case "unclaimed":
            return {
                table: [detail["rows_out"], detail["rows"]]
                for table, detail in found
                if detail["rows_out"]
            }
        case "undated":
            return {str(subject).split(".")[1]: detail["undated"] for subject, detail in found}
        case "units":
            return {measure: detail["units"] for measure, detail in found}
        case "small_groups":
            ((_, detail),) = found
            return len(detail["stages"])
        case "clock_shift":
            ((_, detail),) = found
            return detail
    raise AssertionError(name)


#: ``hand.yaml`` gives some of what these are about, and all of what the others are.
SOME_OF = ("nobodys", "excluded", "undated", "clock_shift")


async def check_the_checks(world: FlowWorld, flow: Flow, database: Any) -> list[str]:
    """Hold what the checks say of ``flow``, as it is, to what was worked out by hand.

    Returns the names of the checks it held.
    """
    by_hand = CHECKS_BY_HAND[flow.name]
    offset = by_hand.get("clock_shift", {}).get("offset_minutes", 0)
    report = await report_on(world, flow, database, offset_minutes=offset)
    for name, expected in by_hand.items():
        got = figures_of(report, name)
        if name in SOME_OF:
            got = {key: got[key] for key in expected}
        assert got == expected, name
    loud = [result for result in report.results if result.outcome in ("warn", "stop")]
    assert not loud
    return list(by_hand)
