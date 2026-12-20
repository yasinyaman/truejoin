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


async def _checked(world, database):
    from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
    from truejoin.application.dashboards.checker import ProfileChecker

    await database.hold(world)
    try:
        return await ProfileChecker(SqlglotDatasetCompiler()).check(world.profile, database)
    finally:
        await database.forget(world)


async def test_the_checks_ask_postgresql_itself(pg_gateway):
    world = load_world("odoo")
    report = await _checked(world, Speaking(pg_gateway))

    assert report.stops == ()
    assert report.of("header_matches_lines").outcome == "pass"
    assert report.of("grain_unique").detail["rows"] == world.expected["referee"]["rows"]
    assert report.of("excluded_share", "filters[0]").detail["share_of_amount"] == "0.7508"


async def test_the_checks_ask_mysql_itself(mysql_gateway):
    world = load_world("erpnext")
    report = await _checked(world, Speaking(mysql_gateway))

    assert report.stops == ()
    assert report.of("header_matches_lines").outcome == "pass"
    assert report.of("grain_unique").detail["rows"] == world.expected["referee"]["rows"]
