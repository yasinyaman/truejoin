"""The attack on the allow list, put to ``truejoin flow`` on a real PostgreSQL.

The smuggled text moves a sequence, so whether any of it ran is asked of the database and
not of the code that says it refused.
"""

import asyncio

import pytest
from click.testing import CliRunner

from bench.discovery.worlds import Speaking
from tests.dashboards.adapters.test_allow_list import smuggling
from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.support import load_world
from truejoin.adapters.inbound.cli import flows as cli
from truejoin.adapters.outbound.flows.flow_files import write_flow
from truejoin.application.settings import Settings
from truejoin.bootstrap import build_container

pytestmark = pytest.mark.integration

ATTACK = smuggling("(SELECT nextval('allow_list_canary')) > 99999", "date_order")


async def test_check_and_certify_refuse_it_and_none_of_it_runs(
    postgres_config, pg_gateway, tmp_path
):
    settings = Settings(
        databases=[postgres_config],
        settings={
            "catalog": {"storage_path": str(tmp_path / "catalogs")},
            "flows": {"storage_path": str(tmp_path / "flows")},
        },
    )
    world, database = load_world("tedarik"), Speaking(pg_gateway)
    file = tmp_path / "flow.yaml"
    file.write_text(
        write_flow(changed(world.flow, objects__order__counts=[{"expr": ATTACK}])),
        encoding="utf-8",
    )
    await database.hold(world)
    await pg_gateway.execute_query("CREATE SEQUENCE allow_list_canary")
    try:
        said = {}
        for command in ("check", "certify"):
            args = [command, "-d", postgres_config.name, "-f", str(file)]
            factory = {"container_factory": lambda path: build_container(settings)}
            said[command] = await asyncio.to_thread(CliRunner().invoke, cli.flow, args, obj=factory)
        (moved,) = await pg_gateway.execute_query("SELECT is_called FROM allow_list_canary")
        assert moved["is_called"] is False
        for result in said.values():
            assert result.exit_code == 1
            assert "objects.order.counts[0]: " in result.output
            assert "must be a bare word" in result.output
        assert not list((tmp_path / "flows").glob("**/*.yaml"))
    finally:
        await pg_gateway.execute_query("DROP SEQUENCE allow_list_canary")
        await database.forget(world)
