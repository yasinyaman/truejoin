"""The worlds on the engines they were written for: the same figures as on DuckDB.

The unit tests run each world transpiled to DuckDB. This is the proof that the
transpiling did not change the question: PostgreSQL and MySQL return, for the
same statements, the figures worked out by hand.
"""

import pytest

from tests.dashboards.support import Speaking, check_world, load_world

pytestmark = pytest.mark.integration


async def test_the_odoo_world_on_postgresql(pg_gateway):
    world = load_world("odoo")
    database = Speaking(pg_gateway)
    await database.hold(world)
    try:
        await check_world(world, database)
    finally:
        await database.forget(world)


async def test_the_erpnext_world_on_mysql(mysql_gateway):
    world = load_world("erpnext")
    database = Speaking(mysql_gateway)
    await database.hold(world)
    try:
        await check_world(world, database)
    finally:
        await database.forget(world)
