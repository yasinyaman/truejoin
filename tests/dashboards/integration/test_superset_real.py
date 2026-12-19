"""Publishing to a real Superset: what it shows is what was worked out by hand.

Needs a Superset that already has a connection to the database the world is
loaded into (the one ``WARP_POSTGRES_HOST`` or ``WARP_MYSQL_HOST`` names):

    TRUEJOIN_SUPERSET_URL / _USER / _PASSWORD
    TRUEJOIN_SUPERSET_PG      the name of that connection, for PostgreSQL
    TRUEJOIN_SUPERSET_MYSQL   the same, for MySQL

Skipped when they are not set. What it publishes stays in that Superset under
a ``tj-`` address; publishing again replaces it.
"""

from __future__ import annotations

import os

import pytest

from tests.dashboards.support import Speaking, load_world, money
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.adapters.outbound.superset.bundle import BACKENDS, build_publication
from truejoin.adapters.outbound.superset.client import SupersetHost

pytestmark = pytest.mark.integration


def _host() -> SupersetHost:
    url = os.environ.get("TRUEJOIN_SUPERSET_URL")
    if not url:
        pytest.skip("TRUEJOIN_SUPERSET_URL is not set")
    return SupersetHost(
        url, os.environ["TRUEJOIN_SUPERSET_USER"], os.environ["TRUEJOIN_SUPERSET_PASSWORD"]
    )


async def _published_as_worked_out(world_name: str, connection_variable: str, gateway) -> None:
    connection = os.environ.get(connection_variable)
    if not connection:
        pytest.skip(f"{connection_variable} is not set")
    world = load_world(world_name)
    pattern = builtin_patterns()["transactions"]
    referee = world.expected["referee"]
    database = Speaking(gateway)
    await database.hold(world)
    try:
        async with _host() as host:
            target = next(d for d in await host.databases() if d.name == connection)
            assert target.backend == BACKENDS[world.profile.dialect]
            publication = build_publication(
                pattern,
                world.profile,
                SqlglotDatasetCompiler().compile(world.profile),
                database_uuid=target.uuid,
                lang="tr",
            )
            first = await host.publish(publication)
            again = await host.publish(publication)

            # The same objects, not a second set.
            assert (again.dashboard_id, again.dataset_id) == (first.dashboard_id, first.dataset_id)
            assert again.chart_uuids == first.chart_uuids
            assert again.database_id == target.id
            assert len(again.chart_uuids) == len(publication.queries)

            # What Superset computes is what was worked out by hand.
            (totals,) = await host.figures(again, publication.metrics)
            assert totals["rows"] == referee["rows"]
            assert totals["documents"] == referee["documents"]
            assert money(totals["total_1"]) == money(referee["measure_1"])
            assert money(totals["total_2"]) == money(referee["measure_2"])

            for dimension, expected in world.expected["by"].items():
                rows = await host.figures(again, ("total_1",), (dimension,))
                got = {row[dimension]: money(row["total_1"]) for row in rows}
                assert got == {key: money(value) for key, value in expected.items()}, dimension

            # Every chart's query runs.
            for query in publication.queries:
                assert await host.figures(again, query.metrics, query.columns), query.chart
    finally:
        await database.forget(world)


async def test_the_odoo_world_in_superset(pg_gateway) -> None:
    await _published_as_worked_out("odoo", "TRUEJOIN_SUPERSET_PG", pg_gateway)


async def test_the_erpnext_world_in_superset(mysql_gateway) -> None:
    await _published_as_worked_out("erpnext", "TRUEJOIN_SUPERSET_MYSQL", mysql_gateway)
