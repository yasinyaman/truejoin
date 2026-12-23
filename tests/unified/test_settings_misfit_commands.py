"""Every command that loads the configuration says a misfit in one line and exits 1."""

from collections.abc import Iterator

import click
import pytest
from click.testing import CliRunner, Result
from cryptography.fernet import Fernet

from tests.e2e.test_settings_misfit import FITS, MISFITS, SECRETS, WARN, Installation
from truejoin.adapters.inbound.cli import main as cli

#: ``CONFIG`` is the configuration file and ``ANY`` a file that exists.
COMMANDS = {
    "serve": "serve -c CONFIG",
    "serve stdio": "serve --transport stdio -c CONFIG",
    "config validate": "config validate -c CONFIG",
    "config show": "config show -c CONFIG",
    "config import": "config import -c CONFIG",
    "catalog analyze": "catalog -c CONFIG analyze -d shop",
    "catalog review": "catalog -c CONFIG review -d shop",
    "catalog approve": "catalog -c CONFIG approve -d shop",
    "catalog export": "catalog -c CONFIG export -d shop -o OUT",
    "catalog import": "catalog -c CONFIG import -d shop ANY",
    "catalog list": "catalog -c CONFIG list",
    "catalog info": "catalog -c CONFIG info -d shop",
    "catalog enrich-openapi": "catalog -c CONFIG enrich-openapi -d shop -i ANY -o OUT",
    "catalog pipeline": "catalog -c CONFIG pipeline -d shop",
    "catalog suggest": "catalog -c CONFIG suggest -d shop",
    "catalog certify": "catalog -c CONFIG certify -d shop -e a.b",
    "flow check": "flow -c CONFIG check -d shop -f ANY",
    "flow certify": "flow -c CONFIG certify -d shop -f ANY --by someone",
    "flow list": "flow -c CONFIG list",
    "flow show": "flow -c CONFIG show some",
    "flow presets": "flow -c CONFIG presets",
    "profile check": "profile -c CONFIG check -d shop -f ANY",
    "profile certify": "profile -c CONFIG certify -d shop -f ANY --by someone",
    "profile list": "profile -c CONFIG list",
    "profile show": "profile -c CONFIG show some",
    "profile forget": "profile -c CONFIG forget some",
    "dashboard auto": "dashboard -c CONFIG auto -d shop",
    "dashboard status": "dashboard -c CONFIG status -d shop -f ANY",
    "dashboard publish": "dashboard -c CONFIG publish -d shop -f ANY",
    "dashboard unpublish": "dashboard -c CONFIG unpublish -d shop -f ANY",
    "users list": "users list -c CONFIG",
    "users add": "users add someone --password made-up-password-1 -c CONFIG",
    "users passwd": "users passwd someone --password made-up-password-1 -c CONFIG",
    "users disable": "users disable someone -c CONFIG",
    "users enable": "users enable someone -c CONFIG",
    "pilot run": "pilot run QUESTIONS -c CONFIG --as admin",
    "pilot compare": "pilot compare how-many -c CONFIG --as admin",
}


@pytest.fixture
def installation(tmp_path, monkeypatch):
    # serve overwrites these: put back after the test.
    for name, value in (("CONFIG_PATH", "unset"), ("API_HOST", "127.0.0.1"), ("API_PORT", "8000")):
        monkeypatch.setenv(name, value)

    def served(*args, **kwargs):
        raise AssertionError("the server was started")

    monkeypatch.setattr("uvicorn.run", served)
    return Installation(tmp_path, monkeypatch)


def _run(installation: Installation, command: str, config: object = None) -> Result:
    other = installation.folder / "any.yaml"
    other.write_text("name: some\n", encoding="utf-8")
    asked = installation.folder / "questions.yaml"
    asked.write_text(
        "questions:\n  - {id: q1, question: how many users, expected_sql: SELECT 1}\n",
        encoding="utf-8",
    )
    put = {
        "CONFIG": str(config or installation.config),
        "ANY": str(other),
        "QUESTIONS": str(asked),
        "OUT": str(installation.folder / "out"),
    }
    return CliRunner().invoke(cli.main, [put.get(word, word) for word in command.split()])


def _says_it_in_one_line(result: Result) -> None:
    assert result.exit_code == 1, result.output
    assert isinstance(result.exception, SystemExit), result.exception
    assert len(result.output.splitlines()) == 1, result.output
    assert not any(secret in result.output for secret in SECRETS)


def _leaves(command: click.Command, name: str = "") -> Iterator[str]:
    if isinstance(command, click.Group):
        for word, inner in command.commands.items():
            yield from _leaves(inner, f"{name} {word}".strip())
    else:
        yield name


def test_every_command_of_the_tree_is_asked():
    # The converter reads a specification, never the configuration.
    tree = {name for name in _leaves(cli.main) if not name.startswith("mcp ")}
    assert tree == set(COMMANDS) - {"serve stdio"}


@pytest.mark.parametrize("command", COMMANDS)
def test_a_command_says_the_misfit(installation, command):
    installation.come_to(MISFITS["D1"])
    result = _run(installation, COMMANDS[command])
    _says_it_in_one_line(result)
    assert WARN in result.output and "0 < warn_share <= stop_share" in result.output


@pytest.mark.parametrize("command", ["config validate", "serve", "flow list", "users list"])
@pytest.mark.parametrize("name", MISFITS)
def test_each_misfit_is_named(installation, name, command):
    installation.come_to(MISFITS[name])
    result = _run(installation, COMMANDS[command])
    _says_it_in_one_line(result)
    assert all(path in result.output for path in MISFITS[name].named)
    assert MISFITS[name].says in result.output


@pytest.mark.parametrize("command", ["config validate", "flow list", "users list", "config show"])
@pytest.mark.parametrize("name", FITS)
def test_what_fits_passes(installation, name, command):
    installation.come_to(FITS[name])
    result = _run(installation, COMMANDS[command])
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize("name", MISFITS)
def test_validate_passes_once_the_file_decides(installation, name):
    installation.come_to(MISFITS[name])
    installation.write(MISFITS[name].repaired)
    result = _run(installation, COMMANDS["config validate"])
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize("command", ["config validate", "serve", "flow list"])
def test_a_store_written_with_another_key_is_said(installation, monkeypatch, command):
    installation.come_to(FITS["D4"])
    monkeypatch.setenv("TRUEJOIN_SECRET_KEY", Fernet.generate_key().decode())
    result = _run(installation, COMMANDS[command])
    _says_it_in_one_line(result)
    assert "does not decrypt with this key" in result.output


@pytest.mark.parametrize("command", ["users list", "config show"])
@pytest.mark.parametrize("key", ["", Fernet.generate_key().decode()], ids=["none", "another"])
def test_what_needs_no_key_still_needs_none(installation, monkeypatch, command, key):
    """They read the file and never the store: a missing key stopped neither before."""
    installation.come_to(MISFITS["D1"])
    monkeypatch.setenv("TRUEJOIN_SECRET_KEY", key)
    result = _run(installation, COMMANDS[command])
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize("command", COMMANDS)
def test_a_secret_file_that_is_not_there_is_said_in_one_line(installation, command):
    text = installation.config.read_text()
    config = installation.folder / "missing.yaml"
    config.write_text(text.replace("sample-database-password", "${file:/no/such/secret}"))
    result = _run(installation, COMMANDS[command], config)
    _says_it_in_one_line(result)
    assert "/no/such/secret" in result.output and str(config) in result.output
