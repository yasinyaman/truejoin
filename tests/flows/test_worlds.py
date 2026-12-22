"""The figures worked out by hand are what the rows say, and every trap is a real one.

These hold the fixtures themselves: every flow figure Truejoin computes is later held to
them, so a world, its definition and its figures may not drift apart.
"""

from __future__ import annotations

from functools import reduce

import pytest
import sqlglot
from sqlglot import exp

from bench.discovery.worlds import DuckDbSpeaking, money
from tests.flows.support import WORLDS, FlowWorld, load_world
from truejoin.domain.flows.checks import CHECKS
from truejoin.domain.flows.flow import Flow

KINDS = {"milestones", "chain", "history", "snapshots"}
#: The ways to get a flow figure wrong that the plan asks the worlds to hold.
TRAPS = {
    "partial_delivery", "consolidated_invoice", "cancelled_after_shipping",
    "reopened_opportunity", "skipped_stage", "backdated_record", "empty_date",
    "return", "day_shift", "deleted_record",
}  # fmt: skip


@pytest.fixture(params=WORLDS)
def world(request):
    return load_world(request.param)


@pytest.fixture
def database(world):
    return DuckDbSpeaking.holding(world)


async def by_name(database, sql: str) -> dict[str, object]:
    """What a query of names and figures returns, each name at most once."""
    rows = [tuple(row.values()) for row in await database.execute_query(sql)]
    assert len({name for name, _ in rows}) == len(rows), sql
    return {name: money(figure) for name, figure in rows}


def figures(expected: dict[str, object]) -> dict[str, object]:
    """The figures that are not zero: a query has no row for a stage nobody is in."""
    return {name: money(figure) for name, figure in expected.items() if money(figure)}


# -- the reference queries say what was worked out by hand -----------------------------


@pytest.mark.parametrize("measure", ["stock", "amount"])
async def test_what_stands_in_each_stage(world, database, measure) -> None:
    written = world.expected[measure]
    assert "as_of" in written["gives"]
    for moment, expected in written["gives"].items():
        sql = world.reference(written["sql"], at=world.expected["moments"][moment])
        assert await by_name(database, sql) == figures(expected), moment


async def test_what_was_billed_to_whoever_stands_in_each_stage() -> None:
    world = load_world("musteri")
    database = DuckDbSpeaking.holding(world)
    billed = world.expected["billed"]
    assert billed["gives"].keys() == world.expected["moments"].keys()
    for moment, expected in billed["gives"].items():
        sql = world.reference(billed["sql"], at=world.expected["moments"][moment])
        assert await by_name(database, sql) == figures(expected), moment
    for measure in ("amount", "billed"):
        undated = world.expected[measure]["undated"]
        assert await database.scalar(undated["sql"]) == undated["gives"], measure


@pytest.mark.parametrize("measure", ["inflow", "outflow", "transitions"])
async def test_what_moved_in_each_window(world, database, measure) -> None:
    written = world.expected[measure]
    assert written["gives"].keys() == world.expected["windows"].keys()
    for window, expected in written["gives"].items():
        sql = world.reference(written["sql"], **world.expected["windows"][window])
        assert await by_name(database, sql) == figures(expected), window


async def test_the_objects_that_count(world, database) -> None:
    counted = world.expected["counted"]
    for moment, expected in counted["gives"].items():
        sql = world.reference(counted["sql"], at=world.expected["moments"][moment])
        assert await database.scalar(sql) == expected, moment


@pytest.mark.parametrize("measure", ["median_days", "late"])
async def test_days_and_late_shares(world, database, measure) -> None:
    assert world.expected[measure]
    for name, written in world.expected[measure].items():
        got = await database.scalar(world.reference(written["sql"]))
        assert money(got) == money(written["gives"]), name


@pytest.mark.parametrize("measure", ["median_days", "late"])
async def test_days_and_late_shares_of_a_window(world, database, measure) -> None:
    windows = world.expected["windows"]
    for name, written in world.expected[measure].items():
        within = written["within"]
        assert within["gives"].keys() == windows.keys()
        for window, expected in within["gives"].items():
            by_hand = list(expected.values()) if isinstance(expected, dict) else [expected]
            (row,) = await database.execute_query(world.reference(within["sql"], **windows[window]))
            got = [money(value) for value in row.values()]
            assert got == [money(value) for value in by_hand], (name, window)


async def test_a_table_that_keeps_only_today_gives_a_stock() -> None:
    world = load_world("tedarik")
    database = DuckDbSpeaking.holding(world)
    snapshots = world.expected["snapshots"]
    stock = snapshots["stock"]
    assert await by_name(database, stock["sql"]) == figures(stock["gives"])
    assert await database.scalar(snapshots["counted"]["sql"]) == snapshots["counted"]["gives"]
    assert sum(stock["gives"].values()) == snapshots["counted"]["gives"]


async def test_a_lead_or_an_order_is_in_one_stage_at_a_time(world, database) -> None:
    # Read from the stays themselves: no second row for a second delivery or a shared invoice.
    key = {"order": "order_id", "lead": "lead_id"}[world.expected["follows"]]
    for moment in world.expected["moments"].values():
        sql = world.reference(
            f"SELECT COUNT(*) - COUNT(DISTINCT {key}) FROM visits "
            "WHERE entered < :at AND (left_at IS NULL OR left_at >= :at)",
            at=moment,
        )
        assert await database.scalar(sql) == 0


# -- the figures agree with each other, no query asked ---------------------------------


def test_the_windows_meet_the_moments_stock_is_read_at(world) -> None:
    windows, moments = world.expected["windows"], world.expected["moments"]
    assert windows["may"] == {"from": moments["may_start"], "to": moments["june_start"]}
    assert windows["june"] == {"from": moments["june_start"], "to": moments["as_of"]}


def test_what_came_in_less_what_went_out_is_the_change_in_stock(world) -> None:
    stock = world.expected["stock"]["gives"]
    ends = {"may": ("may_start", "june_start"), "june": ("june_start", "as_of")}
    for window, (start, end) in ends.items():
        came = world.expected["inflow"]["gives"][window]
        went = world.expected["outflow"]["gives"][window]
        assert came.keys() == went.keys() == stock[start].keys() == stock[end].keys()
        for stage in came:
            change = stock[end][stage] - stock[start][stage]
            assert came[stage] - went[stage] == change, (window, stage)


def test_the_stocks_add_up_to_the_objects_that_count(world) -> None:
    for moment, stock in world.expected["stock"]["gives"].items():
        assert sum(stock.values()) == world.expected["counted"]["gives"][moment], moment


def test_the_transitions_are_the_same_moves_as_the_flows(world) -> None:
    first = world.flow.stages[0].id
    for window, moves in world.expected["transitions"]["gives"].items():
        left = dict.fromkeys(world.expected["outflow"]["gives"][window], 0)
        entered = dict.fromkeys(left, 0)
        for move, count in moves.items():
            source, target = move.split(" > ")
            left[source] += count
            entered[target] += count
        assert left == world.expected["outflow"]["gives"][window], window
        came = world.expected["inflow"]["gives"][window]
        # Whatever enters the first stage comes from outside the flow, and nothing else does.
        assert entered == came | {first: 0}, window


# -- the traps -------------------------------------------------------------------------


async def test_every_trap_gives_its_wrong_figure(world, database) -> None:
    for name, trap in world.expected["traps"].items():
        assert money(await database.scalar(trap["sql"])) == money(trap["gives"]), name
        right = reduce(lambda node, key: node[key], trap["corrupts"], world.expected)
        assert money(right) != money(trap["gives"]), name
        assert trap["why"], name
        assert where_it_stands(trap["caught_by"]), name


def where_it_stands(caught_by: str) -> str:
    """Which of the four places a trap can stand in ``caught_by`` names."""
    if caught_by in CHECKS:
        return "a check"
    if caught_by.startswith("info of ") and caught_by.removeprefix("info of ") in CHECKS:
        return "an info"
    return {"compiler": "cannot happen", "nothing": "nothing"}[caught_by]


def test_where_each_trap_stands() -> None:
    traps = {
        name: where_it_stands(trap["caught_by"])
        for world in WORLDS
        for name, trap in load_world(world).expected["traps"].items()
    }
    standing = {place: {n for n, p in traps.items() if p == place} for place in traps.values()}
    assert {place: len(names) for place, names in standing.items()} == {
        "cannot happen": 7,
        "a check": 2,
        "an info": 2,
        "nothing": 2,
    }
    # A condition nobody wrote: everything adds up, and there is no condition to show.
    assert standing["nothing"] == {"cancelled_after_shipping", "draft_payment"}


def test_the_worlds_hold_every_trap_the_plan_names() -> None:
    held = {name: set(load_world(name).expected["traps"]) for name in WORLDS}
    assert all(len(traps) >= 5 for traps in held.values())
    assert set().union(*held.values()) >= TRAPS


# -- the definitions -------------------------------------------------------------------


def test_every_definition_loads_as_a_draft_and_says_what_it_follows() -> None:
    flows = {name: flow for world in WORLDS for name, flow in load_world(world).flows.items()}
    assert {name: flow.follows for name, flow in flows.items()} == {
        "supply-chain": "order",
        "work-orders": "workorder",
        "lead-to-payment": "lead",
    }
    assert all(flow.name == name and flow.status == "draft" for name, flow in flows.items())


def test_every_kind_of_stage_is_in_some_world() -> None:
    flows = [flow for name in WORLDS for flow in load_world(name).flows.values()]
    assert {stage.kind for flow in flows for stage in flow.stages} == KINDS


def test_the_figures_are_of_the_stages_the_definition_names(world) -> None:
    stages = {stage.id for stage in world.flow.stages}
    assert "snapshots" not in {stage.kind for stage in world.flow.stages}
    assert stages == world.expected["stock"]["gives"]["as_of"].keys()
    assert {late.stage for late in world.flow.late} == set(world.expected["late"])


def test_the_figures_of_today_are_of_the_stages_their_definition_names() -> None:
    world = load_world("tedarik")
    snapshots = world.expected["snapshots"]
    flow = world.following(snapshots["object"])
    assert {stage.kind for stage in flow.stages} == {"snapshots"}
    assert {stage.id for stage in flow.stages} == snapshots["stock"]["gives"].keys()


def test_every_definition_names_only_what_the_schema_has(world) -> None:
    for flow in world.flows.values():
        names_only_what_the_schema_has(flow, world)


def names_only_what_the_schema_has(flow: Flow, world: FlowWorld) -> None:
    table_of = {name: one.table for name, one in flow.objects.items()}
    assert set(flow.tables) <= world.columns.keys()

    def read(table: str, *expressions: str | None) -> None:
        for text in expressions:
            tree = sqlglot.parse_one(text, dialect=world.dialect)
            columns = {column.name for column in tree.find_all(exp.Column)}
            assert columns and columns <= world.columns[table], (flow.name, table, text)

    for one in flow.objects.values():
        read(one.table, one.key, *(condition.expr for condition in one.counts))
    for link in flow.links.values():
        start, end = table_of[link.from_], table_of[link.to]
        if link.through is None:
            read(start, *link.match.keys(), *([link.share] if link.share else []))
            read(end, *link.match.values())
        else:
            read(link.through.table, *link.through.from_.keys(), *link.through.to.keys())
            read(link.through.table, *([link.through.share] if link.through.share else []))
            read(start, *link.through.from_.values())
            read(end, *link.through.to.values())
    for log in flow.logs.values():
        read(log.table, log.at, log.old, log.new, *log.match.keys())
        read(log.table, *(condition.expr for condition in log.counts))
        read(table_of[log.of], *log.match.values())
    for stage in flow.stages:
        read(table_of[stage.object], *(text for text in (stage.at, stage.where) if text))
    for measure in flow.measures.values():
        said = (text for text in (measure.expr, measure.unit) if text)
        read(table_of[measure.object], *said)
        for date in measure.at:
            read(table_of[date.object], date.column)
    for late in flow.late:
        for date in late.after:
            read(table_of[date.object], date.column)
