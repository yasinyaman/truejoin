"""Checkpoint 1: every figure of both worlds, through the service, on the real engines.

As the product runs it: its own container on a configured database, the flow certified, kept
and read back, one aggregate at the source for each figure. With the least group at one
every figure worked out by hand comes out, and the analytics store, which is running beside
it, holds no table.
"""

import asyncio

import pytest

from bench.discovery.worlds import Speaking
from tests.e2e.test_flows import tables_held
from tests.flows.support import check_goal, check_served, load_world
from truejoin.application.flows.service import FlowMisfitError
from truejoin.application.settings import Settings
from truejoin.bootstrap import build_container

pytestmark = pytest.mark.integration


async def test_a_read_only_account_reads_every_figure_and_a_blind_one_is_told_so(
    postgres_config, pg_gateway, tmp_path
):
    # What its catalog shows an account that may only SELECT is not what it shows an owner.
    world, reader = load_world("tedarik"), "flows_reader"
    tables = ", ".join(f'"{table}"' for table in world.tables)
    schema = postgres_config.options.get("schema", "public")
    database = Speaking(pg_gateway)
    owner = Settings(
        databases=[postgres_config],
        settings={"flows": {"storage_path": str(tmp_path / "flows"), "min_group": 1}},
    )
    read_only = postgres_config.model_copy(
        update={"readonly_username": reader, "readonly_password": "reader"}
    )
    held_back = owner.model_copy(update={"databases": [read_only]})
    await database.hold(world)
    await pg_gateway.execute_query(f"CREATE ROLE {reader} LOGIN PASSWORD 'reader'")
    try:
        await pg_gateway.execute_query(f"GRANT USAGE ON SCHEMA {schema} TO {reader}")
        await pg_gateway.execute_query(f"GRANT SELECT ON {tables} TO {reader}")
        await build_container(owner).flows.certify(world.flow, read_only.name, by="owner")
        flows = build_container(held_back).flows
        assert (await flows.look(world.flow.name, read_only.name)).match == "exact"
        assert len(await check_served(world, flows, read_only.name)) == 24
        await pg_gateway.execute_query(f"REVOKE SELECT ON {tables} FROM {reader}")
        with pytest.raises(FlowMisfitError, match="its account may not see it"):
            await flows.look(world.flow.name, read_only.name)
    finally:
        await pg_gateway.execute_query(f"DROP OWNED BY {reader}")
        await pg_gateway.execute_query(f"DROP ROLE {reader}")
        await database.forget(world)


async def _served(world, config, gateway, tmp_path) -> list[str]:
    settings = Settings(
        databases=[config],
        settings={
            "catalog": {"storage_path": str(tmp_path / "catalogs")},
            "flows": {"storage_path": str(tmp_path / "flows"), "min_group": 1},
        },
        olap={"threads": 1, "memory_limit": "256MB"},
    )
    database = Speaking(gateway)
    await database.hold(world)
    container = build_container(settings)
    try:
        fusion = await asyncio.to_thread(container.olap_factory, "development")
        try:
            held = await check_served(world, container.flows, config.name)
            assert await check_goal(world, container.flows, config.name) >= 3
            assert tables_held(fusion) == 0
        finally:
            await asyncio.to_thread(fusion.close)
    finally:
        await database.forget(world)
    return held


async def test_the_supply_world_served_from_postgresql(postgres_config, pg_gateway, tmp_path):
    assert len(await _served(load_world("tedarik"), postgres_config, pg_gateway, tmp_path)) == 24


async def test_the_customer_world_served_from_mysql(mysql_config, mysql_gateway, tmp_path):
    assert len(await _served(load_world("musteri"), mysql_config, mysql_gateway, tmp_path)) == 27
