"""Presets and check thresholds on the single app and the commands beside it.

The commands build a container of their own from the same configuration, as another process
does: the folders and the console's settings are all the two share.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from click.testing import CliRunner, Result
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from tests.e2e.test_flows import ADMIN, READER, Installation
from tests.flows.support import FIXTURES
from truejoin.adapters.inbound.cli import flows as cli
from truejoin.adapters.inbound.cli.main import main
from truejoin.adapters.inbound.http.app import runtime_of
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.bootstrap import build_container

WRITTEN = (FIXTURES / "tedarik/flows/supply-chain.yaml").read_text("utf-8")
#: By hand: the defaults, production's (last, kept, 2), acme's (3), the definition's (first).
RULES = {
    "entry": "first", "backdated": "kept", "days": "elapsed", "due_day": "start",
    "grace_days": 3, "shared": "by_line",
}  # fmt: skip
SOURCES = {
    "entry": "definition", "backdated": "preset production", "days": "default",
    "due_day": "default", "grace_days": "preset acme", "shared": "default",
}  # fmt: skip


def command(here: Installation, *args: str) -> Result:
    """One command, as another process: a container of its own from the same settings."""
    settings, factory = here.served.settings, here.served.factory
    made = {"container_factory": lambda path: build_container(settings, gateway_factory=factory)}
    return CliRunner().invoke(cli.flow, list(args), obj=made)


def definition(folder: Path, **said: Any) -> str:
    file = folder / "definition.yaml"
    file.write_text(WRITTEN + yaml.safe_dump(said), encoding="utf-8")
    return str(file)


def test_a_firms_preset_on_a_packaged_one_is_served_with_its_sources(tmp_path) -> None:
    firm = tmp_path / "presets"
    firm.mkdir()
    (firm / "acme.yaml").write_text(
        "preset: acme\ntitle: Acme\nextends: production\nrules:\n  grace_days: 3\n"
    )
    here = Installation(tmp_path, presets=firm)
    file = definition(tmp_path, preset="acme", rules={"entry": "first"})
    done = command(here, "certify", "-d", "tedarik", "-f", file, "--by", "ayse")
    assert done.exit_code == 0, done.output

    with TestClient(here.app()) as client:
        told = client.get("/api/v1/flows/supply-chain", headers=READER).json()
    assert told["counted_by"]["preset"] == "acme"
    assert {n: r["value"] for n, r in told["counted_by"]["rules"].items()} == RULES
    assert {n: r["from"] for n, r in told["counted_by"]["rules"].items()} == SOURCES
    assert told["digest"] == read_flow(WRITTEN + yaml.safe_dump({"rules": RULES})).digest

    shown = command(here, "show", "supply-chain").output
    assert "preset acme" in shown
    for name, source in SOURCES.items():
        assert f"{name}: {RULES[name]} ({source})" in shown
    (kept,) = [yaml.safe_load(f.read_text()) for f in here.served.folder.iterdir()]
    assert (kept["flow"]["rules"], kept["rules_from"]) == (RULES, SOURCES)
    assert "acme" in command(here, "presets").output
    # Neither the answer nor the trail says where on the server a preset stands, or its text.
    assert str(firm) not in str(told) + here.served.trail.read_text()


CHECKS = ("settings.flows.checks.warn_share", "settings.flows.checks.stop_share")


def test_the_thresholds_change_while_the_server_runs(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("TRUEJOIN_SECRET_KEY", Fernet.generate_key().decode())
    here = Installation(
        tmp_path, least=None, settings_store={"path": str(tmp_path / "settings.json")}
    )
    file = str(FIXTURES / "tedarik/flows/supply-chain.yaml")
    app = here.app()

    def approved() -> tuple[str, int]:
        said = command(here, "check", "-d", "tedarik", "-f", file)
        (line,) = [one for one in said.output.splitlines() if "order_holds [approved]" in one]
        return line.split()[0], said.exit_code

    with TestClient(app) as client:

        def change(confirm: tuple[str, ...], **pair: float) -> Any:
            changes = {f"settings.flows.checks.{name}": value for name, value in pair.items()}
            return client.put(
                "/api/v1/settings",
                json={"changes": changes, "confirm": list(confirm)},
                headers=ADMIN,
            )

        rows = {
            r["path"]: r for r in client.get("/api/v1/settings", headers=ADMIN).json()["settings"]
        }
        assert [(rows[p]["value"], rows[p]["dangerous"], rows[p]["locked"]) for p in CHECKS] == [
            (0.2, True, ""), (0.5, True, ""),
        ]  # fmt: skip
        assert rows["settings.flows.presets_path"]["locked"] == "bootstrap"
        assert approved() == ("info", 0)
        unsure = change((), warn_share=0.1)
        assert unsure.status_code == 422 and "confirm" in unsure.text
        assert change(CHECKS, warn_share=0.1).status_code == 200
        assert approved() == ("WARN", 0)
        assert change(CHECKS, warn_share=0.1, stop_share=0.125).status_code == 200
        assert approved() == ("STOP", 1)
        # The server's own service is the new one as well, with no restart.
        running = runtime_of(app).container.settings.settings.flows.checks
        assert (running.warn_share, running.stop_share) == (0.1, 0.125)

        # As a pair: one of the two alone may make the other wrong.
        for wrong in (
            {"warn_share": 0.2},
            {"stop_share": 0.05},
            {"warn_share": 0},
            {"stop_share": 2},
        ):
            refused = change(CHECKS, **wrong)
            assert refused.status_code == 422 and "warn_share <= stop_share" in refused.text
        # A share is a number: true is no 1.
        for path in CHECKS:
            refused = change(CHECKS, **{path.rsplit(".", 1)[1]: True})
            assert refused.status_code == 422 and path in refused.text, refused.text
            assert "not true or false" in refused.text
        assert approved() == ("STOP", 1)
        assert change(CHECKS, warn_share=0.3, stop_share=0.6).status_code == 200
        assert approved() == ("info", 0)


@pytest.mark.parametrize(("pair", "code"), [((0.6, 0.5), 1), ((0.3, 0.6), 0)])
def test_config_validate_holds_the_pair_in_a_file(tmp_path, pair, code) -> None:
    file = tmp_path / "database.yaml"
    checks = {"warn_share": pair[0], "stop_share": pair[1]}
    file.write_text(yaml.safe_dump({"settings": {"flows": {"checks": checks}}}))
    said = CliRunner().invoke(main, ["config", "validate", "-c", str(file)])
    assert said.exit_code == code, said.output
    assert ("warn_share <= stop_share" in said.output) == bool(code)


@pytest.mark.parametrize("name", ["warn_share", "stop_share"])
def test_config_validate_refuses_a_share_that_is_true(tmp_path, name) -> None:
    file = tmp_path / "database.yaml"
    checks = {"warn_share": 0.2, "stop_share": 1, name: True}
    file.write_text(yaml.safe_dump({"settings": {"flows": {"checks": checks}}}))
    said = CliRunner().invoke(main, ["config", "validate", "-c", str(file)])
    assert said.exit_code == 1, said.output
    assert f"settings.flows.checks.{name}" in said.output and "not true or false" in said.output
