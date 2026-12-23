"""What a file somebody wrote may not do: preset files, definitions and kept flows.

Every file here is made up in a temporary folder. The findings and what was decided of each
(P1 to P7) are in ``docs/plans/flows/spike/preset-files/THRESHOLDS.md``.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

from tests.flows.adapters.test_preset_files import ROOT, reasons, write
from tests.flows.support import FIXTURES, Served, load_world
from tests.flows.test_commands import Desk
from truejoin.adapters.outbound.flows import preset_files
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.adapters.outbound.flows.preset_files import PresetFiles
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.application.flows import service
from truejoin.application.flows.service import FlowMisfitError
from truejoin.application.flows.statements import Statements
from truejoin.domain.dashboards.fingerprint import Fingerprint
from truejoin.domain.flows.flow import Flow, FlowError
from truejoin.domain.flows.presets import Preset, Presets, RefusedFile
from truejoin.domain.flows.rules import DEFAULTS, RulesError, said_rules, shown
from truejoin.ports.flow_sql import FlowSqlError
from truejoin.ports.flow_store import FlowStoreError

WRITTEN = (FIXTURES / "tedarik/flows/supply-chain.yaml").read_text("utf-8")
SUPPLY = load_world("tedarik").flows["supply-chain"]
PACKAGED = {"production", "retail", "services"}
#: More digits than Python writes out (4300), in a form YAML reads without counting them.
LONG = "0x" + "f" * 5000
CAP = 64 * 1024


def bomb(levels: int) -> str:
    """A few hundred bytes of merge keys, each level eight times the work of the last."""
    lines = ["a0: &a0 {k0: 0, k1: 1, k2: 2, k3: 3, k4: 4, k5: 5, k6: 6, k7: 7, k8: 8, k9: 9}"]
    for i in range(1, levels):
        lines.append(f"a{i}: &a{i} {{<<: [{', '.join([f'*a{i - 1}'] * 8)}], x{i}: {i}}}")
    return "\n".join([*lines, "preset: bad", "rules: {grace_days: 1}"]) + "\n"


@pytest.fixture
def firm(tmp_path: Path) -> Path:
    """A firm's folder with one good preset, which every bad file has to leave usable."""
    folder = tmp_path / "presets"
    write(folder, "acme", extends="production", rules={"grace_days": 3})
    return folder


@pytest.fixture
def desk(tmp_path: Path, firm: Path) -> Desk:
    desk = Desk(tmp_path)
    wired(desk.served, PresetFiles(firm))
    return desk


def wired(served: Served, files: Any) -> Served:
    served.container = replace(served.container, flows=replace(served.flows, presets=files))
    return served


def why(firm: Path, name: str = "bad") -> str:
    """Why ``name`` is refused; the rest has to be there."""
    found = PresetFiles(firm).found()
    assert set(found.usable) == PACKAGED | {"acme"}
    assert set(reasons(found)) == {f"firm/{name}.yaml"}
    return reasons(found)[f"firm/{name}.yaml"]


# -- P1: whatever a file brings about is that file's refusal ---------------------------


@pytest.mark.parametrize(
    "text",
    [
        f"preset: bad\nrules: {{grace_days: {LONG}}}",
        f"preset: {LONG}",
        f"preset: bad\nextends: {LONG}",
        f"preset: bad\n? {LONG}\n: 1",  # a key this long has to be written so
        f"preset: bad\nrules:\n  ? {LONG}\n  : 1",
        f"preset: bad\nrules: {{grace_days: -{LONG}}}",
    ],
    ids=["rules", "preset", "extends", "key", "setting", "negative"],
)
def test_a_very_long_number_is_its_files_refusal(firm: Path, desk: Desk, text: str) -> None:
    (firm / "bad.yaml").write_text(text)
    assert "a number of more than 60 digits" in why(firm)
    listed = desk.run("presets")
    assert listed.exit_code == 0 and "firm/bad.yaml" in listed.output, listed.output
    desk.file.write_text(f"{WRITTEN}preset: retail\n", encoding="utf-8")
    assert desk.on("check").exit_code == 0


def test_what_nobody_foresaw_is_its_files_refusal_too(firm: Path, monkeypatch) -> None:
    write(firm, "bad")
    real = preset_files.preset_in

    def failing(written: Any, name: str, origin: Any) -> Preset:
        if name == "bad":
            raise RecursionError("with the text of the file")
        return real(written, name, origin)

    monkeypatch.setattr(preset_files, "preset_in", failing)
    assert why(firm) == "cannot be read (RecursionError)"


@pytest.mark.parametrize("sign", [1, -1])
def test_any_number_can_be_shown(sign: int) -> None:
    assert shown(sign * (10**60 - 1)) == str(sign * (10**60 - 1))[:60] + ("…" if sign < 0 else "")
    for number in (10**60, 16**5000, 1 << 1_000_000):
        assert shown(sign * number) == "a number of more than 60 digits"
        with pytest.raises(RulesError, match="more than 60 digits"):
            said_rules({"grace_days": sign * number})
    assert (shown(True), shown(3)) == ("True", "3")


# -- P2: size, aliases and merge keys --------------------------------------------------


@pytest.mark.parametrize("levels", [4, 6])
def test_nested_merge_keys_are_refused_before_they_are_worked_out(firm: Path, levels: int) -> None:
    (firm / "bad.yaml").write_text(bomb(levels))
    assert "alias" in why(firm)


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("preset: &a bad\ntitle: *a", "alias"),
        ("preset: bad\nrules: {<<: {grace_days: 3}}", "merge key"),
        ("<<: {title: x}\npreset: bad", "merge key"),
    ],
)
def test_a_preset_uses_no_alias_and_no_merge_key(firm: Path, text: str, said: str) -> None:
    (firm / "bad.yaml").write_text(text)
    assert said in why(firm)


def test_a_file_is_read_to_64_kb_and_no_further(firm: Path) -> None:
    head = "preset: bad\n#"
    (firm / "bad.yaml").write_text(head + "x" * (CAP - len(head)))
    assert "bad" in PresetFiles(firm).found().usable
    with open(firm / "bad.yaml", "a") as file:
        file.write("x")
    assert "larger than 64 kB" in why(firm)
    with open(firm / "bad.yaml", "r+b") as file:
        file.truncate(20 * 1024 * 1024)
    assert "larger than 64 kB" in why(firm)


def test_the_packages_own_files_are_held_to_the_same(tmp_path: Path) -> None:
    write(tmp_path, "good")
    (tmp_path / "large.yaml").write_text("preset: large\n#" + "x" * CAP)
    (tmp_path / "twice.yaml").write_text("preset: twice\npreset: twice")
    found = PresetFiles(None, package=tmp_path).found()
    assert set(found.usable) == {"good"}
    assert "larger than 64 kB" in reasons(found)["package/large.yaml"]
    assert "'preset' twice" in reasons(found)["package/twice.yaml"]


# -- P3: links -------------------------------------------------------------------------


def test_every_link_that_does_not_end_in_the_folder_gets_one_sentence(
    firm: Path, tmp_path: Path
) -> None:
    outside = write(tmp_path / "outside", "there", title="hush")
    links = {
        "there": outside,
        "gone": tmp_path / "outside" / "gone.yaml",
        "nowhere": tmp_path / "no" / "such" / "folder.yaml",
        "folder": outside.parent,
        "relative": Path("..") / "outside" / "there.yaml",
        "loop": firm / "loop.yaml",
        "inside": Path("missing.yaml"),
        "itself": firm,
        "onward": Path("there.yaml"),
    }
    for name, target in links.items():
        (firm / f"{name}.yaml").symlink_to(target)
    found = PresetFiles(firm).found()
    told = reasons(found)
    assert set(told) == {f"firm/{name}.yaml" for name in links}
    assert len(set(told.values())) == 1, told
    assert str(tmp_path) not in str(told) and "hush" not in str(told)
    assert set(found.usable) == PACKAGED | {"acme"}


@pytest.mark.parametrize("kind", ["folder", "file", "link"])
def test_a_link_that_passes_outside_does_not_tell_what_is_there(
    firm: Path, tmp_path: Path, kind: str
) -> None:
    # It comes back into the folder: refused or followed, the same whether "there" is there.
    there = tmp_path / "there"
    (tmp_path / "far" / "away").mkdir(parents=True)
    if kind == "folder":
        there.mkdir()
    elif kind == "file":
        there.write_text("")
    else:
        there.symlink_to(tmp_path / "far" / "away")
    for name in ("there", "gone"):
        write(firm / "real", name)
        (firm / f"{name}.yaml").symlink_to(f"../{name}/../{firm.name}/real/{name}.yaml")
    found = PresetFiles(firm).found()
    assert ("there" in found.usable) == ("gone" in found.usable)


def test_a_link_that_ends_in_the_folder_is_followed_however_it_is_written(
    firm: Path, tmp_path: Path
) -> None:
    write(firm / "real", "one", title="One")
    (tmp_path / "named").symlink_to(firm)
    folder = tmp_path / "named"  # as the operator wrote it
    for target in ("real/one.yaml", firm / "real/one.yaml", folder / "real/one.yaml",
                   f"../{firm.name}/real/one.yaml", "./real/../real/one.yaml"):  # fmt: skip
        (firm / "one.yaml").unlink(missing_ok=True)
        (firm / "one.yaml").symlink_to(target)
        assert PresetFiles(folder).found().usable["one"].title == "One", target


SECRET = "what-is-outside"


@pytest.fixture
def swapped(firm: Path, tmp_path: Path) -> Path:
    """What stands outside, under the name of a file that is inside."""
    write(firm, "swap", title="inside")
    return write(tmp_path / "outside", "swap", title=SECRET)


@pytest.mark.parametrize("what", ["file", "folder"])
def test_what_becomes_a_link_as_it_is_opened_is_not_followed(
    firm: Path, tmp_path: Path, swapped: Path, monkeypatch, what: str
) -> None:
    write(firm / "real", "swap", title="inside")
    if what == "folder":  # a link that stays inside, through a folder that is swapped
        (firm / "swap.yaml").unlink()
        (firm / "swap.yaml").symlink_to("real/swap.yaml")
    done = []

    def swap(path: object) -> None:
        if done or not str(path).endswith(("swap.yaml", "real")):
            return
        done.append(path)
        if what == "file":
            (firm / "swap.yaml").unlink()
            (firm / "swap.yaml").symlink_to(swapped)
        else:
            (firm / "real").rename(tmp_path / "away")
            (firm / "real").symlink_to(swapped.parent)

    real_open, real_read = os.open, Path.read_text

    def opening(path: Any, *a: Any, **k: Any) -> int:
        swap(path)
        return real_open(path, *a, **k)

    def reading(self: Path, *a: Any, **k: Any) -> str:
        swap(self)
        return real_read(self, *a, **k)

    monkeypatch.setattr(os, "open", opening)
    monkeypatch.setattr(Path, "read_text", reading)
    found = PresetFiles(firm).found()
    assert done and SECRET not in str(found)
    assert "swap" not in found.usable and "acme" in found.usable


#: Puts a link to argv[1] and a plain file in the place of argv[2], in turn, until stopped.
SWAPPING = """
import os, sys
outside, place = sys.argv[1:]
inside, made = open(place).read(), place + ".next"
first = True
while True:
    os.symlink(outside, made)
    os.replace(made, place)
    with open(made, "w") as file:
        file.write(inside)
    os.replace(made, place)
    if first:
        print("swapping", flush=True)
        first = False
"""


def test_a_file_swapped_for_a_link_while_it_is_listed_never_gives_what_is_outside(
    firm: Path, tmp_path: Path, swapped: Path
) -> None:
    package = tmp_path / "package"
    write(package, "production")
    files = PresetFiles(firm, package=package)
    # A process of its own: a thread takes turns with the listing, and seldom comes between.
    command = [sys.executable, "-c", SWAPPING, str(swapped), str(firm / "swap.yaml")]
    with subprocess.Popen(command, stdout=subprocess.PIPE) as other:
        try:
            assert other.stdout is not None and other.stdout.readline() == b"swapping\n"
            for _ in range(2000):
                found = files.found()
                assert SECRET not in str(found)
                assert "acme" in found.usable
            assert other.poll() is None  # it was at it all along
        finally:
            other.kill()


@pytest.mark.skipif(not Path("/proc/self/fd").is_dir(), reason="no /proc to count in")
def test_no_file_is_left_open(firm: Path, tmp_path: Path) -> None:
    (firm / "folder.yaml").mkdir()
    os.mkfifo(firm / "pipe.yaml")
    (firm / "large.yaml").write_text("x" * (CAP + 1))
    (firm / "gone.yaml").symlink_to("real/gone.yaml")
    (firm / "far.yaml").symlink_to("real/deep/far.yaml")
    write(firm / "real" / "deep", "far")
    files = PresetFiles(firm)
    assert "far" in files.found().usable
    before = len(os.listdir("/proc/self/fd"))
    for _ in range(20):
        assert len(files.found().refused) == 4
    assert len(os.listdir("/proc/self/fd")) <= before


# -- P4: a key written twice -----------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("preset: bad\nrules:\n  grace_days: 3\n  grace_days: 200", "'grace_days'"),
        ("preset: bad\ntitle: a\n'title': b", "'title'"),
        ("preset: bad\nrules: {1: a, 0x1: b}", "1"),
    ],
)
def test_a_preset_that_writes_a_key_twice_is_refused(firm: Path, text: str, key: str) -> None:
    (firm / "bad.yaml").write_text(text)
    assert f"writes the key {key} twice" in why(firm)


def test_a_key_of_a_preset_is_quoted_no_longer_than_any_value(firm: Path) -> None:
    long = "k" * 500
    (firm / "bad.yaml").write_text(f"preset: bad\n{long}: 1\n{long}: 2")
    said = why(firm)
    assert "twice" in said and len(said) < 120


def test_a_definition_that_writes_a_key_twice_is_refused_by_the_key(desk: Desk) -> None:
    twice = f"{WRITTEN}rules:\n  grace_days: 3\n  grace_days: 200\n"
    with pytest.raises(FlowError, match=r"flow: writes the key 'grace_days' twice"):
        read_flow(twice)
    desk.file.write_text(twice, encoding="utf-8")
    said = desk.on("check")
    assert said.exit_code == 1 and "'grace_days' twice" in said.output
    assert isinstance(said.exception, SystemExit)


def test_a_definition_may_use_aliases_and_merge_keys_as_before() -> None:
    text = (
        f"{WRITTEN}rules: {{<<: {{grace_days: 3, entry: last}}, grace_days: 4}}\n"
        "drill: {requested: &one {profile: a}, approved: *one}\n"
    )
    flow = read_flow(text)
    assert flow.rules == {"entry": "last", "grace_days": 4}
    assert flow.drill["approved"].profile == "a"


def test_a_mapping_merged_before_it_is_read_is_not_taken_for_twice_written() -> None:
    from truejoin.adapters.outbound.flows.yaml_text import read_no_key_twice

    text = (
        "a: &a {x: 0}\n"
        "deep: {er: {b: &b {<<: *a, x: 1}}}\n"
        "c: {<<: *b, y: 2}\n"
        "d: {<<: *a, <<: *b}\n"
        "=: 1\n"
    )
    assert read_no_key_twice(text) == yaml.safe_load(text)


def test_every_preset_and_definition_of_the_repository_reads_as_plain_yaml_does() -> None:
    from truejoin.adapters.outbound.flows.yaml_text import read_no_key_twice, read_plain

    places = (
        "tests/flows/fixtures",
        "docker/smoke/flows",
        "scripts/demo",
        "docs/plans/flows/spike",
    )
    texts = [f.read_text("utf-8") for place in places for f in (ROOT / place).rglob("*.yaml")]
    definitions = [text for text in texts if "truejoin-flow/" in text]
    assert len(definitions) >= 9
    for text in definitions:
        assert read_no_key_twice(text) == yaml.safe_load(text)
    folders = ("truejoin/adapters/outbound/flows/presets", "docs/plans/flows/spike/presets/firm",
               "docs/plans/flows/spike/presets/packaged",
               "docs/plans/flows/spike/tuning/presets")  # fmt: skip
    presets = [f.read_text("utf-8") for folder in folders for f in (ROOT / folder).glob("*.yaml")]
    assert len(presets) == 20
    for text in presets:
        try:
            today = yaml.safe_load(text)
        except yaml.YAMLError:
            with pytest.raises(yaml.YAMLError):
                read_plain(text)
        else:
            assert read_plain(text) == today


# -- P5: the package's folder unread ---------------------------------------------------


def unread(tmp_path: Path) -> Path:
    file = tmp_path / "no-folder"
    file.write_text("")
    return file


def test_no_preset_resolves_while_the_packages_folder_is_unread(firm: Path, tmp_path: Path) -> None:
    write(firm, "production", rules={"grace_days": 99})
    found = PresetFiles(firm, package=unread(tmp_path)).found()
    assert found.usable == {}
    told = reasons(found)
    assert set(told) == {"package/", "firm/acme.yaml", "firm/production.yaml"}
    assert all("cannot be read (Not a directory)" in said for said in told.values()), told
    for name in ("production", "acme", "retail"):
        assert "folder cannot be read" in found.why_not(name)
    assert str(tmp_path) not in str(told)


def test_a_package_that_is_not_there_at_all_is_a_folder_unread(firm: Path, monkeypatch) -> None:
    def gone(name: str) -> Any:  # what an import says of a folder it may not list
        raise ModuleNotFoundError(f"No module named {name!r}")

    monkeypatch.setattr(preset_files.resources, "files", gone)
    found = PresetFiles(firm).found()
    assert found.usable == {} and "ModuleNotFoundError" in reasons(found)["package/"]


def test_the_firms_folder_unread_takes_none_of_the_packages_down() -> None:
    packaged = Preset("retail", "package", {"days": "calendar"})
    found = Presets.gathered([packaged], [RefusedFile("firm", "", "the folder cannot be read")])
    assert set(found.usable) == {"retail"}


def test_the_commands_say_why_no_preset_resolves(desk: Desk, firm: Path, tmp_path: Path) -> None:
    wired(desk.served, PresetFiles(firm, package=unread(tmp_path)))
    listed = desk.run("presets")
    assert listed.exit_code == 0 and "0 presets can be used" in listed.output
    assert "package/: the folder cannot be read (Not a directory)" in listed.output
    for name in ("acme", "retail"):
        desk.file.write_text(f"{WRITTEN}preset: {name}\n", encoding="utf-8")
        for command in ("check", "certify"):
            said = desk.on(command)
            assert said.exit_code == 1 and "folder cannot be read" in said.output, said.output
    assert desk.served.flows.kept() == []


# -- P6: a definition that says every rule itself ---------------------------------------


def test_what_show_prints_is_certified_again_though_its_preset_is_gone(
    desk: Desk, firm: Path
) -> None:
    desk.file.write_text(f"{WRITTEN}preset: acme\n", encoding="utf-8")
    assert desk.on("certify", "--by", "ayse").exit_code == 0
    first = desk.served.flows.kept_as("supply-chain")
    assert set(first.sources.values()) == {"preset acme", "preset production", "default"}
    desk.file.write_text(desk.run("show", "supply-chain").output, encoding="utf-8")
    assert "note  its preset" not in desk.on("check").output

    (firm / "acme.yaml").unlink()
    for command in ("check", "certify"):
        said = desk.on(command)
        assert said.exit_code == 0, said.output
        assert "there is no preset called 'acme' here" in said.output
        assert "says every rule itself" in said.output
        assert "write its rules" not in said.output  # it has
    again = desk.served.flows.kept_as("supply-chain")
    assert again.flow.digest == first.flow.digest and again.flow.preset == "acme"
    assert again.sources == dict.fromkeys(DEFAULTS, "definition")

    # One that cannot be used is told with its reason.
    write(firm, "acme", rules={"entry": "latest"})
    said = desk.on("check")
    assert said.exit_code == 0 and "'acme' cannot be used: rules.entry" in said.output


@pytest.mark.parametrize("left_out", DEFAULTS)
def test_a_definition_that_leaves_one_rule_to_a_missing_preset_is_refused(
    tmp_path: Path, left_out: str
) -> None:
    served = wired(Served(tmp_path, "tedarik", least=1), PresetFiles(None))
    said = {name: value for name, value in DEFAULTS.items() if name != left_out}
    for rules in (said, {}):
        flow = read_flow(WRITTEN + yaml.safe_dump({"preset": "acme", "rules": rules}))
        with pytest.raises(FlowError, match="no preset called 'acme' here.*write its rules"):
            served.flows.resolved(flow)


# -- P7: two definitions whose short digests are one -----------------------------------


@pytest.fixture
def one_digest(monkeypatch) -> tuple[Flow, Flow]:
    """Two definitions, while every definition has the same twelve characters."""
    monkeypatch.setattr(Flow, "digest", property(lambda flow: "0" * 12))
    raw = yaml.safe_load(WRITTEN)
    other = Flow.model_validate({**raw, "name": "other", "measures": {}})
    assert SUPPLY.digest == other.digest and SUPPLY.definition != other.definition
    return SUPPLY, other


async def test_a_definition_is_never_judged_by_the_statements_of_another(one_digest) -> None:
    statements = Statements(SqlglotFlowCompiler())
    one, other = one_digest
    first, second = await statements.of(one), await statements.of(other)
    assert ("amount", "amount") in first.queries and ("amount", "amount") not in second.queries
    assert await statements.of(one) is first and len(statements) == 2
    statements.keep_only([other])
    assert len(statements) == 1 and await statements.of(other) is second


async def test_a_kept_file_never_takes_the_place_of_another_definitions(
    tmp_path: Path, one_digest
) -> None:
    served = Served(tmp_path, "tedarik", least=1)
    one, other = one_digest
    await served.flows.certify(one, "tedarik", by="ayse")
    (file,) = served.folder.iterdir()
    before = file.read_bytes()
    with pytest.raises(FlowStoreError) as refused:
        await served.flows.certify(other, "tedarik", by="ayse")
    assert "supply-chain" in str(refused.value) and "not replaced" in str(refused.value)
    assert [path.read_bytes() for path in served.folder.iterdir()] == [before]
    assert [kept.flow.name for kept in served.flows.kept()] == ["supply-chain"]


def test_the_same_definition_still_takes_the_place_of_a_file_changed_or_broken(
    tmp_path: Path,
) -> None:
    store, now = FileFlowStore(tmp_path), datetime(2026, 12, 23, tzinfo=UTC)
    flow, mark = SUPPLY.certify(by="ayse", at=now), Fingerprint("a", "b")
    kept = store.save(flow, mark, now)
    file = tmp_path / f"{kept.name}.yaml"
    content = yaml.safe_load(file.read_text("utf-8"))
    content["flow"]["measures"] = {}
    for spoiled in (yaml.safe_dump(content), "{not: [a flow", ""):
        file.write_text(spoiled)
        store.save(flow, mark, now)
        assert store.get(kept.name).flow == flow


# -- small ones ------------------------------------------------------------------------


@pytest.mark.parametrize("days", ["1) OR (1=1", 366, True, 2.0])
def test_no_rule_reaches_the_sql_unchecked(days: Any) -> None:
    unchecked = SUPPLY.model_copy(update={"rules": {"grace_days": days}})
    with pytest.raises(FlowSqlError, match=r"rules\.grace_days"):
        SqlglotFlowCompiler().compile(unchecked)


def test_check_prints_a_flows_name_with_nothing_a_terminal_acts_on(desk: Desk) -> None:
    raw = yaml.safe_load(WRITTEN)
    desk.file.write_text(yaml.safe_dump({**raw, "name": "a\x1b[2Jb\nNothing stops it"}))
    said = desk.on("check")
    assert said.exit_code == 0, said.output
    assert "\x1b" not in said.output and "\nNothing stops it," not in said.output
    assert r"'a\x1b[2Jb\nNothing stops it', draft, on tedarik" in said.output


# -- a system that cannot open a file step by step --------------------------------------

BOTH = pytest.mark.parametrize("opener", ["_open_below", "_open_plainly"])


def read_by(opener: str, firm: Path | None) -> Presets:
    return PresetFiles(firm, opener=getattr(preset_files, opener)).found()


def test_the_careful_opener_is_chosen_where_the_system_has_what_it_needs() -> None:
    assert preset_files._opener_of(os) is preset_files._open_below
    assert PresetFiles(None)._opener is preset_files._open_below
    has: dict[str, Any] = {
        "O_NOFOLLOW": 1, "O_DIRECTORY": 2, "O_NONBLOCK": 4,
        "open": os.open, "supports_dir_fd": {os.open},
    }  # fmt: skip
    assert preset_files._opener_of(SimpleNamespace(**has)) is preset_files._open_below
    for flag in ("O_NOFOLLOW", "O_DIRECTORY", "O_NONBLOCK"):
        without = SimpleNamespace(**{name: one for name, one in has.items() if name != flag})
        assert preset_files._opener_of(without) is preset_files._open_plainly
    nowhere = SimpleNamespace(**{**has, "supports_dir_fd": set()})
    assert preset_files._opener_of(nowhere) is preset_files._open_plainly


@BOTH
def test_the_plain_opener_opens_what_the_careful_one_does(
    firm: Path, tmp_path: Path, opener: str
) -> None:
    write(firm / "real" / "deep", "far", title="Uzak\r\nyer")
    (firm / "far.yaml").symlink_to("real/deep/far.yaml")
    (firm / "real" / "onward").symlink_to("deep")
    (firm / "again.yaml").symlink_to("real/onward/again.yaml")
    write(firm / "real" / "deep", "again")
    found = read_by(opener, firm)
    assert found == PresetFiles(firm).found() and found.refused == ()
    assert set(found.usable) == PACKAGED | {"acme", "far", "again"}
    assert set(read_by(opener, None).usable) == PACKAGED


def test_every_refusal_that_is_no_matter_of_a_swap_is_the_same_by_both(
    firm: Path, tmp_path: Path
) -> None:
    outside = write(tmp_path / "outside", "out", title=SECRET)
    texts = {
        "large": "x" * (CAP + 1), "alias": "preset: &a alias\ntitle: *a", "slow": bomb(8),
        "twice": "preset: twice\npreset: twice", "long": f"preset: {LONG}", "bytes": "\0",
    }  # fmt: skip
    links = {"out": outside, "gone": tmp_path / "gone", "loop": "loop.yaml", "inside": "no.yaml",
             "through": "acme.yaml/x.yaml", "tofolder": "folder.yaml"}  # fmt: skip
    for name, text in texts.items():
        (firm / f"{name}.yaml").write_text(text)
    for name, target in links.items():
        (firm / f"{name}.yaml").symlink_to(target)
    os.mkfifo(firm / "pipe.yaml")
    (firm / "folder.yaml").mkdir()
    careful, plain = read_by("_open_below", firm), read_by("_open_plainly", firm)
    assert set(plain.usable) == PACKAGED | {"acme"} and SECRET not in str(plain)
    assert reasons(plain) == reasons(careful)
    assert len(plain.refused) == len(texts) + len(links) + 2


# -- what was left -----------------------------------------------------------------------


def test_a_package_folder_that_holds_no_preset_is_one_unread(firm: Path, tmp_path: Path) -> None:
    write(firm, "production", rules={"grace_days": 99})
    (tmp_path / "package").mkdir()
    (tmp_path / "package" / "__init__.py").write_text("")
    found = PresetFiles(firm, package=tmp_path / "package").found()
    assert found.usable == {}
    assert reasons(found)["package/"] == "the folder holds no preset, and the package has some"
    assert "holds no preset" in found.why_not("production")


NOT_PLAIN = "a\x1b[2J\nCertified"


@pytest.mark.parametrize("refusal", ["dialect", "not served", "gone"])
async def test_a_refusal_quotes_a_flows_name_as_any_text_of_a_file(
    tmp_path: Path, monkeypatch, refusal: str
) -> None:
    served = Served(tmp_path, "tedarik", least=1)
    raw = yaml.safe_load(WRITTEN)
    for name, said in ((NOT_PLAIN, r"'a\x1b[2J\nCertified'"), ("n" * 100, f"'{'n' * 100}'")):
        flow = Flow.model_validate({**raw, "name": name})
        if refusal == "dialect":
            flow = flow.model_copy(update={"dialect": "mysql"})
        elif refusal == "not served":
            served.container.settings.settings.excluded_tables = [flow.tables[0]]
        else:  # a name that could not be certified never gets as far, but for this
            monkeypatch.setattr(service, "is_address", lambda name: True)

            async def nothing(*args: Any) -> None:
                return None

            monkeypatch.setattr(service, "fingerprint_here", nothing)
        with pytest.raises(FlowMisfitError) as refused:
            await served.flows.certify(flow, "tedarik", by="ayse") if refusal == "gone" else (
                await served.flows.check(flow, "tedarik")
            )
        assert f"The flow {said} " in str(refused.value)
        assert "\x1b" not in str(refused.value) and "\n" not in str(refused.value)


def test_a_kept_file_that_writes_a_key_twice_is_a_spoiled_one(tmp_path: Path, caplog) -> None:
    store, now = FileFlowStore(tmp_path), datetime(2026, 12, 23, tzinfo=UTC)
    flow, mark = SUPPLY.certify(by="ayse", at=now), Fingerprint("a", "b")
    kept = store.save(flow, mark, now)
    file = tmp_path / f"{kept.name}.yaml"
    text = file.read_text("utf-8")
    inner = text.replace("  follows: order\n", "  follows: delivery\n  follows: order\n")
    assert inner != text
    for spoiled, key in ((f"{text}saved_at: '2030-01-01T00:00:00+00:00'\n", "saved_at"),
                         (inner, "follows")):  # fmt: skip
        caplog.clear()
        file.write_text(spoiled, encoding="utf-8")
        assert store.all() == [] and store.altered() == []
        assert f"writes the key '{key}' twice" in caplog.text
        store.save(flow, mark, now)  # certified again, it is whole again
        assert store.get(kept.name).flow == flow
