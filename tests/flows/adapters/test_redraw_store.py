"""Positions saved beside a certified flow: what the store keeps, lays over and leaves out.

The way was tried first (``docs/plans/flows/spike/redraw/``): D2, D3 and D6 are its thresholds.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.flows.adapters.test_places import gathered
from tests.flows.domain.test_flow import a_flow, a_flow_of_today
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.domain.dashboards.fingerprint import Fingerprint
from truejoin.domain.flows.checks import SHARES
from truejoin.domain.flows.flow import Flow
from truejoin.domain.flows.passed import PassedBy
from truejoin.domain.flows.presets import sources_of
from truejoin.ports.flow_store import FlowStoreError, StoredFlow

WHEN = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
LATER = WHEN + timedelta(hours=3)
MARK = Fingerprint("sha256:a", "sha256:b")
DRAWN = {"placed": (0, 0), "shipped": (240, 0)}
FORMAT = "truejoin-flow-layout/0"


def placed_flow(**changes: Any) -> Flow:
    flow = gathered(a_flow(), {"shop": ["placed"], "road": ["shipped"]}, **changes)
    at = {"shop": (0, 0), "road": (240, 0), "cancelled": (480, 0)}
    return flow.model_copy(
        update={"layout": flow.layout.model_copy(update={"place_positions": at})}
    ).certify(by="ayse", at=WHEN, accepted=("link_fans",))


def keep(store: FileFlowStore, flow: Flow | None = None) -> StoredFlow:
    flow = flow or placed_flow()
    passed = PassedBy("acme", {"entry": "last"}, SHARES)
    return store.save(flow, MARK, WHEN, dict(sources_of({})), passed)


def beside(folder: Path, kept: StoredFlow) -> Path:
    return folder / f"{kept.name}.layout.json"


def files(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


@pytest.fixture
def store(tmp_path: Path) -> FileFlowStore:
    return FileFlowStore(tmp_path)


def test_a_saved_position_is_laid_over_the_certified_one(store: FileFlowStore, tmp_path) -> None:
    kept = keep(store)
    given = store.redraw(kept.name, {"shipped": (300, 480.5)}, {"road": (240, 120)}, LATER)
    assert given == store.get(kept.name) == store.all()[0]
    layout = given.flow.layout
    assert layout.positions == {**DRAWN, "shipped": (300, 480.5)}
    assert layout.place_positions == {"shop": (0, 0), "road": (240, 120), "cancelled": (480, 0)}
    assert json.loads(beside(tmp_path, kept).read_text(encoding="utf-8")) == {
        "format": FORMAT,
        "saved_at": LATER.isoformat(),
        "positions": {"shipped": [300, 480.5]},
        "place_positions": {"road": [240, 120]},
    }


def test_what_is_saved_later_is_laid_over_what_was_saved(store: FileFlowStore) -> None:
    kept = keep(store)
    store.redraw(kept.name, {"shipped": (300, 480), "placed": (0, 240)}, {}, LATER)
    store.redraw(kept.name, {"shipped": (300, 600)}, {"shop": (-240, 0)}, LATER)
    layout = store.get(kept.name).flow.layout
    assert layout.positions == {"placed": (0, 240), "shipped": (300, 600)}
    assert layout.place_positions["shop"] == (-240, 0)


def test_only_where_it_is_drawn_changes_and_the_certified_file_does_not(
    store: FileFlowStore, tmp_path: Path
) -> None:
    kept = keep(store)
    path = tmp_path / f"{kept.name}.yaml"
    before = path.read_bytes()
    drawn = store.redraw(kept.name, {"shipped": (300, 480)}, {}, LATER)
    assert path.read_bytes() == before
    assert replace(drawn, flow=kept.flow) == kept
    assert drawn.flow.model_copy(update={"layout": kept.flow.layout}) == kept.flow
    assert drawn.flow.status == "certified" and drawn.flow.digest == kept.flow.digest
    assert store.altered() == []

    assert store.as_certified(kept.name) is True
    assert path.read_bytes() == before and files(tmp_path) == [path.name]
    assert store.get(kept.name) == kept
    assert store.as_certified(kept.name) is False


#: The trial's D6, the format's own word, and what else a file may be.
UNUSABLE = {
    "not JSON": "{{{",
    "a list": "[1, 2]",
    "no number": json.dumps({"format": FORMAT, "positions": {"shipped": ["a", 1]}}),
    "NaN": '{"format": "truejoin-flow-layout/0", "positions": {"shipped": [NaN, 0]}}',
    "unknown name": json.dumps({"format": FORMAT, "positions": {"nowhere": [0, 0]}}),
    "past 64 kB": json.dumps(
        {"format": FORMAT, "positions": {"shipped": [0, 480]}, "x": "y" * 70_000}
    ),
    "another format": json.dumps({"format": "other/1", "positions": {"shipped": [0, 480]}}),
    "no format": json.dumps({"positions": {"shipped": [0, 480]}}),
    "too deep": "[" * 60_000,
    "infinite": '{"format": "truejoin-flow-layout/0", "positions": {"shipped": [1e999, 0]}}',
    "a huge number": '{"format": "truejoin-flow-layout/0", "positions": {"shipped": [1'
    + "0" * 400
    + ", 0]}}",
    "too far": json.dumps({"format": FORMAT, "positions": {"shipped": [100_001, 0]}}),
    "a truth": json.dumps({"format": FORMAT, "positions": {"shipped": [True, 0]}}),
    "three numbers": json.dumps({"format": FORMAT, "positions": {"shipped": [1, 2, 3]}}),
    "positions are a list": json.dumps({"format": FORMAT, "positions": [["shipped", 0, 1]]}),
    "nothing": "",
}


@pytest.mark.parametrize("text", UNUSABLE.values(), ids=UNUSABLE)
def test_a_file_beside_that_cannot_be_used_takes_nothing_from_the_flow(
    store: FileFlowStore, tmp_path: Path, caplog, text: str
) -> None:
    kept = keep(store)
    beside(tmp_path, kept).write_text(text, encoding="utf-8")
    for _ in range(3):
        assert store.all() == [kept] and store.get(kept.name) == kept
        assert store.altered() == []
    (said,) = [record.getMessage() for record in caplog.records]
    assert beside(tmp_path, kept).name in said
    assert str(tmp_path) not in said and "nowhere" not in said and "shipped" not in said


def test_bytes_that_are_no_text_and_a_folder_in_its_place_are_no_positions(
    store: FileFlowStore, tmp_path: Path
) -> None:
    kept = keep(store)
    beside(tmp_path, kept).write_bytes(b"\xff\xfe\x00\xd8")
    assert store.all() == [kept]
    beside(tmp_path, kept).unlink()
    beside(tmp_path, kept).mkdir()
    assert store.all() == [kept]
    with pytest.raises(FlowStoreError, match="could not be written"):
        store.redraw(kept.name, {"shipped": (0, 480)}, {}, LATER)
    assert not [name for name in files(tmp_path) if name.startswith(".writing")]


def test_what_can_be_used_of_a_file_beside_is_used(store: FileFlowStore, tmp_path: Path) -> None:
    kept = keep(store)
    half = {"shipped": [0, 480], "nowhere": [1, 1], "placed": ["a", 0]}
    content = {"format": FORMAT, "positions": half, "place_positions": {"placed": [5, 5]}}
    beside(tmp_path, kept).write_text(json.dumps(content), encoding="utf-8")
    layout = store.get(kept.name).flow.layout
    assert layout.positions == {**DRAWN, "shipped": (0, 480)}
    assert layout.place_positions == kept.flow.layout.place_positions
    # What is saved next is written without what was never usable.
    store.redraw(kept.name, {"placed": (0, 240)}, {}, LATER)
    assert json.loads(beside(tmp_path, kept).read_text())["positions"] == {
        "shipped": [0, 480],
        "placed": [0, 240],
    }


def test_a_flow_that_says_no_place_is_given_no_place_position(
    store: FileFlowStore, tmp_path: Path
) -> None:
    kept = keep(store, a_flow().certify(by="ayse", at=WHEN))
    content = {"format": FORMAT, "place_positions": {"placed": [5, 5]}}
    beside(tmp_path, kept).write_text(json.dumps(content), encoding="utf-8")
    assert store.get(kept.name) == kept


def test_a_flow_that_is_not_there_or_was_changed_by_hand_is_not_drawn(
    store: FileFlowStore, tmp_path: Path
) -> None:
    move = {"shipped": (0, 480)}
    with pytest.raises(FlowStoreError, match="no stored flow"):
        store.redraw("postgres-orders-000000000000", move, {}, LATER)
    kept = keep(store)
    path = tmp_path / f"{kept.name}.yaml"
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    content["flow"]["late"] = []
    path.write_text(yaml.safe_dump(content), encoding="utf-8")
    with pytest.raises(FlowStoreError, match="changed by hand"):
        store.redraw(kept.name, move, {}, LATER)
    assert files(tmp_path) == [path.name]


@pytest.mark.parametrize(
    ("positions", "places"),
    [
        ({"nowhere": (0, 0)}, {}),
        ({}, {"placed": (0, 0)}),
        ({"shipped": (float("nan"), 0)}, {}),
        ({}, {"road": (float("inf"), 0)}),
        ({"shipped": (0, -100_001)}, {}),
    ],
)
def test_the_store_writes_nothing_it_would_not_read(
    store: FileFlowStore, tmp_path: Path, positions, places
) -> None:
    kept = keep(store)
    with pytest.raises(FlowStoreError, match="cannot be used"):
        store.redraw(kept.name, positions, places, LATER)
    assert files(tmp_path) == [f"{kept.name}.yaml"]


@pytest.mark.parametrize("name", ["../secret", "/etc/passwd", "a/b", "", "..", "UPPER", "x" * 200])
def test_no_name_leaves_the_folder(tmp_path: Path, name: str) -> None:
    store = FileFlowStore(tmp_path / "flows")
    (tmp_path / "secret.layout.json").write_text("x")
    with pytest.raises(FlowStoreError, match="not the name"):
        store.redraw(name, {"shipped": (0, 0)}, {}, LATER)
    with pytest.raises(FlowStoreError, match="not the name"):
        store.as_certified(name)
    assert files(tmp_path) == ["secret.layout.json"]


def test_certifying_and_forgetting_a_flow_take_the_file_beside_with_them(
    store: FileFlowStore, tmp_path: Path
) -> None:
    kept = keep(store)
    store.redraw(kept.name, {"shipped": (0, 480)}, {}, LATER)
    assert keep(store) == store.get(kept.name) == kept  # what is certified now says where
    assert files(tmp_path) == [f"{kept.name}.yaml"]
    store.redraw(kept.name, {"shipped": (0, 480)}, {}, LATER)
    assert store.remove(kept.name) and files(tmp_path) == []


def test_a_file_beside_a_flow_that_is_gone_is_read_by_nothing(
    store: FileFlowStore, tmp_path: Path, caplog
) -> None:
    kept = keep(store)
    store.redraw(kept.name, {"shipped": (0, 480)}, {}, LATER)
    (tmp_path / f"{kept.name}.yaml").unlink()
    other = store.save(a_flow_of_today().certify(by="ayse", at=WHEN), MARK, WHEN)
    assert store.all() == [other] and store.altered() == [] and caplog.records == []
    with pytest.raises(FlowStoreError, match="no stored flow"):
        store.get(kept.name)
    # Certified again, the flow is not drawn by what was left.
    assert keep(store) == store.get(kept.name)


def test_a_flow_replaced_while_it_was_being_drawn_leaves_nothing_beside(
    store: FileFlowStore, tmp_path: Path, monkeypatch
) -> None:
    """The trial's D3: read, another definition certified and this one removed, written."""
    kept = keep(store)
    command = FileFlowStore(tmp_path)  # another process, with a lock of its own
    newer: list[StoredFlow] = []
    replace_file = os.replace

    def meanwhile(source: Any, target: Any) -> None:
        if str(target).endswith(".layout.json"):
            monkeypatch.setattr(os, "replace", replace_file)
            other = Flow.model_validate(
                kept.flow.model_dump(by_alias=True) | {"goal": "shipped", "certification": None}
            )
            # As its last steps are: what is certified is kept, the other of the name removed.
            newer.append(command.save(other.certify(by="bora", at=LATER), MARK, LATER))
            assert command.remove(kept.name)
        replace_file(source, target)

    monkeypatch.setattr(os, "replace", meanwhile)
    with pytest.raises(FlowStoreError, match="no stored flow"):
        store.redraw(kept.name, {"shipped": (0, 480)}, {}, LATER)
    assert store.all() == newer
    assert files(tmp_path) == [f"{newer[0].name}.yaml"]


def test_a_write_that_fails_leaves_what_was_saved(
    store: FileFlowStore, tmp_path: Path, monkeypatch
) -> None:
    kept = keep(store)
    before = store.redraw(kept.name, {"shipped": (0, 480)}, {}, LATER)

    def full(*_: Any) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", full)
    with pytest.raises(FlowStoreError, match="could not be written: No space left"):
        store.redraw(kept.name, {"shipped": (0, 960)}, {}, LATER)
    assert store.get(kept.name) == before
    assert files(tmp_path) == [f"{kept.name}.layout.json", f"{kept.name}.yaml"]


def test_a_certified_flow_is_kept_though_the_file_beside_cannot_be_removed(
    store: FileFlowStore, tmp_path: Path, caplog
) -> None:
    kept = keep(store)
    beside(tmp_path, kept).mkdir()  # nothing unlinks a folder
    assert keep(store) == kept
    assert store.remove(kept.name) and store.all() == []
    assert any("could not be removed" in record.getMessage() for record in caplog.records)
    keep(store)
    with pytest.raises(FlowStoreError, match="could not be removed"):
        store.as_certified(kept.name)


# -- what is merged is judged ----------------------------------------------------------


def test_what_is_judged_is_the_flow_as_it_is_drawn_by_then(
    store: FileFlowStore, tmp_path: Path
) -> None:
    kept, seen = keep(store), []
    store.redraw(kept.name, {"shipped": (0, 480)}, {}, LATER, seen.append)
    store.redraw(kept.name, {"placed": (0, 240)}, {}, LATER, seen.append)
    # With what was saved before, and not yet with what is said now.
    assert [flow.layout.positions for flow in seen] == [DRAWN, {**DRAWN, "shipped": (0, 480)}]
    before = beside(tmp_path, kept).read_bytes()

    def refuse(flow: Flow) -> None:
        raise LookupError("not there")

    with pytest.raises(LookupError, match="not there"):
        store.redraw(kept.name, {"placed": (0, 960)}, {}, LATER, refuse)
    assert beside(tmp_path, kept).read_bytes() == before
    store.redraw(kept.name, {"placed": (0, 960)}, {}, LATER)  # nothing is held any more


def test_nobody_saves_between_judging_and_writing(store: FileFlowStore) -> None:
    kept, seen = keep(store), []
    judging, go_on, second = threading.Event(), threading.Event(), threading.Event()

    def slowly(flow: Flow) -> None:
        judging.set()
        assert go_on.wait(10)

    def after(flow: Flow) -> None:
        seen.append(flow.layout.positions)
        second.set()

    moves = [({"shipped": (0, 480)}, slowly), ({"placed": (0, 960)}, after)]
    saving = [
        threading.Thread(target=store.redraw, args=(kept.name, move, {}, LATER, judge))
        for move, judge in moves
    ]
    saving[0].start()
    assert judging.wait(10)
    saving[1].start()
    try:
        assert not second.wait(0.2)
    finally:
        go_on.set()
        for one in saving:
            one.join(10)
    assert seen == [{**DRAWN, "shipped": (0, 480)}]
