"""Whoever certifies is told the rules it is done by, and what it passed by is kept.

The thresholds are Y1 to Y3 of ``docs/plans/flows/spike/certify-rules/THRESHOLDS.md``.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.flows.adapters.test_preset_files import write
from tests.flows.support import WORLDS, Served, load_world
from tests.flows.test_commands import Desk
from tests.flows.test_presets import text_of, with_files
from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.adapters.outbound.flows.preset_files import PresetFiles
from truejoin.domain.flows.checks import SHARES, Shares
from truejoin.domain.flows.flow import Flow
from truejoin.domain.flows.passed import PassedBy, passed_in
from truejoin.domain.flows.presets import Preset, Presets
from truejoin.ports.flow_store import FlowStoreError

SUPPLY = load_world("tedarik").flows["supply-chain"]
#: What the firm's preset says when it is checked, and what somebody makes of it after.
CHECKED = {"grace_days": 2}
CHANGED = {"grace_days": 45, "entry": "last", "backdated": "kept"}
SAID = [
    "entry: last (preset acme)", "backdated: kept (preset acme)", "days: elapsed (default)",
    "due_day: start (default)", "grace_days: 45 (preset acme)", "shared: by_line (default)",
]  # fmt: skip


def wrong_order(flow: Flow) -> Flow:
    """``flow`` with its first and its last but one dated stages in each other's place."""
    data = flow.model_dump(mode="json", by_alias=True, exclude_none=True)
    dated = [i for i, stage in enumerate(data["stages"]) if stage["kind"] == "chain"]
    one, other = dated[0], dated[-2]
    data["stages"][one], data["stages"][other] = data["stages"][other], data["stages"][one]
    return Flow.model_validate(data)


@pytest.fixture
def firm(tmp_path: Path) -> Path:
    folder = tmp_path / "presets"
    write(folder, "acme", rules=CHECKED)
    return folder


@pytest.fixture
def desk(tmp_path: Path, firm: Path) -> Desk:
    desk = Desk(tmp_path)
    with_files(desk.served, PresetFiles(firm))
    desk.file.write_text(text_of({"preset": "acme"}), encoding="utf-8")
    return desk


def test_certify_says_the_rules_of_a_preset_changed_since_the_check_before_it_keeps_it(
    desk: Desk, firm: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert desk.on("certify", "--by", "ayse").exit_code == 0
    checked = desk.on("check")
    assert checked.exit_code == 0 and "grace_days: 2 (preset acme)" in checked.output
    write(firm, "acme", rules=CHANGED)

    def full(*_: Any, **__: Any) -> Any:
        raise FlowStoreError("the flow could not be written: No space left on device")

    # Nothing is kept: what is printed was printed before.
    monkeypatch.setattr(FileFlowStore, "save", full)
    said = desk.on("certify", "--by", "ayse")
    assert said.exit_code == 1 and "No space left" in said.output
    assert "counted by these rules, from preset acme:" in said.output
    for line in SAID:
        assert line in said.output, said.output
    (apart,) = [line for line in said.output.splitlines() if "certified with" in line]
    assert apart.strip() == (
        "note  its rules are not those of the certified supply-chain: entry last (certified with "
        "first), backdated kept (certified with dropped), grace_days 45 (certified with 2)"
    )


def test_a_wrong_order_is_not_certified_because_a_preset_says_kept(desk: Desk, firm: Path) -> None:
    backwards = wrong_order(SUPPLY).model_copy(update={"preset": "acme"})
    desk.file.write_text(write_flow(backwards), encoding="utf-8")
    before = desk.on("certify", "--by", "ayse")
    assert before.exit_code == 1 and "Not certified: order_holds." in before.output

    write(firm, "acme", rules=CHANGED)
    refused = desk.on("certify", "--by", "ayse")
    assert refused.exit_code == 1, refused.output
    assert "Not certified: order_holds." in refused.output
    assert "--accept order_holds" in refused.output
    assert "backdated: kept (preset acme)" in refused.output
    assert desk.served.flows.kept() == [] and desk.served.events() == []

    accepted = desk.on("certify", "--by", "ayse", "--accept", "order_holds")
    assert accepted.exit_code == 0, accepted.output
    certification = desk.served.flows.kept_as("supply-chain").flow.certification
    assert certification is not None and certification.accepted == ("order_holds",)


# -- what it passed by -----------------------------------------------------------------


def passing_all(tmp_path: Path, firm: Path) -> Desk:
    """The wrong order under a preset's ``kept``, at shares that stop only a whole stage."""
    desk = Desk(tmp_path)
    desk.served = with_files(
        Served(tmp_path, "tedarik", checks={"warn_share": 1, "stop_share": 1}), PresetFiles(firm)
    )
    write(firm, "acme", rules=CHANGED)
    backwards = wrong_order(SUPPLY).model_copy(update={"preset": "acme"})
    desk.file.write_text(write_flow(backwards), encoding="utf-8")
    return desk


def test_what_it_passed_by_is_kept_recorded_and_shown(tmp_path: Path, firm: Path) -> None:
    desk = passing_all(tmp_path, firm)
    shares = "checked by shares that are not the default: WARN from 1, STOP from 1"
    refused = desk.on("certify", "--by", "ayse")
    assert refused.exit_code == 1 and shares in refused.output  # two stages go back whole
    assert shares in desk.on("check").output
    said = desk.on("certify", "--by", "ayse", "--accept", "order_holds")
    assert said.exit_code == 0, said.output

    kept = desk.served.flows.kept_as("supply-chain")
    changed = {"entry": "last", "backdated": "kept", "grace_days": 45}
    assert kept.passed_by == PassedBy("acme", changed, Shares(Decimal(1), Decimal(1)))
    (file,) = desk.served.folder.iterdir()
    content = yaml.safe_load(file.read_text())
    assert content["passed_by"] == {
        "preset": "acme", "rules": changed, "shares": {"warn_share": 1.0, "stop_share": 1.0},
    }  # fmt: skip
    assert "passed_by" not in content["flow"]

    (event,) = desk.served.events()
    assert event["change"] == (
        f"flow certify {kept.flow.digest}, preset acme, "
        "rules entry=last backdated=kept grace_days=45, shares warn=1 stop=1, accepted order_holds"
    )
    told = str(event)
    assert str(tmp_path) not in told and "SELECT" not in told and "entries" not in told

    shown = desk.run("show", "supply-chain").output
    assert "# counted by these rules, from preset acme:" in shown
    assert "#   grace_days: 45 (preset acme)" in shown
    assert f"# {shares} (the default: WARN from 0.2, STOP from 0.5)" in shown
    assert "# accepted by name: order_holds" in shown
    assert read_flow(shown).digest == kept.flow.digest


def test_a_certification_by_the_defaults_records_what_it_always_did(desk: Desk) -> None:
    desk.file.write_text(text_of({}), encoding="utf-8")
    said = desk.on("certify", "--by", "ayse").output
    assert "checked by" not in said and "entry: first (default)" in said
    kept = desk.served.flows.kept_as("supply-chain")
    assert kept.passed_by == PassedBy(None, {}, SHARES)
    assert desk.served.events()[-1]["change"] == f"flow certify {kept.flow.digest}"
    shown = desk.run("show", "supply-chain").output
    assert "# checked by the default shares: WARN from 0.2, STOP from 0.5" in shown
    assert "accepted by name" not in shown


def test_a_flow_from_before_says_its_shares_were_not_kept(desk: Desk) -> None:
    desk.on("certify", "--by", "ayse")
    (file,) = desk.served.folder.iterdir()
    content = yaml.safe_load(file.read_text())
    del content["passed_by"]
    file.write_text(yaml.safe_dump(content, sort_keys=False, allow_unicode=True))
    assert desk.served.flows.kept_as("supply-chain").passed_by is None
    shown = desk.run("show", "supply-chain")
    assert shown.exit_code == 0 and "# checked by which shares: not kept" in shown.output
    assert "WARN from" not in shown.output


GOOD = PassedBy("acme", {"entry": "last"}, SHARES).written()


@pytest.mark.parametrize(
    "written",
    [None, "x", [], {}, {**GOOD, "more": 1}, {**GOOD, "preset": "../x"}, {**GOOD, "preset": 3},
     {**GOOD, "rules": {"entry": "SELECT 1"}}, {**GOOD, "rules": None}, {**GOOD, "shares": 1},
     {**GOOD, "shares": {"warn_share": 0.2}},
     {**GOOD, "shares": {"warn_share": 0.2, "stop_share": True}},
     {**GOOD, "shares": {"warn_share": 0.2, "stop_share": "0.5"}},
     {**GOOD, "shares": {"warn_share": 0.6, "stop_share": 0.5}},
     {**GOOD, "shares": {"warn_share": 0.2, "stop_share": float("nan")}}],
    ids=str,
)  # fmt: skip
def test_what_somebody_spoiled_is_not_known(written: Any) -> None:
    assert passed_in(GOOD) == PassedBy("acme", {"entry": "last"}, SHARES)
    assert passed_in(written) is None


# -- what is told is what is certified -------------------------------------------------


def test_the_rules_told_are_the_rules_certified_whenever_the_preset_changes(desk: Desk) -> None:
    class Restless:
        """A preset that says another number each time it is read."""

        asked = 0

        def found(self) -> Presets:
            self.asked += 1
            return Presets.gathered([Preset("acme", "firm", {"grace_days": self.asked})])

    files = Restless()
    with_files(desk.served, files)
    said = desk.on("certify", "--by", "ayse")
    assert said.exit_code == 0, said.output
    assert files.asked == 1 and "grace_days: 1 (preset acme)" in said.output
    kept = desk.served.flows.kept_as("supply-chain")
    assert kept.flow.rules["grace_days"] == 1 and kept.sources["grace_days"] == "preset acme"


# -- the packaged presets --------------------------------------------------------------


@pytest.mark.parametrize("preset", ["production", "retail", "services"])
@pytest.mark.parametrize("world", WORLDS)
async def test_the_worlds_flows_are_certified_under_each_packaged_preset(
    tmp_path: Path, world: str, preset: str
) -> None:
    served = Served(tmp_path, world)
    for flow in served.world.flows.values():
        named = flow.model_copy(update={"preset": preset})
        done = await served.flows.certify(named, world, by="ayse")
        assert not done.checked.report.stops
        certification = done.stored.flow.certification
        assert certification is not None and certification.accepted == ()
        assert done.stored.passed_by is not None and done.stored.passed_by.preset == preset
