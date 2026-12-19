"""The Superset client against a stand-in server: what it sends and what it refuses to believe."""

from __future__ import annotations

import json

import httpx
import pytest

from tests.dashboards.fake_superset import HTML, FakeSuperset
from tests.dashboards.support import DuckDbSpeaking, load_world
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.adapters.outbound.superset.bundle import build_publication
from truejoin.adapters.outbound.superset.client import SupersetHost
from truejoin.ports.dashboard_host import DashboardHostError, HostDatabase

SECRET = "s3cret-of-superset"


def sent(**options):
    profile = load_world("odoo").profile
    return build_publication(
        builtin_patterns()["transactions"], profile, SqlglotDatasetCompiler().compile(profile),
        database_uuid="db-8", **options,
    )  # fmt: skip


@pytest.fixture
def server() -> FakeSuperset:
    return FakeSuperset(DuckDbSpeaking.holding(load_world("odoo")))


async def test_publish_signs_in_sends_sparse_and_reads_back(server: FakeSuperset) -> None:
    publication = sent()
    async with server.host(SECRET) as host:
        state = await host.publish(publication)

    assert server.paths()[:3] == [
        "/api/v1/security/login", "/api/v1/security/csrf_token/", "/api/v1/assets/import/",
    ]  # fmt: skip
    request = server.requests[2]
    assert request.headers["x-csrftoken"] == "csrf"
    assert request.headers["referer"] == "http://superset.test"
    assert b'name="sparse"' in request.content
    assert b'name="passwords"' not in request.content and SECRET.encode() not in request.content
    assert state.url == f"http://superset.test/superset/dashboard/{publication.slug}/"
    assert state.database_id == 8
    assert {c.uuid for c in state.charts} == publication.chart_uuids
    assert all(c.managed for c in state.charts)


async def test_what_comes_back_hashes_as_what_was_sent(server: FakeSuperset) -> None:
    # Superset renumbers charts, adds to their params and rewrites filter targets:
    # none of that may look like a change.
    publication = sent()
    async with server.host() as host:
        state = await host.publish(publication)

    assert state.held == publication.seal
    assert state.sealed == publication.seal
    assert len(publication.seal) == 11  # nine charts, the dataset, the dashboard


async def test_nothing_under_the_address_is_none(server: FakeSuperset) -> None:
    async with server.host() as host:
        assert await host.state(sent()) is None


async def test_it_signs_in_once_and_lists_connections(server: FakeSuperset) -> None:
    async with server.host() as host:
        databases = await host.databases()
        await host.databases()
        assert host.speaks(databases[0], "postgres")
        assert not host.speaks(databases[0], "mysql")
        assert not host.speaks(databases[0], "klingon")
        assert await host.account(databases[0]) == "bi_ro"

    assert server.paths().count("/api/v1/security/login") == 1
    assert databases[0] == HostDatabase(8, "main", "db-8", "postgresql")


async def test_a_sign_in_page_with_status_200_is_not_an_answer(server: FakeSuperset) -> None:
    server.answers[("POST", "/api/v1/assets/import/")] = HTML
    async with server.host() as host:
        with pytest.raises(DashboardHostError, match="no JSON"):
            await host.publish(sent())
    assert server.imports == 0


async def test_an_ok_with_nothing_written_is_caught(server: FakeSuperset) -> None:
    server.answers[("POST", "/api/v1/assets/import/")] = httpx.Response(200, json={"message": "OK"})
    async with server.host() as host:
        with pytest.raises(DashboardHostError, match="nothing was written"):
            await host.publish(sent())


async def test_another_dashboard_under_the_same_address_is_refused(server: FakeSuperset) -> None:
    publication = sent()
    async with server.host() as host:
        await host.publish(publication)
        (board,) = server.dashboards.values()
        server.dashboards = {"someone-elses": {**board, "uuid": "someone-elses"}}
        with pytest.raises(DashboardHostError, match="another dashboard"):
            await host.state(publication)


async def test_something_else_than_was_sent_is_refused(server: FakeSuperset) -> None:
    publication = sent()
    async with server.host() as host:
        await host.publish(publication)
        # The next import is swallowed, and a chart differs from what is sent.
        server.answers[("POST", "/api/v1/assets/import/")] = httpx.Response(
            200, json={"message": "OK"}
        )
        server.chart_titled("Revenue over time")["params"]["time_grain_sqla"] = "P1D"
        with pytest.raises(DashboardHostError, match="not what was sent: chart/"):
            await host.publish(publication)


async def test_a_seal_that_is_gone_or_broken_reads_as_none(server: FakeSuperset) -> None:
    publication = sent()
    async with server.host() as host:
        await host.publish(publication)
        (dataset,) = server.datasets.values()
        for broken in ({}, {"truejoin": "x"}, {"truejoin": {"seal": {"dashboard": 5}}}, None):
            dataset["extra"] = broken
            assert (await host.state(publication)).sealed is None


async def test_the_password_is_in_no_error(server: FakeSuperset) -> None:
    server.answers[("POST", "/api/v1/security/login")] = httpx.Response(401, json={"message": "no"})
    async with server.host(SECRET) as host:
        with pytest.raises(DashboardHostError) as refused:
            await host.databases()
    assert SECRET not in str(refused.value) and "401" in str(refused.value)

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach, body was {request.content!r}")

    host = SupersetHost(
        "http://superset.test", "admin", SECRET, transport=httpx.MockTransport(down)
    )
    with pytest.raises(DashboardHostError) as unreachable:
        await host.databases()
    await host.close()
    assert SECRET not in str(unreachable.value) and "ConnectError" in str(unreachable.value)
    assert unreachable.value.__cause__ is None


async def test_figures_are_the_published_datasets_own(server: FakeSuperset) -> None:
    publication = sent()
    async with server.host() as host:
        state = await host.publish(publication)
        (totals,) = await host.figures(state, ("total_1", "rows"))
        by = await host.figures(state, ("total_1",), ("dimension_1",))

    asked = json.loads(server.requests[-1].content)
    assert asked["datasource"] == {"id": state.dataset_id, "type": "table"}
    assert asked["queries"] == [{"metrics": ["total_1"], "columns": ["dimension_1"]}]
    assert totals == {"total_1": 6000.0, "rows": 6}
    assert {r["dimension_1"]: r["total_1"] for r in by} == {"Mobilya": 5700.0, "Aksesuar": 300.0}


async def test_a_query_superset_cannot_run_is_an_error(server: FakeSuperset) -> None:
    async with server.host() as host:
        state = await host.publish(sent())
        server.deny = "permission denied for table sale_order"
        with pytest.raises(DashboardHostError, match="permission denied"):
            await host.figures(state, ("total_1",))
        server.answers[("POST", "/api/v1/chart/data")] = httpx.Response(
            200, json={"result": [{"error": "column does not exist", "data": []}]}
        )
        with pytest.raises(DashboardHostError, match="column does not exist"):
            await host.figures(state, ("total_1",))
        server.answers[("POST", "/api/v1/chart/data")] = httpx.Response(
            200, text="{broken", headers={"content-type": "application/json"}
        )
        with pytest.raises(DashboardHostError, match="broken JSON"):
            await host.figures(state, ("total_1",))


async def test_unpublish_removes_what_publications_wrote_and_nothing_else(
    server: FakeSuperset,
) -> None:
    publication = sent()
    async with server.host() as host:
        state = await host.publish(publication)
        # A chart a person made, placed on this dashboard by hand.
        server.charts["theirs"] = {
            "id": 999, "slice_name": "Mine", "viz_type": "table", "params": {},
            "dataset_uuid": publication.dataset_uuid,
        }  # fmt: skip
        next(iter(server.dashboards.values()))["charts"].add("theirs")
        state = await host.state(publication)
        await host.unpublish(state)
        assert await host.state(publication) is None
        await host.unpublish(state)  # a second time is not an error

    assert list(server.charts) == ["theirs"]
    assert not server.dashboards and not server.datasets


async def test_an_account_that_may_not_see_the_connection_gets_no_name(
    server: FakeSuperset,
) -> None:
    # Superset shows a connection's address only to who may edit connections.
    server.answers[("GET", "/api/v1/database/8/connection")] = httpx.Response(
        403, json={"message": "Forbidden"}
    )
    async with server.host() as host:
        (database, _) = await host.databases()
        assert await host.account(database) == ""


async def test_a_500_with_a_page_points_at_ownership(server: FakeSuperset) -> None:
    server.answers[("POST", "/api/v1/assets/import/")] = httpx.Response(
        500, text="<html>Internal error</html>", headers={"content-type": "text/html"}
    )
    async with server.host() as host:
        with pytest.raises(DashboardHostError, match=r"\(500\).*does not own"):
            await host.publish(sent())
