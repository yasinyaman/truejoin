"""Certified flows kept as files in a folder, and what the store will not take or name."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from tests.flows.domain.test_flow import a_flow, a_flow_of_today
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore, name_of
from truejoin.domain.dashboards.fingerprint import Fingerprint
from truejoin.domain.flows.flow import Flow, Layout
from truejoin.ports.flow_store import FlowStoreError

WHEN = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
MARK = Fingerprint("sha256:a", "sha256:b")


def certified() -> Flow:
    return a_flow().certify(by="ayse", at=WHEN, questions_asked=4, accepted=("link_fans",))


def files(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


def test_a_certified_flow_is_kept_and_reads_back_the_same(tmp_path: Path) -> None:
    store = FileFlowStore(tmp_path / "flows")
    assert store.all() == []
    kept = store.save(certified(), MARK, WHEN)

    assert kept.name == name_of(certified()) == f"postgres-orders-{certified().digest}"
    (again,) = store.all()
    assert again == kept == store.get(kept.name)
    assert again.flow == certified() and again.flow.status == "certified"
    assert again.flow.digest == certified().digest
    assert again.flow.layout.positions == {"placed": (0, 0), "shipped": (240, 0)}
    assert (again.fingerprint, again.saved_at) == (MARK, WHEN)


def test_the_file_is_the_flows_own_with_what_the_store_adds_beside_it(tmp_path: Path) -> None:
    kept = FileFlowStore(tmp_path).save(certified(), MARK, WHEN)
    content = yaml.safe_load((tmp_path / f"{kept.name}.yaml").read_text(encoding="utf-8"))
    assert list(content) == ["format", "fingerprint", "saved_at", "flow"]
    assert content["format"] == "truejoin-stored-flow/0"
    assert content["fingerprint"] == {"needed": "sha256:a", "whole": "sha256:b"}
    assert read_flow(yaml.safe_dump(content["flow"])) == certified()


def test_a_draft_is_not_kept(tmp_path: Path) -> None:
    store = FileFlowStore(tmp_path / "flows")
    edited = certified().model_copy(update={"late": []})
    for draft in (a_flow(), edited):
        with pytest.raises(FlowStoreError, match="only a certified flow"):
            store.save(draft, MARK, WHEN)
    assert not (tmp_path / "flows").exists()


def test_one_of_the_same_definition_is_replaced_and_another_stands_beside_it(
    tmp_path: Path,
) -> None:
    store, later = FileFlowStore(tmp_path), WHEN + timedelta(days=1)
    first = store.save(certified(), MARK, WHEN)
    renamed = a_flow({"name": "another"}).certify(by="bora", at=later)
    second = store.save(renamed, Fingerprint("c", "d"), later)
    assert second.name == first.name and files(tmp_path) == [f"{first.name}.yaml"]
    assert store.all() == [second]

    # Another definition is another file; the newest comes first.
    other = store.save(a_flow_of_today().certify(by="ayse", at=WHEN), MARK, WHEN)
    assert [stored.name for stored in store.all()] == [second.name, other.name]


def test_a_flow_whose_positions_changed_replaces_the_one_kept_and_is_still_certified(
    tmp_path: Path,
) -> None:
    store = FileFlowStore(tmp_path)
    first = store.save(certified(), MARK, WHEN)
    dragged = {"placed": (-12.5, 33.25), "shipped": (300.0, 0.0), "cancelled": (240.0, 120.0)}
    moved = first.flow.model_copy(update={"layout": Layout(positions=dragged)})
    second = store.save(moved, MARK, WHEN)

    assert second.name == first.name and files(tmp_path) == [f"{first.name}.yaml"]
    (again,) = store.all()
    assert again.flow.layout.positions == dragged and again.flow.status == "certified"
    assert again.flow.certification == certified().certification


def test_a_file_that_is_broken_or_no_longer_certified_is_not_offered(tmp_path: Path) -> None:
    store = FileFlowStore(tmp_path)
    kept = store.save(certified(), MARK, WHEN)
    path = tmp_path / f"{kept.name}.yaml"
    (tmp_path / "junk.yaml").write_text("{not: [a flow")
    (tmp_path / "other.yaml").write_text("format: something-else/1\n")
    (tmp_path / "bytes.yaml").write_bytes(b"\xff\xfe\x00")
    half = yaml.safe_load(path.read_text(encoding="utf-8"))
    del half["fingerprint"]
    (tmp_path / "half.yaml").write_text(yaml.safe_dump(half))
    (tmp_path / ".writing-left.yaml").write_text(path.read_text(encoding="utf-8"))
    assert [stored.name for stored in store.all()] == [kept.name]
    with pytest.raises(FlowStoreError, match=r"junk\.yaml cannot be read"):
        store.get("junk")

    # Edited by hand: what it reads changed, so nobody certified what it says now.
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("state <> 'void'", "state <> 'open'"), encoding="utf-8")
    assert path.read_text(encoding="utf-8") != text and store.all() == []


def test_a_flow_is_forgotten_once(tmp_path: Path) -> None:
    store = FileFlowStore(tmp_path)
    kept = store.save(certified(), MARK, WHEN)
    assert store.remove(kept.name) and not store.remove(kept.name)
    assert store.all() == [] and files(tmp_path) == []
    with pytest.raises(FlowStoreError, match="no stored flow"):
        store.get(kept.name)


def test_no_name_leaves_the_folder(tmp_path: Path) -> None:
    store = FileFlowStore(tmp_path / "flows")
    secret = tmp_path / "secret.yaml"
    secret.write_text("x")
    for name in ("../secret", "/etc/passwd", "a/b", "", ".hidden", "UPPER", "a\n", "x" * 200):
        with pytest.raises(FlowStoreError, match="not the name"):
            store.get(name)
        with pytest.raises(FlowStoreError, match="not the name"):
            store.remove(name)
    assert secret.exists()


@pytest.mark.parametrize(
    ("table", "part"),
    [
        ("../../etc/passwd", "etc-passwd"),
        ("Sales Order", "sales-order"),
        ("Sipariş", "sipari"),
        ("注文", "table"),
        ("t" * 200, "t" * 60),
    ],
)
def test_whatever_a_table_is_called_its_file_is_in_the_folder(tmp_path, table, part) -> None:
    store = FileFlowStore(tmp_path)
    flow = a_flow({"objects.order.table": table}).certify(by="ayse", at=WHEN)
    kept = store.save(flow, MARK, WHEN)
    assert kept.name == f"postgres-{part}-{flow.digest}"
    assert files(tmp_path) == [f"{kept.name}.yaml"] and store.get(kept.name).flow == flow


def test_a_folder_that_cannot_be_written_is_an_error_without_a_traceback(tmp_path: Path) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("not a folder")
    with pytest.raises(FlowStoreError, match="could not be written"):
        FileFlowStore(blocked / "flows").save(certified(), MARK, WHEN)


def test_a_file_changed_by_hand_is_told_apart_from_one_that_is_none(tmp_path: Path) -> None:
    store = FileFlowStore(tmp_path)
    kept = store.save(certified(), MARK, WHEN)
    assert store.altered() == []
    path = tmp_path / f"{kept.name}.yaml"
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    content["flow"]["late"] = []
    path.write_text(yaml.safe_dump(content), encoding="utf-8")
    (tmp_path / "broken.yaml").write_text("not a flow", encoding="utf-8")
    assert [stored.name for stored in store.altered()] == [kept.name]
    assert store.all() == []


def test_a_file_that_cannot_be_removed_is_said_so(tmp_path: Path, monkeypatch) -> None:
    store = FileFlowStore(tmp_path)
    kept = store.save(certified(), MARK, WHEN)

    def refuse(self: Path) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "unlink", refuse)
    with pytest.raises(FlowStoreError, match="could not be removed: Permission denied"):
        store.remove(kept.name)
