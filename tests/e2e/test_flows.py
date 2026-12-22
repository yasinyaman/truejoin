"""A flow certified by command, then listed and read by route, on the single app.

The command and the server are two containers of one configuration, as they are two
processes of one installation: the folder of kept flows is all they share. The database is
the supply world on DuckDB; the lifespan, the authentication, the audit trail and the OLAP
side are the real ones.
"""

from __future__ import annotations

from typing import Any

import pytest
from click.testing import CliRunner
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from tests.flows.support import FIXTURES, Served, WorldsFactory, load_world
from truejoin.adapters.inbound.cli import flows as cli
from truejoin.adapters.inbound.http.app import create_app, runtime_of
from truejoin.application.settings import RuntimeEnv, Settings
from truejoin.bootstrap import build_container

SUPPLY = load_world("tedarik")
JUNE = SUPPLY.expected["windows"]["june"]
READER, RULED = {"X-API-Key": "reader-key"}, {"X-API-Key": "ruled-key"}
ADMIN = {"X-API-Key": "admin-key"}
AUTH = {
    "enabled": True,
    "api_keys": [
        {"key": "reader-key", "name": "reader", "permissions": ["read"]},
        {"key": "admin-key", "name": "admin", "permissions": ["all"]},
        {
            "key": "ruled-key",
            "name": "ruled",
            "permissions": ["read", "query"],
            "row_filters": {"purchase_order": [{"column": "state", "value": "done"}]},
        },
    ],
}


class Installation:
    def __init__(self, tmp_path: Any, least: int | None = 3, **core: Any) -> None:
        self.served = Served(tmp_path, "tedarik", least=least, auth=AUTH, **core)

    def app(self) -> Any:
        settings, factory = self.served.settings, self.served.factory
        return create_app(
            container_factory=lambda: build_container(settings, gateway_factory=factory),
            env=RuntimeEnv(),
        )

    def certify(self) -> None:
        file = str(FIXTURES / "tedarik" / "flows" / "supply-chain.yaml")
        done = CliRunner().invoke(
            cli.flow,
            ["certify", "-d", "tedarik", "-f", file, "--by", "ayse"],
            obj={"container_factory": lambda path: self.served.container},
        )
        assert done.exit_code == 0, done.output


@pytest.fixture
def here(tmp_path) -> Installation:
    return Installation(tmp_path)


def test_certified_by_command_then_listed_and_read_by_route(here: Installation) -> None:
    app = here.app()
    with TestClient(app) as client:
        assert client.get("/api/v1/flows", headers=READER).json()["flows"] == []
        here.certify()  # while the server runs: it is found at the next request
        (listed,) = client.get("/api/v1/flows", headers=READER).json()["flows"]
        assert (listed["name"], listed["fit"]) == ("supply-chain", "exact")
        looked = client.get("/api/v1/flows/supply-chain", headers=READER).json()
        assert looked["positions"]["delivered"] == [1200, 0]
        path = "/api/v1/flows/supply-chain/metrics"
        said = client.get(path, params=JUNE, headers=READER)
        assert said.status_code == 200, said.text
        figures = said.json()
        assert figures["counted"] == {"value": 11}
        assert figures["stock"]["requested"] == {"value": None, "below": 3}
        refused = client.get(path, params=JUNE, headers=RULED)
        assert refused.status_code == 403
        assert client.get(path, params=JUNE).status_code == 401
        assert client.get(path, params=JUNE, headers={"X-API-Key": "nope"}).status_code == 401

        # Answered where the rows are: the analytics store holds no table.
        assert tables_held(runtime_of(app).fusion) == 0

    reads = [e for e in here.served.events() if e["action"] == "read"]
    # The one held to row rules is refused, and recorded; nobody at all is only refused.
    assert [(e["actor"], e["status"]) for e in reads] == [("reader", 200)] * 4 + [("ruled", 403)]
    # A key that is none is the authentication's to record, on this route as on any other.
    (sign_in,) = [e for e in here.served.events() if e["event"] == "sign_in"]
    assert (sign_in["outcome"], sign_in["method"]) == ("refused", "key")
    # The first list held none: an event all the same, that names none.
    assert [e.get("flow", "") for e in reads] == ["", *["supply-chain"] * 4]
    assert reads[-1]["request_id"] and "SELECT" not in here.served.trail.read_text()


def tables_held(fusion: Any) -> int:
    rows = fusion.store.execute("SELECT COUNT(*) AS n FROM duckdb_tables()")
    return int(rows.rows[0][0])


def test_a_table_called_flows_does_not_take_the_route(tmp_path) -> None:
    from tests.e2e.test_one_process import _settings
    from tests.fusion.fakes import FakeGateway

    class Factory(WorldsFactory):
        def __init__(self) -> None:
            pass

        def create(self, config: Any) -> Any:
            return FakeGateway({"flows": [{"id": 1, "name": "a row"}]}, name="shop")

    settings: Settings = _settings(
        tmp_path, settings={"flows": {"storage_path": str(tmp_path / "kept")}}
    )
    app = create_app(
        container_factory=lambda: build_container(settings, gateway_factory=Factory()),
        env=RuntimeEnv(),
    )
    with TestClient(app) as client:
        assert client.get("/api/v1/flows").json() == {"database": "shop", "flows": []}
        assert client.get("/api/v1/shop/flows").json()["items"][0]["name"] == "a row"


def test_no_database_can_be_added_as_flows(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("TRUEJOIN_SECRET_KEY", Fernet.generate_key().decode())
    here = Installation(tmp_path, database_store={"path": str(tmp_path / "databases.json")})
    body = {
        "name": "flows",
        "type": "postgresql",
        "database": "tedarik",
        "username": "u",
        "password": "p",
    }
    with TestClient(here.app()) as client:
        refused = client.post("/api/v1/databases", json=body, headers=ADMIN)
        assert refused.status_code == 422 and "flows" in refused.text, refused.text


def test_the_least_group_changes_while_the_server_runs(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("TRUEJOIN_SECRET_KEY", Fernet.generate_key().decode())
    store = {"path": str(tmp_path / "settings.json")}
    here = Installation(tmp_path, least=None, settings_store=store)
    here.certify()
    with TestClient(here.app()) as client:
        rows = client.get("/api/v1/settings", headers=ADMIN).json()
        assert "settings.flows.min_group" in str(rows)
        path = "/api/v1/flows/supply-chain/metrics"
        before = client.get(path, params=JUNE, headers=READER).json()
        assert before["stock"]["requested"]["value"] is None
        change = {"changes": {"settings.flows.min_group": 1}}
        unsure = client.put("/api/v1/settings", json=change, headers=ADMIN)
        assert unsure.status_code == 422 and "confirm" in unsure.text
        done = client.put(
            "/api/v1/settings",
            json={**change, "confirm": ["settings.flows.min_group"]},
            headers=ADMIN,
        )
        assert done.status_code == 200, done.text
        after = client.get(path, params=JUNE, headers=READER).json()
        assert after["stock"]["requested"] == {"value": 2}
