"""The worlds the flow tests run on: chains of documents, and their flows worked out by hand.

As the dashboards' worlds (``bench.discovery.worlds``), with flow definitions where those
have a profile: ``<world>/flows/<name>.yaml``, one file for each object a flow follows.

``check_flow`` holds a flow's compiled SQL to every figure of its world, and
``check_the_checks`` what its checks say to ``spike/checks/hand.yaml``. The unit tests run
them on DuckDB and the integration tests on the real engine: the same statements, the same
figures.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import sqlglot
import yaml
from sqlglot import exp

from bench.discovery.worlds import ENGINE_OF, DuckDbSpeaking, WorldGateway, money
from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.container import Container
from truejoin.application.flows.checker import FlowChecker
from truejoin.application.flows.service import Flows
from truejoin.application.settings import Settings
from truejoin.bootstrap import build_container
from truejoin.domain.flows.checks import CheckReport, Outcome
from truejoin.domain.flows.figures import FlowFigures, LateGiven
from truejoin.domain.flows.flow import Flow, View
from truejoin.ports.flow_sql import CompiledFlow, FlowQuery, WholeRead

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
#: What each world's flow says of its goal, worked out by hand before it was tried.
GOALS_BY_HAND: dict[str, Any] = yaml.safe_load(
    (
        Path(__file__).parents[2] / "docs" / "plans" / "flows" / "spike" / "goal" / "hand.yaml"
    ).read_text(encoding="utf-8")
)
#: The last columns of an amount: the figure, and how many objects have a part in it.
PARTED = ("amount", "objects")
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


def speaking(database: BindingDuckDb, dialect: str) -> BindingDuckDb:
    """``database``, asked in another dialect than its world's: read by DuckDB, not by the engine."""
    database.dialect = dialect
    if dialect == "oracle":
        # Two of Oracle's own that DuckDB has not.
        for macro in (
            "NUMTODSINTERVAL(n, unit) AS CASE unit WHEN 'MINUTE' THEN to_minutes(CAST(n AS BIGINT)) "
            "WHEN 'DAY' THEN to_days(CAST(n AS INTEGER)) "
            "WHEN 'SECOND' THEN to_microseconds(CAST(n * 1000000 AS BIGINT)) END",
            "TRUNC(moment) AS CAST(moment AS DATE)",
        ):
            database._connection.execute(f"CREATE MACRO {macro}")
        # And its table of one row, which a value with no table of its own is selected from.
        database._connection.execute("CREATE TABLE DUAL AS SELECT 'X' AS DUMMY")
    return database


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
        *names, figure = list(row.values())[:-1] if query.columns[-2:] == PARTED else row.values()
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


# -- a whole read in one statement -----------------------------------------------------


def in_lower_case(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A source's rows. Oracle and others hand column names back in their own case."""
    return [{str(name).lower(): value for name, value in row.items()} for row in rows]


async def whole_as_apart(database: Any, compiled: CompiledFlow, **moments: str) -> int:
    """Hold the one statement's rows to those of the statements apart.

    Each value is compared as the driver hands it over, nothing rounded. Returns how many
    rows there were.
    """

    def in_order(rows: Any) -> list[dict[str, Any]]:
        return sorted((dict(row) for row in rows), key=str)

    given, held, whole = moments_of(moments), 0, compiled.whole
    assert whole is not None and whole.figures.keys() == compiled.queries.keys()
    bound = whole.query.bind({name: given[name] for name in whole.query.takes})
    asked = in_lower_case(await database.execute_query(whole.query.sql, bound))
    assert all(tuple(row) == whole.query.columns for row in asked)
    together = whole.apart(asked)
    for figure, query in compiled.queries.items():
        bound = query.bind({name: given[name] for name in query.takes})
        apart = in_lower_case(await database.execute_query(query.sql, bound))
        assert in_order(together[figure]) == in_order(apart), figure
        held += len(apart)
    assert held == len(asked)
    return held


Window = tuple[datetime, datetime]


async def history_as_apart(
    database: Any, flow: Flow, windows: Sequence[Window], by: View = "stage"
) -> int:
    """Hold a history's rows to those of the stock and the count at each window's end and of
    the inflow in it, each asked by its own statement. Returns how many rows there were."""
    compiler = SqlglotFlowCompiler()
    past, apart = compiler.history(flow, len(windows), by), compiler.compile(flow, by=by)
    asked = in_lower_case(await database.execute_query(past.query.sql, past.bind(windows)))
    assert all(tuple(row) == past.query.columns for row in asked)
    held = 0
    for (start, end), found in zip(windows, past.apart(asked), strict=True):
        for figure, rows in found.items():
            query, given = apart.query(figure), {"at": end, "from": start, "to": end}
            bound = query.bind({name: given[name] for name in query.takes})
            alone = in_lower_case(await database.execute_query(query.sql, bound))
            if figure == "counted" and alone == [{"objects": 0}]:
                alone = []  # a moment with nothing has no row in a history
            own = [{name: row[name] for name in query.columns} for row in rows]
            assert sorted(own, key=str) == sorted(alone, key=str), (figure, end)
            held += len(own)
    assert held == len(asked)
    return held


async def moment_of(
    database: Any, flow: Flow, window: Window, by: View = "stage"
) -> dict[str, dict[str, int]]:
    """A history of one moment: each figure by stage or place, ``counted`` under ``""``."""
    past = SqlglotFlowCompiler().history(flow, 1, by)
    rows = in_lower_case(await database.execute_query(past.query.sql, past.bind([window])))
    (found,) = past.apart(rows)
    return {
        figure: {row["stage"] or "": row["objects"] for row in of} for figure, of in found.items()
    }


async def history_by_hand(world: FlowWorld, flow: Flow, database: Any) -> int:
    """Hold histories of one moment to ``expected.yaml``, at each of its moments and windows."""
    expected, held = world.expected, 0

    def given(figure: str, name: str) -> dict[str, int]:
        gives = expected[figure]["gives"][name]
        by_hand = gives if isinstance(gives, dict) else {"": gives}
        return {stage: number for stage, number in by_hand.items() if number}

    since = moments_of(EVER)["from"]
    for name, at in moments_of(expected["moments"]).items():
        said = await moment_of(database, flow, (since, at))
        for figure in ("counted", "stock"):
            assert said[figure] == given(figure, name), (figure, name)
            held += 1
    for name, window in expected["windows"].items():
        ends = moments_of(window)
        said = await moment_of(database, flow, (ends["from"], ends["to"]))
        assert said["inflow"] == given("inflow", name), name
        held += 1
    return held


def weekly(end: datetime, count: int) -> list[Window]:
    """``count`` weeks one after another, the last up to ``end``."""
    week = timedelta(days=7)
    return [(end - week * (back + 1), end - week * back) for back in reversed(range(count))]


class AtOnce:
    """A database whose figures come out of the one statement, whoever asks for which.

    What holds a flow to figures worked out by hand asks for one figure at a time. Behind
    this it is handed that figure's rows of the whole read; anything else is asked as it is.
    """

    def __init__(self, database: Any, monkeypatch: Any) -> None:
        self._database = database
        self._known: dict[str, tuple[WholeRead, Any]] = {}
        self._answers: dict[Any, Any] = {}
        #: How many figures were handed out of a whole read.
        self.handed = 0
        written, known = SqlglotFlowCompiler.compile, self._known

        def watched(*args: Any, **given: Any) -> CompiledFlow:
            compiled = written(*args, **given)
            assert compiled.whole is not None
            for figure, query in compiled.queries.items():
                known[query.sql] = compiled.whole, figure
            return compiled

        monkeypatch.setattr(SqlglotFlowCompiler, "compile", watched)

    async def execute_query(self, query: str, params: dict[str, Any] | None = None) -> Any:
        if query not in self._known:
            return await self._database.execute_query(query, params)
        whole, figure = self._known[query]
        given, ever = params or {}, moments_of(EVER)
        moments = {**ever, "at": given.get("to", ever["to"])}
        moments |= {name: value for name, value in given.items() if name in moments}
        bound = whole.query.bind({name: moments[name] for name in whole.query.takes})
        asked = whole.query.sql, *bound.items()
        if asked not in self._answers:
            rows = in_lower_case(await self._database.execute_query(whole.query.sql, bound))
            self._answers[asked] = whole.apart(rows)
        self.handed += 1
        return self._answers[asked][figure]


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


# -- the service -----------------------------------------------------------------------


class Connection(WorldGateway):
    """A world on DuckDB as the product reaches a database: connected, asked, let go."""

    def __init__(self, world: FlowWorld, factory: WorldsFactory) -> None:
        super().__init__(world, factory.databases[world.name])
        self._factory, self.name = factory, world.name

    is_connected = False

    async def connect(self) -> None:
        await self._factory.reached("connect")
        self._factory.open += 1
        self.is_connected = True

    async def get_tables(self) -> list[str]:
        await self._factory.reached("get_tables")
        return await super().get_tables()

    async def disconnect(self) -> None:
        await self._factory.reached("disconnect")
        self._factory.open -= self.is_connected
        self.is_connected = False

    async def get_table_schema(self, table: str) -> dict[str, Any]:
        await self._factory.reached("get_table_schema")
        schema = await super().get_table_schema(table)
        # What the served app documents a column by, beside what a flow asks for.
        columns = [{**column, "nullable": True} for column in schema["columns"]]
        for (changed, name), became in self._factory.since.items():
            for column in [c for c in columns if (changed, name) == (table, c["name"])]:
                column["type"] = became
        columns = [column for column in columns if column["type"] is not None]
        return {**schema, "table_name": table, "columns": columns, "indexes": []}

    async def execute_query(
        self, query: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        if self._factory.before is not None:
            await self._factory.before(query)
        rows = await super().execute_query(query, params)
        return rows if self._factory.hands_back is None else self._factory.hands_back(rows)


class WorldsFactory:
    """Gives each configured database the world its ``database`` names."""

    def __init__(self, *worlds: FlowWorld) -> None:
        self.worlds = {world.name: world for world in worlds}
        self.databases = {world.name: BindingDuckDb.holding(world) for world in worlds}
        self.open = 0
        #: What a column has become since, by table and name: another type, or None for gone.
        self.since: dict[tuple[str, str], str | None] = {}
        #: Awaited before each statement, with its text: to hold it up, or to fail.
        self.before: Callable[[str], Awaitable[None]] | None = None
        #: The order a statement's rows are handed back in, when it is not as they came: an
        #: engine promises none for a GROUP BY.
        self.hands_back: Callable[[list[dict[str, Any]]], list[dict[str, Any]]] | None = None
        #: The steps beside a statement at which the source stops answering for good.
        self.stalled: set[str] = set()
        #: Whether such a step does not end at once when it is given up.
        self.stubborn = False
        #: The account each connection was made with, in turn.
        self.accounts: list[str] = []

    async def reached(self, step: str) -> None:
        if step in self.stalled:
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                if not self.stubborn:
                    raise
                # As a driver that tells the server it gives up, and waits to be heard.
                await asyncio.Event().wait()

    def create(self, config: Any) -> Connection:
        self.accounts.append(config["username"] if isinstance(config, dict) else config.username)
        name = config["database"] if isinstance(config, dict) else config.database
        return Connection(self.worlds[name], self)

    def get_supported_types(self) -> list[str]:
        return ["postgresql", "mysql"]


class Served:
    """The product's own container over the flow worlds, its flows kept in a folder."""

    def __init__(
        self,
        folder: Path,
        *names: str,
        least: int | None = 5,
        presets: Path | None = None,
        checks: dict[str, float] | None = None,
        **core: Any,
    ) -> None:
        worlds = [load_world(name) for name in names]
        self.world, self.factory = worlds[0], WorldsFactory(*worlds)
        self.folder = folder / "flows"
        self.trail = folder / "audit.jsonl"
        self.settings = Settings(
            databases=[
                {
                    "name": world.name,
                    "type": ENGINE_OF[world.dialect],
                    "database": world.name,
                    "username": "u",
                }
                for world in worlds
            ],
            settings={
                "catalog": {"storage_path": str(folder / "catalogs")},
                "flows": {
                    "storage_path": str(self.folder),
                    # Not written, it is the default, which the console may change.
                    **({} if least is None else {"min_group": least}),
                    # Not the folder the tests are run from.
                    "presets_path": str(presets or folder / "no-presets"),
                    **({} if checks is None else {"checks": checks}),
                },
                "audit": {"enabled": True, "file": str(self.trail)},
                **core,
            },
        )
        self.container: Container = build_container(self.settings, gateway_factory=self.factory)

    @property
    def flows(self) -> Flows:
        assert self.container.flows is not None
        return self.container.flows

    @property
    def database(self) -> BindingDuckDb:
        return self.factory.databases[self.world.name]

    def change(self, statement: str) -> None:
        self.database._run(statement)

    def events(self) -> list[dict[str, Any]]:
        if not self.trail.exists():
            return []
        lines = self.trail.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line.strip()]


async def check_served(world: FlowWorld, flows: Flows, database: str) -> list[str]:
    """Certify each flow of ``world`` and hold what the service gives to ``expected.yaml``.

    ``flows`` gives every figure (a least group of one). Returns the names it held.
    """
    held: list[str] = []
    for flow in world.flows.values():
        await flows.certify(flow, database, by="ayse")
        held += [f"{flow.name}: {name}" for name in await _served(world, flow, flows, database)]
    return held


async def _served(world: FlowWorld, flow: Flow, flows: Flows, database: str) -> list[str]:
    held: list[str] = []

    async def read(window: dict[str, str]) -> FlowFigures:
        moments = moments_of(window)
        return (await flows.read(flow.name, database, moments["from"], moments["to"])).figures

    def same(name: str, got: Any, by_hand: Any) -> None:
        if not isinstance(by_hand, dict):
            got, by_hand = {"": got}, {"": by_hand}
        assert all(one.below is None for one in got.values()), name
        said = {str(key): money(one.value) for key, one in got.items()}
        expected = {key: money(value) for key, value in by_hand.items()}
        # A move nobody made is not listed; everything else is, at zero.
        assert {k: v for k, v in said.items() if v} == {k: v for k, v in expected.items() if v}
        held.append(name)

    if flow.follows != world.expected["follows"]:
        figures, today = await read(EVER), world.expected["snapshots"]
        same("counted", figures.counted, today["counted"]["gives"])
        same("stock", figures.stock, today["stock"]["gives"])
        assert "only today's state" in figures.without and not figures.inflow
        return held

    expected = world.expected
    for when, moment in expected["moments"].items():
        figures = await read({"from": EVER["from"], "to": moment})
        for name, got in (("counted", figures.counted), ("stock", figures.stock)):
            same(f"{name}.{when}", got, expected[name]["gives"][when])
        for measure in flow.measures:
            if when in expected[measure]["gives"]:
                same(
                    f"{measure}.{when}", figures.amounts[measure], expected[measure]["gives"][when]
                )
    for measure, undated in figures.undated.items():
        same(f"{measure}.undated", undated, expected[measure]["undated"]["gives"])

    def late(name: str, got: LateGiven, by_hand: dict[str, Any]) -> None:
        parts = {"late_share": got.share, "judged": got.judged, "undated": got.undated}
        same(name, parts, by_hand)

    for when, window in expected["windows"].items():
        figures = await read(window)
        same(f"inflow.{when}", figures.inflow, expected["inflow"]["gives"][when])
        same(f"outflow.{when}", figures.outflow, expected["outflow"]["gives"][when])
        moves = {" > ".join(move): one for move, one in figures.transitions.items()}
        same(f"transitions.{when}", moves, expected["transitions"]["gives"][when])
        for move, written in expected["median_days"].items():
            a, b = move.split(" > ")
            same(f"days.{move}.{when}", figures.days[a, b], written["within"]["gives"][when])
        for stage, got in figures.late.items():
            late(f"late.{stage}.{when}", got, expected["late"][stage]["within"]["gives"][when])

    figures = await read(EVER)
    for move, written in expected["median_days"].items():
        a, b = move.split(" > ")
        same(f"days.{move}", figures.days[a, b], written["gives"])
    for stage, got in figures.late.items():
        same(f"late.{stage}", got.share, expected["late"][stage]["gives"])
    return held


def aimed(world: FlowWorld, flow: Flow | None = None) -> Flow:
    """The world's flow, or ``flow`` of it, with the goal ``hand.yaml`` gives it."""
    said = (flow or world.flow).model_dump(by_alias=True)
    return Flow.model_validate({**said, "goal": GOALS_BY_HAND[world.name]["goal"]})


async def check_goal(world: FlowWorld, flows: Flows, database: str) -> int:
    """Certify the flow of ``world`` with its goal and hold what the service gives of it to
    ``hand.yaml``. ``flows`` gives every figure. Returns how many figures it held."""
    flow, by_hand, held = aimed(world), GOALS_BY_HAND[world.name], 0
    assert flow.name == by_hand["flow"]
    await flows.certify(flow, database, by="ayse")
    for name, gives in by_hand["windows"].items():
        moments = moments_of(world.expected["windows"][name])
        reading = await flows.read(flow.name, database, moments["from"], moments["to"])
        goal = reading.figures.goal
        assert goal is not None and goal.stage == by_hand["goal"]
        assert goal.reached.value == gives["reached"], name
        assert goal.reached == reading.figures.inflow[goal.stage]
        assert list(goal.waiting) == list(flow.measures)
        waiting = {measure: money(one.value) for measure, one in goal.waiting.items()}
        by_measure = {measure: money(value) for measure, value in gives.get("waiting", {}).items()}
        assert {measure: waiting[measure] for measure in by_measure} == by_measure, name
        held += 1 + len(by_measure)
    return held
