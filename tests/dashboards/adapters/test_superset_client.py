"""The Superset client against a stand-in server: what it sends and what it refuses to believe."""

from __future__ import annotations

import json

import httpx
import pytest

from tests.dashboards.adapters.test_superset_bundle import publication
from truejoin.adapters.outbound.superset.client import SupersetHost
from truejoin.ports.dashboard_host import DashboardHostError

SECRET = "s3cret-of-superset"
HTML = httpx.Response(
    200, text="<!doctype html><title>Sign in</title>", headers={"content-type": "text/html"}
)


class Server:
    """Answers as Superset 6.1 was seen to, and keeps what it was sent."""

    def __init__(self) -> None:
        self.sent = publication()
        self.requests: list[httpx.Request] = []
        self.answers: dict[tuple[str, str], httpx.Response] = {}
        self.chart_uuids = [
            c["uuid"] for n, c in self.sent.files.items() if n.startswith("charts/")
        ]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        key = (request.method, request.url.path)
        if key in self.answers:
            return self.answers[key]
        path, slug = request.url.path, self.sent.slug
        if path == "/api/v1/security/login":
            return httpx.Response(200, json={"access_token": "tok"})
        if path == "/api/v1/security/csrf_token/":
            return httpx.Response(200, json={"result": "csrf"})
        if path == "/api/v1/database/":
            return httpx.Response(
                200,
                json={
                    "result": [
                        {"id": 8, "database_name": "odoo", "uuid": "u-8", "backend": "postgresql"}
                    ]
                },
            )
        if path == "/api/v1/assets/import/":
            if request.headers.get("x-csrftoken") != "csrf" or "referer" not in request.headers:
                return HTML
            return httpx.Response(200, json={"message": "OK"})
        if path == f"/api/v1/dashboard/{slug}":
            return httpx.Response(
                200, json={"result": {"id": 31, "uuid": self.sent.dashboard_uuid}}
            )
        if path == f"/api/v1/dashboard/{slug}/datasets":
            return httpx.Response(
                200,
                json={
                    "result": [
                        {
                            "id": 17,
                            "table_name": self.sent.dataset_name,
                            "sql": "SELECT 1",
                            "database": {"id": 8},
                        }
                    ]
                },
            )
        if path == f"/api/v1/dashboard/{slug}/charts":
            return httpx.Response(
                200, json={"result": [{"id": i} for i, _ in enumerate(self.chart_uuids)]}
            )
        if path.startswith("/api/v1/chart/") and request.method == "GET":
            return httpx.Response(
                200, json={"result": {"uuid": self.chart_uuids[int(path.rsplit("/", 1)[1])]}}
            )
        if path == "/api/v1/chart/data":
            return httpx.Response(200, json={"result": [{"data": [{"total_1": 6000.0}]}]})
        return httpx.Response(404, json={"message": "Not found"})

    def host(self) -> SupersetHost:
        return SupersetHost(
            "http://superset.test/", "admin", SECRET, transport=httpx.MockTransport(self)
        )

    def paths(self) -> list[str]:
        return [r.url.path for r in self.requests]


async def test_publish_signs_in_sends_sparse_and_reads_back() -> None:
    server = Server()
    async with server.host() as host:
        done = await host.publish(server.sent)

    assert server.paths()[:3] == [
        "/api/v1/security/login",
        "/api/v1/security/csrf_token/",
        "/api/v1/assets/import/",
    ]
    sent = server.requests[2]
    assert sent.headers["authorization"] == "Bearer tok"
    assert sent.headers["x-csrftoken"] == "csrf"
    assert sent.headers["referer"] == "http://superset.test"
    body = sent.content
    assert b'name="sparse"' in body and b"true" in body
    assert b'name="passwords"' not in body and SECRET.encode() not in body
    assert (done.dashboard_id, done.dataset_id, done.database_id) == (31, 17, 8)
    assert done.url == f"http://superset.test/superset/dashboard/{server.sent.slug}/"
    assert done.chart_uuids == frozenset(server.chart_uuids)


async def test_it_signs_in_once() -> None:
    server = Server()
    async with server.host() as host:
        databases = await host.databases()
        await host.databases()

    assert server.paths().count("/api/v1/security/login") == 1
    assert [(d.id, d.name, d.uuid, d.backend) for d in databases] == [
        (8, "odoo", "u-8", "postgresql")
    ]


async def test_a_sign_in_page_with_status_200_is_not_an_answer() -> None:
    server = Server()
    server.answers[("POST", "/api/v1/assets/import/")] = HTML
    async with server.host() as host:
        with pytest.raises(DashboardHostError, match="no JSON"):
            await host.publish(server.sent)
    assert f"/api/v1/dashboard/{server.sent.slug}" not in server.paths()


async def test_an_ok_with_nothing_written_is_caught_by_reading_back() -> None:
    server = Server()
    server.answers[("GET", f"/api/v1/dashboard/{server.sent.slug}")] = httpx.Response(
        404, json={"message": "Not found"}
    )
    async with server.host() as host:
        with pytest.raises(DashboardHostError, match="404"):
            await host.publish(server.sent)


async def test_another_dashboard_under_the_same_address_is_refused() -> None:
    server = Server()
    server.answers[("GET", f"/api/v1/dashboard/{server.sent.slug}")] = httpx.Response(
        200, json={"result": {"id": 1, "uuid": "someone-elses"}}
    )
    async with server.host() as host:
        with pytest.raises(DashboardHostError, match="another dashboard"):
            await host.publish(server.sent)


async def test_missing_charts_are_counted() -> None:
    server = Server()
    server.answers[("GET", f"/api/v1/dashboard/{server.sent.slug}/charts")] = httpx.Response(
        200, json={"result": [{"id": 0}, {"id": 1}]}
    )
    async with server.host() as host:
        with pytest.raises(DashboardHostError, match="2 of the 9 charts"):
            await host.publish(server.sent)


async def test_the_dataset_must_be_the_one_sent() -> None:
    server = Server()
    server.answers[("GET", f"/api/v1/dashboard/{server.sent.slug}/datasets")] = httpx.Response(
        200, json={"result": [{"id": 1, "table_name": "other", "database": {"id": 8}}]}
    )
    async with server.host() as host:
        with pytest.raises(DashboardHostError, match="dataset"):
            await host.publish(server.sent)


async def test_the_password_is_in_no_error() -> None:
    server = Server()
    server.answers[("POST", "/api/v1/security/login")] = httpx.Response(
        401, json={"message": "Not authorized"}
    )
    async with server.host() as host:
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


async def test_figures_asks_the_published_dataset() -> None:
    server = Server()
    async with server.host() as host:
        done = await host.publish(server.sent)
        rows = await host.figures(done, ("total_1",), ("dimension_1",))

    asked = json.loads(server.requests[-1].content)
    assert asked["datasource"] == {"id": 17, "type": "table"}
    assert asked["queries"] == [{"metrics": ["total_1"], "columns": ["dimension_1"]}]
    assert rows == [{"total_1": 6000.0}]


async def test_a_query_superset_cannot_run_is_an_error() -> None:
    server = Server()
    async with server.host() as host:
        done = await host.publish(server.sent)
        server.answers[("POST", "/api/v1/chart/data")] = httpx.Response(
            200, json={"result": [{"error": "permission denied for table sale_order", "data": []}]}
        )
        with pytest.raises(DashboardHostError, match="permission denied"):
            await host.figures(done, ("total_1",))
        server.answers[("POST", "/api/v1/chart/data")] = httpx.Response(
            200, text="{broken", headers={"content-type": "application/json"}
        )
        with pytest.raises(DashboardHostError, match="broken JSON"):
            await host.figures(done, ("total_1",))
