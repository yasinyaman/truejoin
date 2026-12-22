"""The flows on the engines they were written for: the same figures as on DuckDB.

The unit tests run the compiled SQL transpiled to DuckDB. Here PostgreSQL and MySQL run it
as it is written, with its moments and log values bound by the real drivers, beside the
reference queries written by hand.
"""

import pytest

from bench.discovery.worlds import Speaking
from tests.flows.support import check_flow, load_world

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


async def test_the_supply_world_on_postgresql(pg_gateway):
    held = await _held(load_world("tedarik"), pg_gateway)
    assert held == {"supply-chain": 16, "work-orders": 2}


async def test_the_customer_world_on_mysql(mysql_gateway):
    assert await _held(load_world("musteri"), mysql_gateway) == {"lead-to-payment": 16}
