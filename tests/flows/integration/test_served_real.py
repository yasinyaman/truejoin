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
from tests.flows.support import check_served, load_world
from truejoin.application.settings import Settings
from truejoin.bootstrap import build_container

pytestmark = pytest.mark.integration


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
