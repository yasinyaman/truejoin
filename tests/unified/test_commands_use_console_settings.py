"""A command runs on the settings the server would run on: the file's with the console's over them.

Masking turned on from the console held for the server and not for ``serve --transport
stdio`` or ``pilot``: they read the file's settings after the container was built.
"""

import ast
import json
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import pytest
import yaml
from click.testing import CliRunner, Result

from tests.e2e.test_one_process import GatewayFactory
from tests.e2e.test_settings_misfit import MODEL_KEY, ON, RAW, SECRETS, Installation
from tests.unified.test_settings_misfit_commands import COMMANDS, _run
from truejoin.adapters.inbound import cli as cli_package
from truejoin.adapters.inbound.cli import main as cli
from truejoin.application.settings import MASK
from truejoin.application.settings_service import value_at

ROOT = Path(__file__).resolve().parents[2]
SQL = "SELECT id, email FROM shop.users ORDER BY id"
ACTS_AS_READER = {"mcp": {"stdio_api_key_name": "reader"}}

#: The command as a process of its own, on a fake database.
PROCESS = """
import sys
from tests.e2e.test_one_process import GatewayFactory
from truejoin.adapters.inbound.cli import main as cli
real = cli.build_container
cli.build_container = lambda settings: real(settings, gateway_factory=GatewayFactory())
cli.main(["serve", "--transport", "stdio", "-c", sys.argv[1]])
"""


@pytest.fixture
def installation(tmp_path, monkeypatch):
    monkeypatch.setenv("CONFIG_PATH", "unset")  # serve overwrites it: put back after the test
    return Installation(tmp_path, monkeypatch)


@pytest.fixture
def containers(monkeypatch):
    """Commands run on a fake database; every container they build is kept here."""
    built = []
    real = cli.build_container

    def build(settings):
        built.append(real(settings, gateway_factory=GatewayFactory()))
        return built[-1]

    monkeypatch.setattr(cli, "build_container", build)
    # serve sets up the process's logging: here that would outlive the test.
    monkeypatch.setattr(
        "truejoin.observability.warp_logging.setup_logging", lambda *args, **kwargs: None
    )
    monkeypatch.setattr("uvicorn.run", lambda *args, **kwargs: None)
    return built


def _over_stdio(config: Path, *calls: tuple[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Start the command, speak MCP on its stdin and stdout, and give each call's result."""
    process = subprocess.Popen(
        [sys.executable, "-c", PROCESS, str(config)],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    end = threading.Timer(120, process.kill)
    end.start()
    assert process.stdin is not None and process.stdout is not None

    def say(message: dict[str, Any]) -> None:
        process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        process.stdin.flush()

    def ask(number: int, method: str, params: dict[str, Any]) -> dict[str, Any]:
        say({"id": number, "method": method, "params": params})
        for line in process.stdout:
            answer = json.loads(line)
            if answer.get("id") == number:
                return answer["result"]
        raise AssertionError("the server ended without an answer")

    try:
        hello = {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "0"},
        }
        ask(0, "initialize", hello)
        say({"method": "notifications/initialized"})
        return [ask(n, method, params) for n, (method, params) in enumerate(calls, 1)]
    finally:
        process.stdin.close()
        process.wait(timeout=30)
        process.stdout.close()
        end.cancel()


class TestStdio:
    """The real server in a process of its own, spoken to over its stdin and stdout."""

    def _query(self) -> tuple[str, dict[str, Any]]:
        return "tools/call", {"name": "query_data", "arguments": {"sql": SQL}}

    def test_the_consoles_masking_and_tools_hold(self, installation):
        installation.write(ACTS_AS_READER)
        installation.change({**ON, "mcp.tools": ["list_sources", "query_data"]})
        listed, answer = _over_stdio(installation.config, ("tools/list", {}), self._query())
        rows = json.loads(answer["content"][0]["text"])["rows"]
        assert rows[0] == {"id": 1, "email": "a***@example.com"}
        assert sorted(t["name"] for t in listed["tools"]) == ["list_sources", "query_data"]

    def test_the_consoles_terms_hold(self, installation):
        installation.write(ACTS_AS_READER)
        installation.change({"olap.terms": "off"})
        listed, answer = _over_stdio(installation.config, ("tools/list", {}), self._query())
        assert "answer_question" not in {t["name"] for t in listed["tools"]}
        assert json.loads(answer["content"][0]["text"])["rows"][0]["email"] == RAW  # no masking

    def test_the_production_rules_are_applied_to_what_it_runs_on(
        self, installation, containers, monkeypatch
    ):
        installation.write({**ACTS_AS_READER, "settings": {"auth": {"public_paths": ["/health"]}}})
        installation.change({"settings.enable_raw_query": True})
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("CORS_ORIGINS", "https://a.example")
        result = _run(installation, COMMANDS["serve stdio"])
        assert result.exit_code == 1 and "enable_raw_query is true" in result.output


class TestPilot:
    def test_the_consoles_masking_holds(self, installation, containers):
        installation.change(ON)
        result = _run(installation, "pilot compare how-many -c CONFIG --as reader")
        assert result.exit_code == 0, result.output
        assert "columns masked" in result.output and "nothing masked" not in result.output

    def test_the_consoles_terms_hold(self, installation, containers):
        installation.change({"olap.terms": "off"})
        result = _run(installation, COMMANDS["pilot compare"])
        assert result.exit_code == 1 and "olap.terms is off" in result.output


#: Changed in the console, one of each kind a command reads.
HELD = {
    **ON,
    "settings.masking.exempt_roles": ["dpo"],
    "settings.analysis.share_samples_with_cloud_llm": True,
    "settings.analysis.mask_pii_samples": False,
    "settings.llm.default.provider": "anthropic",
    "settings.llm.default.model": "made-up-model",
    "settings.llm.default.api_key": MODEL_KEY,
    "settings.i18n.default_language": "tr",
    "settings.flows.min_group": 20,
    "settings.flows.checks.warn_share": 0.3,
    "settings.flows.checks.stop_share": 0.6,
    "mcp.tools": ["list_sources"],
}
#: They read the file on purpose, or only what a file can say: held by TestTheFilesSettings.
NO_CONTAINER = {"serve", "config validate", "config show"} | {
    name for name in COMMANDS if name.startswith("users ")
}


@pytest.mark.parametrize("command", sorted(set(COMMANDS) - NO_CONTAINER))
def test_what_a_command_is_built_on_is_the_merged_settings(installation, containers, command):
    installation.write(ACTS_AS_READER)
    installation.change(HELD)
    _run(installation, COMMANDS[command])  # what becomes of it is not the question here
    assert containers, "the command built no container"
    for container in containers:
        for path, value in HELD.items():
            assert value_at(container.settings, path) == value, path


async def test_where_an_analysis_sends_samples_is_the_consoles(installation, containers):
    installation.change(HELD)
    container = cli.container_factory(str(installation.config))
    async with container.open_analysis("shop") as analysis:
        assert analysis._may_share_samples() is True
        assert analysis.config.settings.analysis.mask_pii_samples is False
        assert analysis.config.settings.llm.resolve("reasoning").model == "made-up-model"


class TestTheFilesSettings:
    """Who may read the configuration file on its own, held by the source.

    A command that needs a setting takes ``container.settings``. Loading the file is one
    function's work, and each caller of it is here with why.
    """

    LOADERS = {
        "load": {
            "_built": "straight into the container",
            "_servable": "gives the merged settings",
            "validate": "says what is wrong with the file; the rules see the merged ones",
            "show": "says so when only the file can be read",
            "_service": "the users' store and rules are in `settings.auth`, file only",
        },
        "load_settings": {"load": "the one place"},
        "build_container": {"_built": "the one place"},
    }

    def _calls(self) -> dict[str, set[str]]:
        found: dict[str, set[str]] = {name: set() for name in self.LOADERS}
        for path in Path(cli_package.__file__).parent.glob("*.py"):
            for function in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
                    for node in ast.walk(function):
                        # Any mention, not only a call: a name handed on is a way around too.
                        if isinstance(node, ast.Name) and node.id in found:
                            found[node.id].add(function.name)
                        # `bootstrap.load_settings`; an attribute called `load` is anyone's.
                        elif isinstance(node, ast.Attribute) and node.attr in found:
                            if node.attr != "load":
                                found[node.attr].add(function.name)
        return found

    def test_who_loads_the_file(self):
        assert self._calls() == {name: set(who) for name, who in self.LOADERS.items()}


class TestShow:
    def _show(self, installation) -> Result:
        result = _run(installation, COMMANDS["config show"])
        assert result.exit_code == 0, result.output
        assert not any(secret in result.output for secret in SECRETS)
        return result

    def test_what_the_server_runs_with_and_where_it_comes_from(self, installation):
        installation.write({"settings": {"pagination": {"max_limit": 80}}})
        installation.change({**ON, "settings.llm.default.api_key": MODEL_KEY})
        output = self._show(installation).output
        shown = yaml.safe_load(output)
        assert shown["settings"]["masking"]["enabled"] is True
        assert shown["settings"]["llm"]["default"]["api_key"] == MASK
        said = [line for line in output.splitlines() if line.startswith("#")]
        [console] = [line for line in said if line.startswith("# From the console: ")]
        [file] = [line for line in said if line.startswith("# From the file")]
        assert "settings.masking.enabled" in console and "settings.llm.default.api_key" in console
        assert "settings.pagination.max_limit" in file and "masking" not in file

    def test_what_the_file_locks_is_the_files(self, installation):
        installation.change({"settings.pagination.max_limit": 50})
        installation.write({"settings": {"pagination": {"max_limit": 80}}})
        output = self._show(installation).output
        assert yaml.safe_load(output)["settings"]["pagination"]["max_limit"] == 80
        assert "# From the console: nothing" in output

    @pytest.mark.parametrize("key", ["", "not-a-key"])
    def test_without_the_key_it_is_the_files_and_says_so(self, installation, monkeypatch, key):
        installation.change(ON)
        monkeypatch.setenv("TRUEJOIN_SECRET_KEY", key)
        output = self._show(installation).output
        assert yaml.safe_load(output)["settings"]["masking"]["enabled"] is False
        assert "the console's settings are not included" in output

    def test_with_no_store_it_says_nothing_more(self, installation):
        config = yaml.safe_load(installation.config.read_text())
        del config["settings"]["settings_store"]
        installation.config.write_text(yaml.safe_dump(config))
        assert not [x for x in self._show(installation).output.splitlines() if x.startswith("#")]


class TestValidate:
    PRODUCTION = "config validate --production -c CONFIG"

    @pytest.fixture(autouse=True)
    def _origins(self, monkeypatch, installation):
        monkeypatch.setenv("CORS_ORIGINS", "https://a.example")
        installation.write({"settings": {"auth": {"public_paths": ["/health"]}}})

    def test_the_production_rules_see_the_consoles_settings(self, installation):
        assert _run(installation, self.PRODUCTION).exit_code == 0
        installation.change({"settings.enable_raw_query": True})
        refused = _run(installation, self.PRODUCTION)
        assert refused.exit_code == 1 and "enable_raw_query is true" in refused.output
        assert _run(installation, COMMANDS["config validate"]).exit_code == 0  # not production

    def test_an_assistant_turned_on_in_the_console_is_looked_at(self, installation, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "")
        installation.change(
            {
                "olap.assistant.enabled": True,
                "settings.analysis.share_samples_with_cloud_llm": True,
            }
        )
        noted = _run(installation, COMMANDS["config validate"])
        assert noted.exit_code == 0 and "no model can be built" in noted.output


@pytest.mark.parametrize("command", ["config validate", "flow list", "users list", "serve"])
def test_a_file_that_does_not_validate_never_shows_what_it_holds(installation, command):
    kept = "made-up-hash-secret-that-must-not-be-printed"
    masking = {"enabled": "perhaps", "hash_secret": kept, "rules": kept}
    installation.write({"settings": {"masking": masking}})
    result = CliRunner().invoke(
        cli.main,
        [w.replace("CONFIG", str(installation.config)) for w in COMMANDS[command].split()],
    )
    assert result.exit_code == 1
    assert "settings.masking.enabled: " in result.output
    assert "settings.masking.rules: " in result.output
    assert kept not in result.output and "input_value" not in result.output
    assert len(result.output.splitlines()) == 1
