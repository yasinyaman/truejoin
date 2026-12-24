"""A flow's history in one statement on the engines it is written for: every one is asked so."""

from datetime import datetime

import pytest

from bench.discovery.worlds import Speaking
from tests.flows.adapters.test_history import as_of, orders_by_hand, windows_in
from tests.flows.adapters.test_places import HAND, PLACES, gathered, orders_flow, orders_rows
from tests.flows.domain.test_rules import OTHERWISE
from tests.flows.support import history_as_apart, history_by_hand, load_world, moments_of, weekly
from truejoin.application.settings import Settings
from truejoin.bootstrap import build_container
from truejoin.domain.flows.windows import windows_back

pytestmark = pytest.mark.integration


async def _world(name: str, gateway) -> int:
    """Both views of a world's flow, with the default rules and with others; a year of weeks;
    eight calendar months up to a 31st; and the figures by hand."""
    world, database, held = load_world(name), Speaking(gateway), 0
    await database.hold(world)
    try:
        for rules in ({}, OTHERWISE):
            flow = gathered(world.flow, PLACES[name], rules=rules)
            for by in ("stage", "place"):
                held += await history_as_apart(database, flow, windows_in(world), by)
        held += await history_as_apart(database, world.flow, weekly(as_of(world), 53))
        months = windows_back(datetime(2026, 7, 31), 8, 1, "months")
        held += await history_as_apart(database, world.flow, months)
        assert await history_by_hand(world, world.flow, database) == 8
    finally:
        await database.forget(world)
    return held


async def _orders(gateway, dialect: str) -> None:
    database, rows = Speaking(gateway), orders_rows(HAND["orders"], dialect)
    weeks = weekly(moments_of({"at": HAND["at"]})["at"], 8)
    await database.hold(rows)
    try:
        await orders_by_hand(database, dialect)
        for by in ("stage", "place"):
            assert await history_as_apart(database, orders_flow(dialect), weeks, by) > 20
    finally:
        await database.forget(rows)


async def test_the_history_of_the_supply_world_on_postgresql(pg_gateway):
    assert await _world("tedarik", pg_gateway) > 300


async def test_the_history_of_the_customer_world_on_mysql(mysql_gateway):
    assert await _world("musteri", mysql_gateway) > 300


async def test_a_history_of_places_by_hand_on_postgresql(pg_gateway):
    await _orders(pg_gateway, "postgres")


async def test_a_history_of_places_by_hand_on_mysql(mysql_gateway):
    await _orders(mysql_gateway, "mysql")


async def test_a_history_of_places_by_hand_on_oracle(oracle_gateway):
    await _orders(oracle_gateway, "oracle")


async def test_the_service_gives_the_figures_of_eight_reads_on_postgresql(
    postgres_config, pg_gateway, tmp_path
):
    world, database = load_world("tedarik"), Speaking(pg_gateway)
    settings = Settings(
        databases=[postgres_config],
        settings={"flows": {"storage_path": str(tmp_path / "flows"), "min_group": 1}},
    )
    await database.hold(world)
    try:
        flows = build_container(settings).flows
        name, where = world.flow.name, postgres_config.name
        await flows.certify(world.flow, where, by="ayse")
        past = await flows.history(name, where, as_of(world))
        assert len(past.moments) == 8 and past.moments[-1].counted.value == 11
        for one in past.moments:
            figures = (await flows.read(name, where, one.start, one.end)).figures
            assert (one.counted, one.stock, one.inflow) == (
                figures.counted, figures.stock, figures.inflow,
            )  # fmt: skip
        # Now, by this server's clock: a moment with parts of a second, which the driver takes.
        now = await flows.history(name, where, count=1)
        assert now.moments[0].counted.value is not None
    finally:
        await database.forget(world)
