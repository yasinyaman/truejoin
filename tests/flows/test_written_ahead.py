"""The statements of the kept flows, written once the server answers and before anybody asks."""

from __future__ import annotations

import asyncio
import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.support import Served, load_world, moments_of
from tests.flows.test_service import Counting, certified
from truejoin.adapters.inbound.http.app import create_app
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.application.flows.statements import Statements
from truejoin.application.settings import RuntimeEnv
from truejoin.bootstrap import build_container
from truejoin.ports.flow_sql import FlowSqlError

SUPPLY = load_world("tedarik")
ORDERS = SUPPLY.flows["work-orders"]
JUNE = moments_of(SUPPLY.expected["windows"]["june"])


@pytest.fixture
def supply(tmp_path: Path) -> Served:
    return Served(tmp_path, "tedarik")


async def test_what_is_asked_first_finds_its_statements_written(supply: Served) -> None:
    await certified(supply)
    await certified(supply, ORDERS)
    compiler = Counting()
    served = replace(supply.flows, compiler=compiler)
    await served.ahead.write()
    assert sorted(compiler.compiled) == sorted([SUPPLY.flow.digest, ORDERS.digest])
    assert threading.get_ident() not in compiler.threads
    await served.fitting("tedarik")
    await served.read("supply-chain", "tedarik", JUNE["from"], JUNE["to"])
    assert len(compiler.compiled) == 2


async def test_every_flows_stages_come_before_any_flows_places(supply: Served) -> None:
    await certified(supply, gathered(SUPPLY.flow, PLACES["tedarik"]))
    await certified(supply, gathered(ORDERS, {"all": [stage.id for stage in ORDERS.stages]}))

    class Views(Counting):
        def __init__(self) -> None:
            super().__init__()
            self.views: list[str] = []

        def compile(self, flow, schema=None, by="stage"):
            self.views.append(by)
            return super().compile(flow, schema, by)

    compiler = Views()
    await replace(supply.flows, compiler=compiler).ahead.write()
    assert compiler.views == ["stage", "stage", "place", "place"]


async def test_nothing_is_written_while_somebody_asks(supply: Served) -> None:
    await certified(supply)
    compiler = Counting()
    served = replace(supply.flows, compiler=compiler)
    with served.ahead.asking():
        writing = asyncio.create_task(served.ahead.write())
        await asyncio.sleep(0.2)
        assert compiler.compiled == []
        with served.ahead.asking():  # two at once: the first to leave lets nothing start
            pass
        await asyncio.sleep(0.1)
        assert compiler.compiled == []
    await asyncio.wait_for(writing, 10)
    assert compiler.compiled == [SUPPLY.flow.digest]


async def test_one_that_cannot_be_written_stops_no_other(supply: Served) -> None:
    await certified(supply)
    await certified(supply, ORDERS)

    class Stricter(Counting):
        def compile(self, flow, schema=None, by="stage"):
            if flow.name == "supply-chain":
                raise FlowSqlError("not something a flow may say")
            return super().compile(flow, schema, by)

    compiler = Stricter()
    await replace(supply.flows, compiler=compiler).ahead.write()
    assert compiler.compiled == [ORDERS.digest]


async def test_a_folder_that_cannot_be_read_is_logged_by_kind_only(
    supply: Served, monkeypatch, caplog
) -> None:
    def refuse(self: FileFlowStore):
        raise PermissionError("/a/path/nobody/is/told")

    monkeypatch.setattr(FileFlowStore, "all", refuse)
    await supply.flows.ahead.write()
    assert "PermissionError" in caplog.text and "/a/path" not in caplog.text


async def test_no_more_are_written_than_are_kept(supply: Served) -> None:
    await certified(supply)
    await certified(supply, ORDERS)
    compiler = Counting()
    served = replace(supply.flows, compiler=compiler)
    object.__setattr__(served, "statements", Statements(compiler, most=1))
    object.__setattr__(served, "ahead", type(served.ahead)(served.kept, served.statements))
    await served.ahead.write()
    assert len(compiler.compiled) == 1  # a second would have dropped the first


async def test_a_flow_certified_meanwhile_is_the_one_read(supply: Served) -> None:
    await certified(supply)
    began, go_on = threading.Event(), threading.Event()

    class Slow(Counting):
        def compile(self, flow, schema=None, by="stage"):
            if not self.compiled:
                began.set()
                assert go_on.wait(10)
            return super().compile(flow, schema, by)

    served = replace(supply.flows, compiler=Slow())
    writing = asyncio.create_task(served.ahead.write())
    assert await asyncio.to_thread(began.wait, 10)
    other = changed(SUPPLY.flow, measures={})
    await certified(supply, other)
    go_on.set()
    await writing
    read = await served.read("supply-chain", "tedarik", JUNE["from"], JUNE["to"])
    assert read.stored.flow.digest == other.digest


# -- the server -----------------------------------------------------------------------------


KEYS = [{"key": "k-admin", "name": "admin", "permissions": ["all"]}]
ADMIN = {"X-API-Key": "k-admin"}


def until(true) -> None:
    end = time.monotonic() + 20
    while not true():
        assert time.monotonic() < end, "not in twenty seconds"
        time.sleep(0.02)


class Site:
    def __init__(self, folder: Path, monkeypatch) -> None:
        monkeypatch.setenv("TRUEJOIN_SECRET_KEY", Fernet.generate_key().decode())
        self.served = Served(
            folder, "tedarik", auth={"enabled": True, "api_keys": KEYS},
            settings_store={"path": str(folder / "settings.json")},
        )  # fmt: skip
        self.made = []

        def container():
            built = build_container(self.served.settings, gateway_factory=self.served.factory)
            self.made.append(built.flows)
            return built

        self.app = create_app(container_factory=container, env=RuntimeEnv())
        self.app.state.retire_after = 0


@pytest.fixture
async def site(tmp_path: Path, monkeypatch) -> Site:
    site = Site(tmp_path, monkeypatch)
    await certified(site.served)
    return site


def test_a_server_that_starts_writes_them(site: Site) -> None:
    with TestClient(site.app):
        until(lambda: len(site.made[0].statements) == 1)


def change(client: TestClient) -> None:
    path = "settings.flows.min_group"
    asked = {"changes": {path: 3}, "confirm": [path], "reset": []}
    answered = client.put("/api/v1/settings", headers=ADMIN, json=asked)
    assert answered.status_code == 200, answered.text


def test_a_setting_changed_has_them_written_anew(site: Site) -> None:
    with TestClient(site.app) as client:
        change(client)
        until(lambda: len(site.made[-1].statements) == 1)
        assert len(site.made) == 2


def test_a_generation_that_no_longer_serves_writes_no_more(site: Site, monkeypatch) -> None:
    async def forever(self) -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr("truejoin.application.flows.ahead.Ahead.write", forever)
    site.app.state.retire_after = 60  # it keeps its connections long after
    with TestClient(site.app) as client:
        first = site.app.state.generation.ahead
        assert not first.done()
        change(client)
        until(first.cancelled)
        last = site.app.state.generation.ahead
        assert last is not first and not last.done()
    assert last.cancelled()


def test_a_request_holds_the_writing_back_until_it_is_answered(site: Site, monkeypatch) -> None:
    seen = []
    with TestClient(site.app) as client:
        flows = site.made[0]
        until(lambda: len(flows.statements) == 1)
        fitting = type(flows).fitting

        async def noting(self, *args, **kwargs):
            seen.append(self.ahead._asking)
            return await fitting(self, *args, **kwargs)

        monkeypatch.setattr(type(flows), "fitting", noting)
        assert client.get("/api/v1/flows", headers=ADMIN).status_code == 200
        assert client.get("/api/v1/flows").status_code == 401  # nobody known holds nothing back
        assert seen == [1] and flows.ahead._asking == 0
