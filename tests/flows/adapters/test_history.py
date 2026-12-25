"""What stood in a flow at several moments, in one statement: the figures of the statements
that ask for one moment or one window each, and those worked out by hand.

In the four dialects, read by DuckDB; the integration tests put the same to the engines.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

import pytest
import sqlglot
from sqlglot import exp

from bench.discovery.worlds import ENGINE_OF
from tests.flows.adapters.test_flow_rules import reading
from tests.flows.adapters.test_places import (
    BY_HAND,
    HAND,
    PLACES,
    gathered,
    orders_flow,
    orders_rows,
)
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from tests.flows.adapters.test_step_names import SUPPLY, renamed, steps_in
from tests.flows.domain.test_rules import OTHERWISE
from tests.flows.support import (
    EVER,
    FlowWorld,
    Window,
    history_as_apart,
    history_by_hand,
    load_world,
    moment_of,
    moments_of,
    weekly,
)
from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.domain.flows.flow import Flow
from truejoin.ports.flow_sql import FlowSqlError, HistoryRead

COMPILER = SqlglotFlowCompiler()


def as_of(world: FlowWorld) -> datetime:
    return moments_of(world.expected["moments"])["as_of"]


def windows_in(world: FlowWorld) -> list[Window]:
    """The windows of ``expected.yaml``, one up to each of its moments, then eight weeks.

    They touch, overlap and are of different lengths: a moment is its own, whatever is beside it.
    """
    moments = moments_of(world.expected["moments"])
    windows = [moments_of(window) for window in world.expected["windows"].values()]
    said = [(moments_of(EVER)["from"], moments["may_start"])]
    said += [(window["from"], window["to"]) for window in windows]
    assert {end for _, end in said} == set(moments.values())
    return [*said, *weekly(moments["as_of"], 8)]


# -- the same rows as the statements apart ---------------------------------------------


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("by", ["stage", "place"])
@pytest.mark.parametrize("name", PLACES)
async def test_each_moment_is_what_the_statements_apart_give_there(name, by, dialect) -> None:
    world = load_world(name)
    flow = gathered(world.flow, PLACES[name], dialect=dialect)
    assert await history_as_apart(reading(world, dialect), flow, windows_in(world), by) > 60


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("name", PLACES)
async def test_so_it_is_with_every_rule_set_otherwise(name, dialect) -> None:
    world = load_world(name)
    flow = gathered(world.flow, PLACES[name], dialect=dialect, rules=OTHERWISE)
    database = reading(world, dialect)
    assert await history_as_apart(database, flow, windows_in(world)) > 60
    assert await history_as_apart(database, flow, windows_in(world)[:3], "place") > 10


async def test_the_rules_set_otherwise_say_something_else() -> None:
    # Or the test above would hold as well of a history that knows no rule.
    world = load_world("tedarik")
    database, window = reading(world, "postgres"), windows_in(world)[2]
    ruled = changed(world.flow, rules=OTHERWISE)
    assert await moment_of(database, ruled, window) != await moment_of(database, world.flow, window)


async def test_a_year_of_weeks_most_of_them_before_there_was_anything() -> None:
    world = load_world("tedarik")
    windows, asked = weekly(as_of(world), 53), []
    for dialect in DIALECTS:
        past = COMPILER.history(changed(world.flow, dialect=dialect), 53)
        rows = await reading(world, dialect).execute_query(past.query.sql, past.bind(windows))
        asked.append(past.apart(sorted(rows, key=str)))  # an engine promises no order
    assert asked[1:] == asked[:1] * 3
    nothing = {"counted": [], "stock": [], "inflow": []}
    empty = [found == nothing for found in asked[0]]
    # The first order is of 6 April: twelve weeks and some days before the last moment.
    assert empty == [True] * 40 + [False] * 13
    assert await history_as_apart(reading(world, "postgres"), world.flow, windows) > 60


async def test_a_moment_on_an_entry_is_before_it() -> None:
    # Order 1 enters b at 10:00 on 3 March: it is not there at that moment, nor had it entered.
    database, flow = reading(orders_rows(HAND["orders"][:1]), "postgres"), orders_flow("postgres")
    on, least = datetime(2026, 3, 3, 10), timedelta(microseconds=1)
    windows = [(on - least, on), (on, on + least)]
    assert await history_as_apart(database, flow, windows) == 5
    assert (await moment_of(database, flow, windows[0])) == {
        "counted": {"": 1}, "stock": {"a": 1}, "inflow": {},
    }  # fmt: skip
    assert (await moment_of(database, flow, windows[1])) == {
        "counted": {"": 1}, "stock": {"b": 1}, "inflow": {"b": 1},
    }  # fmt: skip


# -- worked out by hand, by a history of one moment ------------------------------------


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("name", PLACES)
async def test_the_worlds_figures_by_hand_come_out_of_one_moment(name, dialect) -> None:
    world = load_world(name)
    flow = changed(world.flow, dialect=dialect)
    assert await history_by_hand(world, flow, reading(world, dialect)) == 2 * 3 + 2


async def orders_by_hand(database: Any, dialect: str) -> None:
    """``places/hand.yaml``'s stock, count and inflow on a database that holds its orders."""
    window = moments_of(HAND["window"])
    assert window["to"] == moments_of({"at": HAND["at"]})["at"]
    said = await moment_of(database, orders_flow(dialect), (window["from"], window["to"]), "place")
    assert said == {
        "counted": {"": BY_HAND["counted"]}, "stock": BY_HAND["stock"], "inflow": BY_HAND["inflow"],
    }  # fmt: skip


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_the_places_by_hand_come_out_of_one_moment(dialect) -> None:
    await orders_by_hand(reading(orders_rows(HAND["orders"]), dialect), dialect)


# -- how it is written -----------------------------------------------------------------


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("by", ["stage", "place"])
def test_the_flows_steps_are_in_it_once_as_they_are_and_one_more(by, dialect) -> None:
    flow = gathered(load_world("musteri").flow, PLACES["musteri"], dialect=dialect)
    past = COMPILER.history(flow, 8, by).query
    stock = COMPILER.compile(flow, by=by).query("stock")
    steps = stock.sql[: stock.sql.rindex("\n)\nSELECT")]
    assert past.sql.startswith(f"{steps}\n), tj_moments AS (")
    assert steps_in(past, dialect) == steps_in(stock, dialect) | {"tj_moments"}


@pytest.mark.parametrize("dialect", DIALECTS)
def test_only_the_number_of_moments_is_written_and_no_moment(dialect) -> None:
    flow = changed(load_world("musteri").flow, dialect=dialect)
    past = COMPILER.history(flow, 3)
    names = ("from_0", "to_0", "from_1", "to_1", "from_2", "to_2")
    assert past.query.moments == past.query.takes == names
    assert past.query.columns == ("figure", "moment", "stage", "objects")
    windows = weekly(datetime(2031, 5, 17), 3)
    bound = past.bind(windows)
    assert [bound[name] for name in names] == [moment for window in windows for moment in window]
    # What the definition compares with is bound beside them, and each moment is said once.
    assert bound.keys() - set(names) == {"becomes_open", "becomes_lost", "becomes_cancelled"}
    assert all(len(re.findall(rf":{name}\b", past.query.sql)) == 1 for name in names)
    assert "2031" not in past.query.sql
    sql, values = bind_named_params(past.query.sql, bound, ENGINE_OF[dialect])
    assert ":" not in sql and set(windows[0]) <= set(values)


def test_only_oracle_selects_a_moment_from_its_table_of_one_row() -> None:
    for dialect in DIALECTS:
        query = COMPILER.history(changed(SUPPLY, dialect=dialect), 4).query
        sql, _ = bind_named_params(query.sql, dict.fromkeys(query.takes, 0), "mssql")
        read = [table.name for table in sqlglot.parse_one(sql, dialect=dialect).find_all(exp.Table)]
        assert read.count("DUAL") == (4 if dialect == "oracle" else 0)
        assert {name for name in read if not name.startswith("tj_")} - {"DUAL"} == set(
            SUPPLY.tables
        )


def test_a_flow_of_today_has_no_history_and_says_what_it_says_of_other_figures() -> None:
    flow = load_world("tedarik").flows["work-orders"]
    with pytest.raises(FlowSqlError) as refused:
        COMPILER.history(flow, 8)
    assert str(refused.value) == f"history: {COMPILER.compile(flow).without}"


def test_there_is_a_moment_and_a_window_for_each() -> None:
    for count in (0, -1):
        with pytest.raises(FlowSqlError, match="one moment or more"):
            COMPILER.history(SUPPLY, count)
    with pytest.raises(FlowSqlError, match="takes 2 windows, not 1"):
        COMPILER.history(SUPPLY, 2).bind(weekly(datetime(2026, 7, 1), 1))


def test_what_a_flow_may_not_say_is_refused_as_anywhere() -> None:
    with pytest.raises(FlowSqlError, match="has the name of a step"):
        COMPILER.history(renamed(SUPPLY, "stock_move", "tj_moments"), 1)
    with pytest.raises(FlowSqlError):
        COMPILER.history(changed(SUPPLY, objects__order__counts=[{"expr": "pg_sleep(1) = 1"}]), 1)


def test_the_rows_go_to_their_moment_and_a_strangers_to_none() -> None:
    past: HistoryRead = COMPILER.history(SUPPLY, 2)
    row = {"figure": "stock", "moment": 1, "stage": "a", "objects": 3}
    assert past.apart([row]) == [
        {"counted": [], "stock": [], "inflow": []},
        {"counted": [], "stock": [row], "inflow": []},
    ]
    for strange in ({"moment": 2}, {"moment": -1}, {"figure": "outflow"}):
        with pytest.raises(KeyError):
            past.apart([row | strange])


def test_no_other_statement_is_written_for_it() -> None:
    flow: Flow = gathered(SUPPLY, PLACES["tedarik"])
    before = COMPILER.compile(flow, by="place")
    COMPILER.history(flow, 53, "place")
    assert COMPILER.compile(flow, by="place") == before
