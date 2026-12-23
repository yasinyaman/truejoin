"""Presets from files through the service, the commands and the routes, held to ``hand.yaml``."""

from __future__ import annotations

import shutil
import threading
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.flows.adapters.test_preset_files import HAND, TRIAL, trial, write
from tests.flows.support import FIXTURES, Served, load_world
from tests.flows.test_commands import Desk
from truejoin.adapters.inbound.http.app import olap_maskings
from truejoin.adapters.inbound.http.auth import AuthManager
from truejoin.adapters.inbound.http.routes.flows import create_flows_router
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.adapters.outbound.flows.preset_files import PresetFiles
from truejoin.application.settings import ApiKeyConfig, AuthConfig
from truejoin.domain.flows.flow import Flow, FlowError
from truejoin.domain.flows.rules import DEFAULTS

SUPPLY = load_world("tedarik").flows["supply-chain"]
WRITTEN = (FIXTURES / "tedarik/flows/supply-chain.yaml").read_text("utf-8")
DEFINITIONS = HAND["definitions"]
GIVEN = {name: case for name, case in DEFINITIONS.items() if "refused" not in case}
REFUSED = {name: case for name, case in DEFINITIONS.items() if "refused" in case}


def text_of(says: dict[str, Any]) -> str:
    return WRITTEN + (yaml.safe_dump(says, sort_keys=False) if says else "")


def with_files(served: Served, files: Any) -> Served:
    served.container = replace(served.container, flows=replace(served.flows, presets=files))
    return served


@pytest.fixture
def served(tmp_path: Path) -> Served:
    return with_files(Served(tmp_path, "tedarik", least=1), trial())


def resolved(served: Served, says: dict[str, Any]) -> Any:
    return served.flows.resolved(read_flow(text_of(says)))


# -- the ten definitions ---------------------------------------------------------------


def test_there_are_ten_definitions() -> None:
    assert (len(GIVEN), len(REFUSED)) == (6, 4)


@pytest.mark.parametrize("name", GIVEN)
def test_a_definition_gets_the_rules_and_the_sources_written_by_hand(served, name) -> None:
    found = resolved(served, GIVEN[name]["says"])
    assert asdict(found.flow.counted_by) == GIVEN[name]["rules"]
    assert dict(found.rules_from) == GIVEN[name]["source"]


@pytest.mark.parametrize("name", REFUSED)
async def test_a_definition_is_refused_for_the_reason_written_by_hand(served, name) -> None:
    with pytest.raises(FlowError) as refused:
        resolved(served, REFUSED[name]["says"])
    assert REFUSED[name]["refused"] in str(refused.value)
    assert served.factory.accounts == [] and served.flows.kept() == []


def test_a_name_there_is_none_of_is_refused_with_those_there_are(served) -> None:
    with pytest.raises(FlowError) as refused:
        resolved(served, {"preset": "yok"})
    for name in HAND["listing"]["usable"]:
        assert name in str(refused.value)


def digest(served: Served, what: Any) -> str:
    says = GIVEN[what]["says"] if isinstance(what, str) else what
    return resolved(served, says).flow.digest


def test_the_digest_is_of_the_rules_and_not_of_where_they_came_from(served) -> None:
    for one, other in HAND["digest"]["same"]:
        assert digest(served, one) == digest(served, other), (one, other)
    for one, other in HAND["digest"]["different"]:
        assert digest(served, one) != digest(served, other), (one, other)
    assert digest(served, HAND["digest"]["todays"]) == SUPPLY.digest == "395c3d32777d"


class Closed:
    """A source of presets nobody may ask."""

    def found(self) -> Any:
        raise AssertionError("the presets were read")


@pytest.mark.parametrize("name", HAND["names_that_are_no_names"])
def test_what_is_no_name_is_refused_as_one_before_anything_is_read(served, name) -> None:
    assert len(HAND["names_that_are_no_names"]) == 7
    with pytest.raises(FlowError, match="no preset's name"):
        read_flow(text_of({"preset": name}))
    # Nor by a definition that did not come from a file.
    closed = with_files(served, Closed())
    with pytest.raises(FlowError, match="no preset's name"):
        closed.flows.resolved(SUPPLY.model_copy(update={"preset": name}))


# -- what is kept ----------------------------------------------------------------------


@pytest.fixture
def firm(tmp_path: Path) -> Path:
    """A firm's folder of its own: ``acme`` on the package's ``production``."""
    folder = tmp_path / "presets"
    write(folder, "acme", title="Acme A.Ş.", extends="production", rules={"grace_days": 3})
    return folder


@pytest.fixture
def desk(tmp_path: Path, firm: Path) -> Desk:
    desk = Desk(tmp_path)
    with_files(desk.served, PresetFiles(firm))
    return desk


ACME = {"preset": "acme", "rules": {"entry": "first"}}
ACME_RULES = {**DEFAULTS, "backdated": "kept", "grace_days": 3}
ACME_SOURCES = {
    "entry": "definition", "backdated": "preset production", "days": "default",
    "due_day": "default", "grace_days": "preset acme", "shared": "default",
}  # fmt: skip


async def test_certifying_keeps_the_rules_and_where_each_came_from(tmp_path, firm) -> None:
    served = with_files(Served(tmp_path, "tedarik", least=1), PresetFiles(firm))
    done = await served.flows.certify(read_flow(text_of(ACME)), "tedarik", by="ayse")
    kept = served.flows.kept_as("supply-chain")
    assert kept == done.stored
    assert (kept.flow.preset, kept.flow.rules) == ("acme", ACME_RULES)
    assert kept.sources == ACME_SOURCES
    assert kept.flow.digest == read_flow(text_of({"rules": ACME_RULES})).digest
    # The same rules written out are the same flow: one file, and now each is the definition's.
    await served.flows.certify(read_flow(text_of({"rules": ACME_RULES})), "tedarik", by="ayse")
    (again,) = served.flows.kept()
    assert again.flow.digest == kept.flow.digest and again.flow.preset is None
    assert set(again.sources.values()) == {"definition"}


async def test_a_flow_with_no_rules_is_kept_as_it_was_and_every_rule_is_the_default(served) -> None:
    await served.flows.certify(SUPPLY, "tedarik", by="ayse")
    (file,) = served.folder.iterdir()
    assert "rules_from" not in yaml.safe_load(file.read_text())
    assert served.flows.kept_as("supply-chain").sources == dict.fromkeys(DEFAULTS, "default")


def test_a_definition_cannot_say_where_its_rules_came_from() -> None:
    with pytest.raises(FlowError, match="rules_from"):
        read_flow(text_of({"rules_from": ACME_SOURCES}))


def before(served: Served, says: dict[str, Any]) -> Flow:
    """Keep a flow as the version before this one did: no word of where its rules came from."""
    (file,) = served.folder.iterdir()
    content = yaml.safe_load(file.read_text())
    content.pop("rules_from")
    file.write_text(yaml.safe_dump(content, sort_keys=False, allow_unicode=True))
    return served.flows.kept_as("supply-chain").flow


async def test_a_flow_certified_before_sources_were_kept_is_read_and_says_so(served) -> None:
    await served.flows.certify(read_flow(text_of({"preset": "uretim"})), "tedarik", by="ayse")
    flow = before(served, {"preset": "uretim"})
    kept = served.flows.kept_as("supply-chain")
    assert flow.status == "certified" and flow.preset == "uretim"
    assert kept.sources == dict.fromkeys(DEFAULTS)  # not known, and not guessed


def test_the_kept_fixture_from_before_reads_as_all_defaults(tmp_path) -> None:
    (file,) = (FIXTURES / "kept").glob("*.yaml")
    shutil.copy(file, tmp_path)
    (kept,) = FileFlowStore(tmp_path).all()
    assert kept.flow.digest == "6d24e73086c0"
    assert kept.sources == dict.fromkeys(DEFAULTS, "default")


@pytest.mark.parametrize(
    "written",
    ["x", [], {"entry": "default"}, {**ACME_SOURCES, "entry": "SELECT 1"},
     {**ACME_SOURCES, "entry": "preset ../x"}, {**ACME_SOURCES, "entry": 3},
     {**ACME_SOURCES, "more": "default"}],
)  # fmt: skip
async def test_sources_somebody_spoiled_are_not_known_and_the_flow_is_served(
    tmp_path, firm, written
) -> None:
    served = with_files(Served(tmp_path, "tedarik", least=1), PresetFiles(firm))
    await served.flows.certify(read_flow(text_of(ACME)), "tedarik", by="ayse")
    (file,) = served.folder.iterdir()
    file.write_text(yaml.safe_dump({**yaml.safe_load(file.read_text()), "rules_from": written}))
    kept = served.flows.kept_as("supply-chain")
    assert kept.sources == dict.fromkeys(DEFAULTS) and kept.flow.rules == ACME_RULES


# -- a preset that changes -------------------------------------------------------------


def test_a_preset_edited_on_disk_changes_no_certified_flow_and_the_next_check_says_so(
    desk: Desk, firm: Path
) -> None:
    desk.file.write_text(text_of(ACME), encoding="utf-8")
    assert desk.on("certify", "--by", "ayse").exit_code == 0
    (file,) = desk.served.folder.iterdir()
    kept, shown = file.read_bytes(), desk.run("show", "supply-chain").output
    assert "certified with" not in desk.on("check").output

    # The same process, the same service: the file is edited between two checks.
    write(firm, "acme", extends="production", rules={"grace_days": 9, "shared": "equal"})
    said = desk.on("check").output
    assert "grace_days 9 (certified with 3)" in said and "shared equal" in said
    assert file.read_bytes() == kept
    assert desk.run("show", "supply-chain").output == shown

    (firm / "acme.yaml").unlink()
    gone = desk.on("check")
    assert gone.exit_code == 1 and "no preset called 'acme'" in gone.output
    assert file.read_bytes() == kept
    assert desk.run("show", "supply-chain").output == shown

    write(firm, "acme", extends="production", rules={"entry": "latest"})
    bad = desk.on("check")
    assert bad.exit_code == 1 and "'acme' cannot be used" in bad.output
    assert desk.run("show", "supply-chain").output == shown


async def test_reading_a_kept_flow_reads_no_preset(tmp_path, firm) -> None:
    served = with_files(Served(tmp_path, "tedarik", least=1), PresetFiles(firm))
    await served.flows.certify(read_flow(text_of(ACME)), "tedarik", by="ayse")
    served = with_files(served, Closed())
    window = served.world.expected["windows"]["june"]
    from tests.flows.support import moments_of

    moments = moments_of(window)
    await served.flows.read("supply-chain", "tedarik", moments["from"], moments["to"])
    await served.flows.look("supply-chain", "tedarik")
    assert len(await served.flows.fitting("tedarik")) == 1
    # Nor does a definition that names none.
    await served.flows.check(SUPPLY, "tedarik")


async def test_the_folder_is_read_beside_the_loop(tmp_path, firm) -> None:
    files, threads = PresetFiles(firm), []

    class Watched:
        def found(self) -> Any:
            threads.append(threading.current_thread())
            return files.found()

    served = with_files(Served(tmp_path, "tedarik", least=1), Watched())
    flow = read_flow(text_of(ACME))
    await served.flows.check(flow, "tedarik")
    await served.flows.certify(flow, "tedarik", by="ayse")
    assert len(threads) == 2 and threading.current_thread() not in threads


# -- the commands ----------------------------------------------------------------------


def test_show_and_check_print_each_rule_with_its_source(desk: Desk) -> None:
    desk.file.write_text(text_of(ACME), encoding="utf-8")
    checked = desk.on("check").output
    desk.on("certify", "--by", "ayse")
    shown = desk.run("show", "supply-chain").output
    for said in (checked, shown):
        assert "preset acme" in said
        for name, source in ACME_SOURCES.items():
            assert f"{name}: {ACME_RULES[name]} ({source})" in said, said
    # It is still the file it can be certified from again.
    flow = read_flow(shown)
    assert flow.status == "certified" and flow.rules == ACME_RULES


def test_a_flow_with_no_rules_shows_the_defaults_and_says_so(desk: Desk) -> None:
    checked = desk.on("check").output
    desk.on("certify", "--by", "ayse")
    shown = desk.run("show", "supply-chain").output
    for said in (checked, shown):
        for name, value in DEFAULTS.items():
            assert f"{name}: {value} (default)" in said
    assert "rules" not in yaml.safe_load(shown)


def test_show_of_a_flow_from_before_says_the_sources_were_not_kept(desk: Desk) -> None:
    desk.file.write_text(text_of(ACME), encoding="utf-8")
    desk.on("certify", "--by", "ayse")
    before(desk.served, ACME)
    shown = desk.run("show", "supply-chain")
    assert shown.exit_code == 0 and read_flow(shown.output).rules == ACME_RULES
    assert "grace_days: 3 (not kept)" in shown.output and "(default)" not in shown.output


def test_presets_lists_what_can_be_used_and_what_cannot(tmp_path) -> None:
    desk = Desk(tmp_path)
    with_files(desk.served, trial())
    said = desk.run("presets")
    assert said.exit_code == 0, said.output
    for name, one in HAND["listing"]["usable"].items():
        assert f"{name}  " in said.output
        if len(one["chain"]) > 1:
            assert " > ".join(one["chain"]) in said.output
    # d4: what the chain of three ends with.
    ends = "entry: last, backdated: kept, days: calendar, due_day: start, grace_days: 3"
    assert ends in said.output
    for file, word in HAND["listing"]["refused"].items():
        (line,) = [one for one in said.output.splitlines() if file in one]
        assert word in line
    assert "5 presets can be used, 9 files cannot" in said.output
    assert "gizli" not in said.output and "Acme A.Ş." in said.output


def test_presets_prints_no_control_character_of_a_file(tmp_path) -> None:
    folder = tmp_path / "presets"
    write(folder, "acme", title="A\x1b[31mred\nline")
    (folder / "\x1b[2J.yaml").write_text("preset: x")
    (folder / "a\udcff.yaml").write_text("preset: x")  # a name that is no text at all
    desk = Desk(tmp_path)
    with_files(desk.served, PresetFiles(folder))
    said = desk.run("presets")
    assert said.exit_code == 0, said.output
    assert "\x1b" not in said.output and "4 presets can be used, 2 files cannot" in said.output


def test_presets_of_an_installation_with_no_folder_are_the_packages(tmp_path) -> None:
    said = Desk(tmp_path).run("presets")  # as the product is wired
    assert said.exit_code == 0, said.output
    assert all(name in said.output for name in ("production", "retail", "services"))
    assert "3 presets can be used, 0 files cannot" in said.output


# -- the routes ------------------------------------------------------------------------


async def test_the_route_gives_each_rule_with_its_source(tmp_path, firm) -> None:
    served = with_files(Served(tmp_path, "tedarik", least=1), PresetFiles(firm))
    app = FastAPI()
    keys = [ApiKeyConfig(key="k", name="reader", permissions=["read"])]
    app.include_router(
        create_flows_router(
            served.container,
            AuthManager(AuthConfig(enabled=True, api_keys=keys)),
            "production",
            olap_maskings(served.container),
        )
    )

    def told() -> dict[str, Any]:
        with TestClient(app) as client:
            answer = client.get("/flows/supply-chain", headers={"X-API-Key": "k"})
        assert answer.status_code == 200, answer.text
        assert str(tmp_path) not in answer.text
        return dict(answer.json()["counted_by"])

    await served.flows.certify(SUPPLY, "tedarik", by="ayse")
    plain = {name: {"value": value, "from": "default"} for name, value in DEFAULTS.items()}
    assert told() == {"preset": None, "rules": plain}
    await served.flows.certify(read_flow(text_of(ACME)), "tedarik", by="ayse")
    assert told() == {
        "preset": "acme",
        "rules": {n: {"value": v, "from": ACME_SOURCES[n]} for n, v in ACME_RULES.items()},
    }
    before(served, ACME)
    assert told() == {
        "preset": "acme",
        "rules": {name: {"value": value, "from": None} for name, value in ACME_RULES.items()},
    }


def test_the_trials_files_are_as_they_were_committed() -> None:
    assert sorted(p.name for p in (TRIAL / "packaged").iterdir()) == [
        "hizmet.yaml", "perakende.yaml", "uretim.yaml",
    ]  # fmt: skip
