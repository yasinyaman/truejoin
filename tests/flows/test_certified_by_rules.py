"""Whoever certifies is told the rules it is done by, and what it passed by is kept.

The thresholds are Y1 to Y3 of ``docs/plans/flows/spike/certify-rules/THRESHOLDS.md``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.flows.adapters.test_preset_files import write
from tests.flows.support import load_world
from tests.flows.test_commands import Desk
from tests.flows.test_presets import text_of, with_files
from truejoin.adapters.outbound.flows.flow_files import write_flow
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.adapters.outbound.flows.preset_files import PresetFiles
from truejoin.domain.flows.flow import Flow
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
