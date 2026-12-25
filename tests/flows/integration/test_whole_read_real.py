"""A whole read in one statement on the engines it is written for.

PostgreSQL is asked so by the product. The others are not yet (``READS_WHOLE``); their
statement is run here all the same, so that what it says is known when they are measured.
"""

import asyncio
import logging
import time
from dataclasses import replace

import pytest

from bench.discovery.worlds import Speaking
from tests.flows.adapters.test_places import HAND as PLACED
from tests.flows.adapters.test_places import (
    HOURS,
    PLACES,
    gathered,
    hours_by_hand,
    orders_flow,
    orders_rows,
    places_by_hand,
)
from tests.flows.adapters.test_same_day import (
    CASES,
    PATHS,
    RECORDS,
    Told,
    alone,
    anyhow,
    follows_the_paths,
    records,
)
from tests.flows.adapters.test_whole_read import (
    SHOP,
    compiled,
    of_every_number,
    reads_in,
    with_many_digits,
)
from tests.flows.domain.test_rules import OTHERWISE
from tests.flows.support import EVER, AtOnce, check_flow, load_world, moments_of, whole_as_apart
from truejoin.adapters.outbound import sqlglot_flow
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.application.settings import Settings
from truejoin.bootstrap import build_container
from truejoin.ports.flow_sql import FlowQuery

pytestmark = pytest.mark.integration


async def _as_apart(name: str, gateway) -> int:
    """Both views of a world's flows, with the default rules and with others."""
    world, database, held = load_world(name), Speaking(gateway), 0
    await database.hold(world)
    try:
        for flow in world.flows.values():
            places = PLACES[name] if flow is world.flow else SHOP
            for rules in ({}, OTHERWISE):
                for by in ("stage", "place"):
                    asked = compiled(gathered(flow, places, rules=rules), by=by)
                    for moments in reads_in(world):
                        held += await whole_as_apart(database, asked, **moments)
    finally:
        await database.forget(world)
    return held


async def _by_hand(name: str, gateway, monkeypatch) -> int:
    world, database = load_world(name), Speaking(gateway)
    await database.hold(world)
    try:
        return len(await check_flow(world, world.flow, AtOnce(database, monkeypatch)))
    finally:
        await database.forget(world)


async def _orders(gateway, dialect: str, monkeypatch) -> None:
    database = Speaking(gateway)
    for orders, by_hand in ((PLACED["orders"], places_by_hand), (HOURS, hours_by_hand)):
        rows = orders_rows(orders, dialect)
        await database.hold(rows)
        try:
            with monkeypatch.context() as patched:
                at_once = AtOnce(database, patched)
                await by_hand(at_once, dialect)
                assert at_once.handed == 6
            asked = compiled(orders_flow(dialect), by="place")
            assert await whole_as_apart(database, asked, at="2026-04-01", **EVER)
        finally:
            await database.forget(rows)


async def test_the_supply_world_in_one_statement_on_postgresql(pg_gateway, monkeypatch):
    assert await _as_apart("tedarik", pg_gateway) > 200
    assert await _by_hand("tedarik", pg_gateway, monkeypatch) == 22


async def test_the_customer_world_in_one_statement_on_mysql(mysql_gateway, monkeypatch):
    assert await _as_apart("musteri", mysql_gateway) > 200
    assert await _by_hand("musteri", mysql_gateway, monkeypatch) == 27


async def test_places_by_hand_in_one_statement_on_postgresql(pg_gateway, monkeypatch):
    await _orders(pg_gateway, "postgres", monkeypatch)


async def test_places_by_hand_in_one_statement_on_mysql(mysql_gateway, monkeypatch):
    await _orders(mysql_gateway, "mysql", monkeypatch)


async def test_places_by_hand_in_one_statement_on_oracle(oracle_gateway, monkeypatch):
    await _orders(oracle_gateway, "oracle", monkeypatch)


async def test_same_day_entries_in_one_statement_on_postgresql(pg_gateway, monkeypatch):
    database = Speaking(pg_gateway)
    rows, made = records(CASES), records(anyhow(seed=0))
    await database.hold(rows)
    try:
        with monkeypatch.context() as patched:
            at_once = AtOnce(database, patched)
            for name, path in PATHS.items():
                await follows_the_paths(Told(at_once, alone(name)), [path])
        await database.hold(made)
        assert await whole_as_apart(database, compiled(RECORDS), at="2026-06-15", **EVER) > 10
    finally:
        await database.forget(rows)


async def test_each_measure_keeps_its_own_kind_of_number_on_postgresql(pg_gateway):
    # The driver hands a numeric over as a Decimal, a whole number as an int and a double as
    # a float: the one statement gives back what each statement gives, to the last digit.
    world, database = with_many_digits(), Speaking(pg_gateway)
    await database.hold(world)
    try:
        for moments in reads_in(world):
            assert await whole_as_apart(database, compiled(of_every_number("postgres")), **moments)
    finally:
        await database.forget(world)


class Slowly:
    """The compiler, its one statement never done in time."""

    def compile(self, *args, **given):
        made = SqlglotFlowCompiler().compile(*args, **given)
        slow = FlowQuery("SELECT pg_sleep(60) AS figure", ("figure",))
        return replace(made, whole=replace(made.whole, query=slow))


async def test_the_service_reads_either_way_and_falls_back_on_postgresql(
    postgres_config, pg_gateway, tmp_path, monkeypatch, caplog
):
    world, database = load_world("tedarik"), Speaking(pg_gateway)
    settings = Settings(
        databases=[postgres_config],
        settings={"flows": {"storage_path": str(tmp_path / "flows"), "min_group": 1}},
    )
    window = moments_of(world.expected["windows"]["june"])
    await database.hold(world)
    try:
        flows = build_container(settings).flows
        name = world.flow.name
        await flows.certify(world.flow, postgres_config.name, by="ayse")

        async def read(service):
            asked = service.read(name, postgres_config.name, window["from"], window["to"])
            return (await asked).figures

        at_once = await read(flows)
        assert "one statement" not in caplog.text
        with monkeypatch.context() as patched:
            patched.setattr(sqlglot_flow, "READS_WHOLE", frozenset())
            flows.statements.keep_only([])
            assert await read(flows) == at_once
        # The driver is on a statement the server is still busy with: given up, and the
        # figures are read all the same.
        slow = replace(flows, compiler=Slowly(), query_seconds=2.0)
        with caplog.at_level(logging.WARNING):
            assert await asyncio.wait_for(read(slow), 30) == at_once
        assert "in one statement (TimeoutError)" in caplog.text
    finally:
        await database.forget(world)


async def test_the_second_read_does_not_wait_for_what_never_ends_on_postgresql(
    postgres_config, pg_gateway, tmp_path, caplog
):
    world, database = load_world("tedarik"), Speaking(pg_gateway)
    settings = Settings(
        databases=[postgres_config],
        settings={"flows": {"storage_path": str(tmp_path / "flows"), "min_group": 1}},
    )
    window, patience = moments_of(world.expected["windows"]["june"]), 3.0
    await database.hold(world)
    try:
        flows = build_container(settings).flows
        name = world.flow.name
        await flows.certify(world.flow, postgres_config.name, by="ayse")
        slow = replace(flows, compiler=Slowly(), query_seconds=patience)
        took, said = [], []
        with caplog.at_level(logging.WARNING):
            for _ in range(2):
                start = time.perf_counter()
                asked = slow.read(name, postgres_config.name, window["from"], window["to"])
                said.append((await asyncio.wait_for(asked, 30)).figures)
                took.append(time.perf_counter() - start)
        assert took[0] >= patience > took[1]
        assert said[0] == said[1]
        assert caplog.text.count("in one statement (TimeoutError)") == 1
    finally:
        await database.forget(world)
