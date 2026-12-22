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
from tests.flows.support import WORLDS, load_world

KINDS = {"milestones", "chain", "history", "snapshots"}
CHECKS = {
    "has_objects", "stages_cover", "conserved", "order_holds",
    "link_fans", "clock_shift", "small_groups",
}  # fmt: skip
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
    first = world.flow["stages"][0]["id"]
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
        assert trap["caught_by"] in CHECKS or trap["caught_by"].startswith("none ("), name


def test_the_worlds_hold_every_trap_the_plan_names() -> None:
    held = {name: set(load_world(name).expected["traps"]) for name in WORLDS}
    assert all(len(traps) >= 5 for traps in held.values())
    assert set().union(*held.values()) >= TRAPS


# -- the definitions -------------------------------------------------------------------


def test_every_kind_of_stage_is_in_some_world() -> None:
    assert {s["kind"] for name in WORLDS for s in load_world(name).flow["stages"]} == KINDS


def test_the_figures_are_of_the_stages_the_definition_names(world) -> None:
    stages = {stage["id"]: stage["kind"] for stage in world.flow["stages"]}
    assert len(stages) == len(world.flow["stages"])
    kept = world.expected.get("snapshots", {}).get("stock", {}).get("gives", {})
    assert {s for s, kind in stages.items() if kind == "snapshots"} == set(kept)
    assert stages.keys() - kept.keys() == world.expected["stock"]["gives"]["as_of"].keys()
    assert {late["stage"] for late in world.flow["late"]} == set(world.expected["late"])
    assert world.expected["follows"] in world.flow["objects"]


def test_the_definition_names_only_what_the_schema_has(world) -> None:
    flow = world.flow
    assert flow["format"] == "truejoin-flow/0"
    has = {name: world.columns[o["table"]] for name, o in flow["objects"].items()}

    def read(name: str, *expressions: str) -> None:
        for text in expressions:
            tree = sqlglot.parse_one(text, dialect=world.dialect)
            columns = {column.name for column in tree.find_all(exp.Column)}
            assert columns and columns <= has[name], (name, text)

    for name, one in flow["objects"].items():
        read(name, one["key"], *(condition["expr"] for condition in one.get("counts", ())))
    for link in flow["links"]:
        read(link["from"], *link["match"].keys())
        read(link["to"], *link["match"].values())
    for stage in flow["stages"]:
        read(stage["object"], *(stage[part] for part in ("at", "where") if part in stage))
    for measure in flow["measures"].values():
        read(measure["object"], measure["expr"], measure["unit"])
    for late in flow["late"]:
        # The draft format does not say whose column it is; here only one table has it.
        assert sum(late["after"] in columns for columns in world.columns.values()) == 1
