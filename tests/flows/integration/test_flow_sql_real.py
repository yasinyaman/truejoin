"""The flows on the engines they were written for: the same figures as on DuckDB.

The unit tests run the compiled SQL transpiled to DuckDB. Here PostgreSQL and MySQL run it
as it is written, with its moments and log values bound by the real drivers, beside the
reference queries written by hand.
"""

from dataclasses import replace
from datetime import datetime
from types import SimpleNamespace

import pytest

from bench.discovery.worlds import Speaking
from tests.flows.adapters import test_equal_on_match as on_match
from tests.flows.adapters import test_lines_name_one as one_named
from tests.flows.adapters.test_flow_decisions import (
    HAND,
    by_object,
    by_stage,
    deliveries,
    sharing,
)
from tests.flows.adapters.test_flow_rules import (
    ALONE,
    LATE,
    TOGETHER,
    WAYS,
    by_hand,
    differences,
    divides,
    divides_by_match,
    goes_the_way,
    is_late,
    paid,
    ruled,
    sent,
    takes_the_days,
    told_by,
    union,
)
from tests.flows.adapters.test_flow_rules import figures_of as every_figure
from tests.flows.adapters.test_places import (
    HAND as PLACED,
)
from tests.flows.adapters.test_places import (
    HOURS,
    hours_by_hand,
    orders_rows,
    places_by_hand,
    places_of_a_world,
)
from tests.flows.adapters.test_same_day import (
    CASES,
    EVERY_SAVE,
    ORDERS,
    PATHS,
    RECORDS,
    SHIPPED_THAT_DAY,
    TICKETS,
    Told,
    alone,
    anyhow,
    follows_the_paths,
    holds_to_the_rules,
    records,
)
from tests.flows.domain.test_rules import PRESETS
from tests.flows.support import (
    CHECKS_BY_HAND,
    check_flow,
    check_the_checks,
    figures_of,
    load_world,
    report_on,
)
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.flows.checker import FlowChecker

pytestmark = pytest.mark.integration


async def _held(world, gateway) -> dict[str, int]:
    database = Speaking(gateway)
    await database.hold(world)
    try:
        return {
            name: len(await check_flow(world, flow, database)) for name, flow in world.flows.items()
        }
    finally:
        await database.forget(world)


async def _checked(world, gateway) -> None:
    database = Speaking(gateway)
    await database.hold(world)
    try:
        for name, flow in world.flows.items():
            assert await check_the_checks(world, flow, database) == list(CHECKS_BY_HAND[name])
    finally:
        await database.forget(world)


async def test_the_supply_world_on_postgresql(pg_gateway):
    held = await _held(load_world("tedarik"), pg_gateway)
    assert held == {"supply-chain": 22, "work-orders": 2}


async def test_deliveries_are_divided_and_dated_on_postgresql(pg_gateway):
    # The supply world's own measure is of the order itself, and divides nothing.
    world, database = load_world("tedarik"), Speaking(pg_gateway)
    asked = SimpleNamespace(database=database)
    await database.hold(world)
    try:
        for way in ("lines", "shares"):
            flow = deliveries(sharing(world.flow, way == "lines"))
            assert await by_object(asked, flow) == HAND["deliveries"][way]
        for when, given in HAND["deliveries_at"].items():
            assert await by_stage(asked, flow, world.expected["moments"][when]) == given
    finally:
        await database.forget(world)


async def test_the_checks_of_the_supply_world_on_postgresql(pg_gateway):
    await _checked(load_world("tedarik"), pg_gateway)


async def test_what_is_nobodys_and_undated_on_postgresql(pg_gateway):
    # The supply world's own definition has no measure of another object to ask this of.
    world, database = load_world("tedarik"), Speaking(pg_gateway)
    await database.hold(world)
    try:
        found = await report_on(world, deliveries(world.flow), database)
        assert figures_of(found, "nobodys") == {"it": ["1.00", "7.00"]}
        assert figures_of(found, "undated") == {"received": 0, "it": 0}
    finally:
        await database.forget(world)


async def test_lines_that_weigh_nothing_are_no_error_on_postgresql(pg_gateway):
    # PostgreSQL refuses a division by zero, where DuckDB answers with nothing.
    world, database = load_world("tedarik"), Speaking(pg_gateway)
    weightless = "UPDATE stock_move SET product_uom_qty = 0 WHERE raw_material_production_id = 3"
    world = replace(world, statements=(*world.statements, weightless))
    await database.hold(world)
    try:
        given = await by_object(SimpleNamespace(database=database), deliveries(world.flow))
        assert given == {"P001": "2.00", "P002": "1.00", "P005": "1.00"}
    finally:
        await database.forget(world)


async def test_the_customer_world_on_mysql(mysql_gateway):
    assert await _held(load_world("musteri"), mysql_gateway) == {"lead-to-payment": 27}


async def test_the_checks_of_the_customer_world_on_mysql(mysql_gateway):
    await _checked(load_world("musteri"), mysql_gateway)


async def test_the_same_day_cases_go_the_way_worked_out_by_hand_on_postgresql(pg_gateway):
    rows, database = records(CASES), Speaking(pg_gateway)
    await database.hold(rows)
    try:
        for name, path in PATHS.items():
            await follows_the_paths(Told(database, alone(name)), [path])
        assert (await Told(database, alone("unchanged_rows"))("days"))["open > lost"] == 3
    finally:
        await database.forget(rows)


async def test_entries_nobody_chose_are_counted_as_the_rules_say_on_postgresql(pg_gateway):
    made, database = anyhow(seed=0), Speaking(pg_gateway)
    await database.hold(records(made))
    try:
        await holds_to_the_rules(Told(database, RECORDS), made)
    finally:
        await database.forget(records(made))


async def test_an_order_shipped_that_day_and_a_ticket_saved_twice_on_postgresql(pg_gateway):
    database = Speaking(pg_gateway)
    await database.hold(SHIPPED_THAT_DAY)
    await database.hold(EVERY_SAVE)
    try:
        told = Told(database, ORDERS)
        assert await told("inflow") == {"placed": 5, "shipped": 4}
        first_days = {"from": "2026-06-01", "to": "2026-06-06"}
        assert await told("transitions", **first_days) == {"placed > shipped": 3}
        assert await told("days", **first_days) == {"placed > shipped": 0}
        assert await told.order_holds() == {"placed": (5, 0), "shipped": (4, 0)}
        told = Told(database, TICKETS)
        assert await told("transitions") == {"opened > waiting": 2, "waiting > closed": 1}
        assert (await told("days"))["waiting > closed"] == 3
    finally:
        await database.forget(SHIPPED_THAT_DAY)
        await database.forget(EVERY_SAVE)


# -- the rules a definition may set ----------------------------------------------------


async def test_each_value_changes_the_figures_by_hand_on_postgresql(pg_gateway):
    world, database = load_world("tedarik"), Speaking(pg_gateway)
    await database.hold(world)
    try:
        before = await every_figure(world, world.flow, database)
        assert sum(map(len, before.values())) == 87
        asked = 0
        for setting, value, name, row, changes in ALONE:
            if name != world.name:
                continue
            if row:
                await database.hold(replace(world, statements=(*world.statements, row)))
            after = await every_figure(world, ruled(world.flow, **{setting: value}), database)
            assert differences(before, after) == by_hand(changes), (setting, value)
            if row:
                await database.hold(world)
            asked += 1
        assert asked == 8
        for preset, rules in PRESETS.items():
            after = await every_figure(world, ruled(world.flow, **rules), database)
            assert differences(before, after) == union(preset, world.name), preset
    finally:
        await database.forget(world)


async def test_two_settings_on_one_record_on_postgresql(pg_gateway):
    database = Speaking(pg_gateway)

    async def each(rows, ask, *cases):
        await database.hold(rows)
        try:
            for case in cases:
                await ask(database, *case, "postgres")
        finally:
            await database.forget(rows)

    for kind, asked, cases in (("ways", goes_the_way, WAYS), ("late", is_late, LATE)):
        for name, case in TOGETHER[kind].items():
            await each(sent(case), asked, *(one for one in cases if one[0] == name))
    for name, case in TOGETHER["calendar"].items():
        await each(sent(case), takes_the_days, (name, "elapsed"), (name, "calendar"))
    for name, case in TOGETHER["shared"].items():
        await each(paid(case), divides, (name, "by_line"), (name, "equal"))
    for name, case in TOGETHER["shared_by_match"].items():
        world = load_world("tedarik")
        world = replace(world, statements=(*world.statements, *filter(None, [case.get("with")])))
        await each(world, divides_by_match, (name, "by_line"), (name, "equal"))


async def test_the_last_moment_of_the_due_day_on_postgresql(pg_gateway):
    database = Speaking(pg_gateway)
    for paid_at, late in (("2026-06-03 23:59:59.999999", 0), ("2026-06-04 00:00", 1)):
        rows = sent({"paid": paid_at, "due": [["2026-06-03"]]})
        await database.hold(rows)
        try:
            told = told_by(database, due_day="end")
            assert (await told("late", "paid"))["late_share"] == late
        finally:
            await database.forget(rows)


async def test_an_equal_division_along_a_match_on_postgresql(pg_gateway):
    database = Speaking(pg_gateway)
    held = 0
    for kind, name in on_match.CASES:
        rows = on_match.rows_of(on_match.HAND[kind][name])
        await database.hold(rows)
        try:
            await on_match.is_as_by_hand(database, kind, name, "postgres")
        finally:
            await database.forget(rows)
        held += 1
    assert held == 5
    for name, (case, wanted) in on_match.ROUTES.items():
        rows, flow = on_match.rows_of(case), ruled(on_match.TWO_ROUTES, shared="equal")
        await database.hold(rows)
        try:
            assert await on_match.given_by(database, flow) == wanted, name
        finally:
            await database.forget(rows)


async def test_a_line_that_names_two_records_stops_the_flow_on_postgresql(pg_gateway):
    database, found = Speaking(pg_gateway), []
    for flow, rows_of, _ in one_named.ENDS.values():
        for numbers, lines in (([7, 7, 8], [7, 8]), ([7, 8, 8], [7]), ([7, None, None], [7, None])):
            rows = rows_of(numbers, lines)
            await database.hold(rows)
            try:
                report = await FlowChecker(SqlglotFlowCheckCompiler()).check(
                    flow, database, at=datetime(2026, 4, 1), offset_minutes=0
                )
            finally:
                await database.forget(rows)
            found += [(r.outcome, r.detail["most"]) for r in one_named.said(report)]
    assert found == [("stop", 2), ("pass", 1), ("pass", 1)] * 2
    for kind, name in one_named.CASES:
        rows = one_named.rows_of(one_named.HAND[kind][name])
        for shared in one_named.SHARED:
            await database.hold(rows)
            try:
                flow = ruled(one_named.HAND_FLOWS[kind], shared=shared)
                await one_named.as_by_hand(database, kind, name, flow)
            finally:
                await database.forget(rows)


# -- the place view ----------------------------------------------------------------------


async def _orders_by_place(gateway, dialect: str) -> None:
    database = Speaking(gateway)
    for orders, asked in ((PLACED["orders"], places_by_hand), (HOURS, hours_by_hand)):
        rows = orders_rows(orders, dialect)
        await database.hold(rows)
        try:
            await asked(database, dialect)
        finally:
            await database.forget(rows)


async def test_places_by_hand_on_postgresql(pg_gateway):
    await _orders_by_place(pg_gateway, "postgres")


async def test_places_by_hand_on_mysql(mysql_gateway):
    await _orders_by_place(mysql_gateway, "mysql")


async def test_places_by_hand_on_oracle(oracle_gateway):
    # The unit tests' DuckDB reads Oracle's DATE without its time of day, so only here is it
    # seen that the median days between places keep their part of a day.
    await _orders_by_place(oracle_gateway, "oracle")


async def _world_by_place(name: str, gateway) -> dict[str, int]:
    world, database = load_world(name), Speaking(gateway)
    await database.hold(world)
    try:
        return await places_of_a_world(world, database, world.dialect)
    finally:
        await database.forget(world)


async def test_the_supply_worlds_places_on_postgresql(pg_gateway):
    held = await _world_by_place("tedarik", pg_gateway)
    assert held["days"] == held["transitions"] == 2 and held["stock"] == held["amount"] == 3


async def test_the_customer_worlds_places_on_mysql(mysql_gateway):
    held = await _world_by_place("musteri", mysql_gateway)
    assert held["days"] == held["transitions"] == 2 and held["amount"] == 6
