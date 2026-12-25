"""The console's settings no longer fit the configuration file.

They were changed while they fitted; then the file changed, and the process started
again. The server must not start on less than the console holds: what it used to do
was serve on the file's settings alone, masking off. The real composition, a real
encrypted store and a real file, over fake gateways. Every key and secret is made up.
"""

import copy
import logging
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
import yaml
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from tests.e2e.test_one_process import GatewayFactory, _approve
from truejoin.adapters.inbound.http import app as http_app
from truejoin.adapters.inbound.http.app import create_app
from truejoin.adapters.outbound.settings_store.encrypted_json import EncryptedJsonSettingsStore
from truejoin.application.settings import RuntimeEnv
from truejoin.application.settings_service import SettingsService
from truejoin.bootstrap import build_container, load_settings
from truejoin.domain.gateway.errors import ConfigurationError

ADMIN = {"X-API-Key": "sample-admin-key"}
READER = {"X-API-Key": "sample-reader-key"}
HASH_SECRET = "sample-hash-secret-0123456789-abcdefghij"
MODEL_KEY = "sample-model-key-0123456789"
DB_PASSWORD = "sample-database-password"
SECRETS = (HASH_SECRET, MODEL_KEY, DB_PASSWORD, *ADMIN.values(), *READER.values())
ON = {"settings.masking.enabled": True, "settings.masking.rules": {"email": "partial"}}
WARN, STOP = "settings.flows.checks.warn_share", "settings.flows.checks.stop_share"
RAW = "a@example.com"


@dataclass(frozen=True)
class Case:
    console: dict[str, Any]
    named: tuple[str, ...] = ()  # the settings the refusal has to name
    says: str = ""  # and what the validation said
    before: dict[str, Any] = field(default_factory=dict)  # the file while the console is used
    after: dict[str, Any] = field(default_factory=dict)  # the file at the restart
    repaired: dict[str, Any] = field(default_factory=dict)  # the file once it is corrected
    masked_as: str = "a***@example.com"


MISFITS = {
    "D1": Case(
        {**ON, WARN: 0.6, STOP: 0.9, "settings.flows.min_group": 20},
        named=(WARN,),
        says="0 < warn_share <= stop_share <= 1",
        after={"settings": {"flows": {"checks": {"stop_share": 0.5}}}},
        repaired={"settings": {"flows": {"checks": {"stop_share": 0.5, "warn_share": 0.2}}}},
    ),
    "D2": Case(
        {**ON, "settings.masking.rules": {"email": "hash"}, "settings.flows.min_group": 20},
        named=("settings.masking.enabled", "settings.masking.rules"),
        says="masking.hash_secret is not set",
        before={"settings": {"masking": {"hash_secret": HASH_SECRET}}},
        repaired={"settings": {"masking": {"rules": {"email": "last4"}}}},
        masked_as="***.com",
    ),
    "D3": Case(
        {**ON, "mcp.tools": ["list_sources", "search_terms"], "settings.flows.min_group": 20},
        named=("mcp.tools",),
        says="mcp.tools asks for search_terms",
        after={"olap": {"terms": "off"}},
        repaired={"olap": {"terms": "off"}, "mcp": {"tools": ["list_sources"]}},
    ),
}
FITS = {
    "D4": Case({**ON, WARN: 0.3, STOP: 0.6}),
    "D5": Case(
        {**ON, "settings.pagination.max_limit": 50},
        after={"settings": {"pagination": {"max_limit": 80}}},
    ),
}


def _laid(under: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(under.get(key), dict):
            _laid(under[key], value)
        else:
            under[key] = copy.deepcopy(value)
    return under


class Installation:
    """A configuration file, the console's store beside it, and servers started on them."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.key = Fernet.generate_key().decode()
        monkeypatch.setenv("TRUEJOIN_SECRET_KEY", self.key)
        _approve(tmp_path, {"users": {"email": "email"}})
        self.folder = tmp_path
        self.config = tmp_path / "truejoin.yaml"
        self.store = tmp_path / "settings.json"
        self.trail = tmp_path / "audit.jsonl"
        self.write({})

    def write(self, extra: dict[str, Any]) -> None:
        keys = [
            {"key": ADMIN["X-API-Key"], "name": "admin", "permissions": ["all"]},
            {"key": READER["X-API-Key"], "name": "reader", "permissions": ["read", "query"]},
        ]
        content = {
            "databases": [
                {
                    "name": "shop",
                    "type": "postgresql",
                    "database": "shop",
                    "username": "u",
                    "password": DB_PASSWORD,
                }
            ],
            "settings": {
                "catalog": {"storage_path": str(self.folder / "catalogs")},
                "settings_store": {"path": str(self.store)},
                "database_store": {"path": str(self.folder / "databases.json")},
                "flows": {"storage_path": str(self.folder / "flows")},
                "auth": {
                    "enabled": True,
                    "api_keys": keys,
                    "users": {"store": str(self.folder / "users.json")},
                },
                "audit": {"enabled": True, "file": str(self.trail)},
            },
            "olap": {"threads": 1, "memory_limit": "256MB"},
        }
        self.config.write_text(yaml.safe_dump(_laid(content, extra)), encoding="utf-8")

    def service(self) -> SettingsService:
        store = EncryptedJsonSettingsStore(self.store, self.key)
        return SettingsService(store, load_settings(str(self.config), environ={}))

    def change(self, values: dict[str, Any]) -> None:
        """What the console keeps after ``values`` are changed there."""
        service = self.service()
        _, kept = service.prepare(values, list(values), "admin", "development")
        service.commit(kept)

    def come_to(self, case: Case) -> None:
        """The console is used on the first file, and then the file is the second."""
        self.write(case.before)
        self.change({**case.console, "settings.llm.default.api_key": MODEL_KEY})
        self.write(case.after)

    def client(self) -> TestClient:
        factory = GatewayFactory()
        app = create_app(
            container_factory=lambda: build_container(
                load_settings(str(self.config)), gateway_factory=factory
            ),
            env=RuntimeEnv(),
        )
        app.state.retire_after = 0
        return TestClient(app)


@pytest.fixture
def installation(tmp_path, monkeypatch):
    monkeypatch.setattr(http_app, "CATALOG_POLL_SECONDS", 3600)
    return Installation(tmp_path, monkeypatch)


def _email(client: TestClient) -> str:
    """The first user's address as the table route and ``/olap`` give it: one answer."""
    row = client.get("/api/v1/shop/users", headers=READER).json()["items"][0]
    sql = {"sql": "SELECT id, email FROM shop.users ORDER BY id"}
    olap = client.post("/olap/query", json=sql, headers=READER).json()["rows"][0]
    assert row["email"] == olap["email"]
    return str(row["email"])


def _put(client: TestClient, changes: dict[str, Any]):
    body = {"changes": changes, "confirm": list(changes)}
    return client.put("/api/v1/settings", json=body, headers=ADMIN)


@pytest.mark.parametrize("name", MISFITS)
def test_the_server_does_not_start_on_less_than_the_console_holds(installation, name):
    case = MISFITS[name]
    installation.come_to(case)
    with pytest.raises(ConfigurationError) as refused, installation.client() as client:
        pytest.fail(f"it started, and gives {_email(client)}")
    said = str(refused.value)
    assert case.says in said
    assert all(path in said for path in case.named)
    assert str(refused.value).count("\n") == 0


@pytest.mark.parametrize("name", MISFITS)
def test_no_secret_is_in_the_refusal_the_log_or_the_trail(installation, name, caplog):
    installation.come_to(MISFITS[name])
    with caplog.at_level(logging.DEBUG), pytest.raises(ConfigurationError) as refused:
        with installation.client():
            pass
    error = refused.value
    # The traceback too: pydantic's own text quotes what it was given, a password included.
    everything = "".join(traceback.format_exception(error)) + str(error.details) + caplog.text
    trail = installation.trail.read_text() if installation.trail.exists() else ""
    assert "input_value" not in everything
    assert error.__cause__ is None and error.__context__ is None
    for secret in SECRETS:
        assert secret not in everything and secret not in trail


@pytest.mark.parametrize("name", MISFITS)
def test_it_starts_once_the_file_decides(installation, name):
    case = MISFITS[name]
    installation.come_to(case)
    kept = installation.store.read_bytes()
    installation.write(case.repaired)
    with installation.client() as client:
        assert _email(client) == case.masked_as
        rows = client.get("/api/v1/settings", headers=ADMIN).json()["settings"]
        shown = {row["path"]: (row["value"], row["source"]) for row in rows}
        assert shown["settings.flows.min_group"] == (20, "console")
        assert shown["settings.masking.enabled"] == (True, "console")
    assert installation.store.read_bytes() == kept  # nobody touched the store


@pytest.mark.parametrize("name", FITS)
def test_what_fits_is_served_as_before(installation, name):
    case = FITS[name]
    installation.come_to(case)
    with installation.client() as client:
        assert _email(client) == case.masked_as
        limit = client.get("/api/v1/shop/users?limit=60", headers=READER).status_code
        assert limit == 200
    served = build_container(load_settings(str(installation.config))).settings
    merged = installation.service().merged()
    assert served.model_dump_json() == merged.model_dump_json()
    assert served.file_paths == merged.file_paths


def test_the_masking_itself_is_on_in_the_console_before_the_restart(installation):
    """The start of the sequence: without it the refusals above would prove nothing."""
    with installation.client() as client:
        assert _email(client) == RAW
        assert _put(client, MISFITS["D1"].console).status_code == 200
        assert _email(client) == "a***@example.com"


class TestWhileRunning:
    """A rebuild that meets the misfit: the old generation goes on, with its settings."""

    @pytest.fixture
    def running(self, installation):
        installation.change({**ON, "settings.llm.default.api_key": MODEL_KEY})
        with installation.client() as client:
            assert _email(client) == "a***@example.com"
            yield client

    def _still_serves(self, client):
        assert _email(client) == "a***@example.com"
        assert client.get("/health").json()["databases"] == {"shop": "connected"}

    def test_the_file_changed_and_a_setting_is_changed(self, installation, running):
        assert _put(running, {WARN: 0.6, STOP: 0.9}).status_code == 200
        generation = running.app.state.generation
        kept = installation.service().stored()
        installation.write(MISFITS["D1"].after)
        refused = _put(running, {"settings.pagination.max_limit": 2})
        assert refused.status_code == 422
        assert WARN in refused.json()["detail"] and "stop_share" in refused.json()["detail"]
        assert not any(secret in refused.text for secret in SECRETS)
        assert running.app.state.generation is generation
        assert installation.service().stored() == kept
        self._still_serves(running)

    def test_the_store_changed_underneath_and_a_setting_is_changed(self, installation, running):
        installation.service().import_values({WARN: 0.6}, by="config import")
        generation = running.app.state.generation
        refused = _put(running, {"settings.pagination.max_limit": 2})
        assert refused.status_code == 422 and "warn_share <= stop_share" in refused.text
        assert running.app.state.generation is generation
        self._still_serves(running)
        # The console can mend it: the pair, in one save.
        assert _put(running, {WARN: 0.3, STOP: 0.6}).status_code == 200
        self._still_serves(running)

    def test_the_poller_meets_it(self, installation, running, caplog):
        def look() -> None:
            running.portal.call(http_app._follow_settings, running.app)

        look()  # what it has seen so far
        generation = running.app.state.generation
        installation.service().import_values({WARN: 0.6}, by="config import")
        with pytest.raises(ConfigurationError, match=WARN):
            look()
        assert running.app.state.generation is generation
        self._still_serves(running)
        look()  # the same store is not tried again
        installation.service().import_values({WARN: 0.3}, by="config import")
        look()
        assert running.app.state.generation is not generation
        self._still_serves(running)

    def test_a_database_added_keeps_the_generations_settings(self, installation, running):
        installation.service().import_values({WARN: 0.6}, by="config import")
        generation = running.app.state.generation
        added = {"name": "extra", "type": "postgresql", "database": "extra", "username": "u"}
        answer = running.post("/api/v1/databases", json=added, headers=ADMIN)
        assert answer.status_code == 201, answer.text
        assert running.app.state.generation is generation
        assert running.get("/api/v1/extra/users", headers=READER).status_code == 200
        assert _email(running) == "a***@example.com"
