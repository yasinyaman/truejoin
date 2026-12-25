"""Publishing to a real Superset: what it shows is what was worked out by hand.

Needs a Superset that already has a connection to the database the world is
loaded into (the one ``WARP_POSTGRES_HOST`` or ``WARP_MYSQL_HOST`` names):

    TRUEJOIN_SUPERSET_URL / _USER / _PASSWORD
    TRUEJOIN_SUPERSET_PG      the name of that connection, for PostgreSQL
    TRUEJOIN_SUPERSET_MYSQL   the same, for MySQL
    TRUEJOIN_SUPERSET_PG_NOREAD   optional: a connection to the PostgreSQL one
                                  whose account may not read its tables

Skipped when they are not set. What it publishes stays in that Superset under
a ``tj-`` address; publishing again replaces it.
"""

from __future__ import annotations

import os

import pytest

from tests.dashboards.support import Speaking, load_world, money
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.adapters.outbound.superset.bundle import (
    BACKENDS,
    SupersetWriter,
    build_publication,
)
from truejoin.adapters.outbound.superset.client import SupersetHost
from truejoin.application.dashboards.publishing import AccessError, DriftError, Publisher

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
            assert {c.id for c in again.charts} == {c.id for c in first.charts}
            assert again.database_id == target.id
            assert {c.uuid for c in again.charts} == publication.chart_uuids
            # What Superset gives back hashes as what was sent: no drift from itself.
            assert again.held == again.sealed == publication.seal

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


async def test_publishing_safely_on_a_real_superset(pg_gateway) -> None:
    connection = os.environ.get("TRUEJOIN_SUPERSET_PG")
    if not connection:
        pytest.skip("TRUEJOIN_SUPERSET_PG is not set")
    world = load_world("odoo")
    pattern = builtin_patterns()["transactions"]
    source = Speaking(pg_gateway)
    await source.hold(world)
    try:
        async with _host() as host:
            publisher = Publisher(SqlglotDatasetCompiler(), SupersetWriter(), host)

            async def publish(profile=world.profile, **options):
                return await publisher.publish(
                    pattern, profile, connection=connection, source=source, allow_draft=True,
                    copy="safety", **options,
                )  # fmt: skip

            await publisher.unpublish(pattern, world.profile, connection=connection, copy="safety")
            first = await publish()
            assert first.created and first.compared and first.charts == 9
            assert money(first.figures["total_1"]) == money(world.expected["referee"]["measure_1"])
            assert not (await publish()).created  # twice: no drift from Superset's own rewriting

            # Someone renames a chart in Superset.
            plan = await publisher.plan(
                pattern, world.profile, connection=connection, allow_draft=True, copy="safety"
            )
            state = await host.state(plan.publication)
            chart = next(c for c in state.charts if c.title == "Number of Rows")
            await host._call("PUT", f"/api/v1/chart/{chart.id}", json={"slice_name": "By hand"})
            with pytest.raises(DriftError) as stopped:
                await publish()
            assert stopped.value.differences == ("chart 'By hand' was changed",)
            await publish(force=True)

            # A role goes: its chart goes with it, and only that one.
            profile = world.profile.model_copy(
                update={
                    "roles": {k: v for k, v in world.profile.roles.items() if k != "dimension_3"}
                }
            )
            assert (await publish(profile)).removed == ("Top Product (up to 10)",)
            assert len((await host.state(plan.publication)).charts) == 8

            assert await publisher.unpublish(pattern, profile, connection=connection, copy="safety")
            assert await host.state(plan.publication) is None

            # An account that may not read: refused, with what to grant, and nothing left.
            noread = os.environ.get("TRUEJOIN_SUPERSET_PG_NOREAD")
            if noread:
                with pytest.raises(AccessError) as refused:
                    await publisher.publish(
                        pattern, world.profile, connection=noread, source=source, allow_draft=True
                    )
                assert "permission denied" in str(refused.value)
                assert refused.value.statements[0].startswith(
                    'GRANT SELECT ON "sale_order_line" TO'
                )
                gone = await publisher.plan(
                    pattern, world.profile, connection=noread, allow_draft=True
                )
                assert gone.creates
    finally:
        await source.forget(world)
