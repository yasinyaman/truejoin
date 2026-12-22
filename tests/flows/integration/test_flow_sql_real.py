"""The flows on the engines they were written for: the same figures as on DuckDB.

The unit tests run the compiled SQL transpiled to DuckDB. Here PostgreSQL and MySQL run it
as it is written, with its moments and log values bound by the real drivers, beside the
reference queries written by hand.
"""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from bench.discovery.worlds import Speaking
from tests.flows.adapters.test_flow_decisions import (
    HAND,
    by_object,
    by_stage,
    deliveries,
    sharing,
)
from tests.flows.support import (
    CHECKS_BY_HAND,
    check_flow,
    check_the_checks,
    figures_of,
    load_world,
    report_on,
)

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
