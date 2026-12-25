"""What the store keeps of a flow's file, so that one is made sense of once and not at each read.

The file is read each time and its bytes decide: whoever wrote it, what is given is what it
says now (``docs/plans/flows/spike/kept-files``).
"""

from __future__ import annotations

import os
import shutil
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import pytest

from tests.flows.adapters.test_flow_store import MARK, WHEN, certified
from tests.flows.domain.test_flow import a_flow_of_today
from truejoin.adapters.outbound.flows import flow_store
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.ports.flow_store import FlowStoreError, StoredFlow


@pytest.fixture
def made_sense_of(monkeypatch) -> list[str]:
    """The files whose content was made into a flow, in turn."""
    told: list[str] = []
    real = flow_store.read_flow

    def telling(text: str, source: str = ""):
        told.append(Path(source).name)
        return real(text, source)

    monkeypatch.setattr(flow_store, "read_flow", telling)
    return told


def test_a_file_that_did_not_change_is_made_sense_of_once(
    tmp_path: Path, made_sense_of: list[str]
) -> None:
    writer = FileFlowStore(tmp_path)
    first = writer.save(certified(), MARK, WHEN)
    second = writer.save(a_flow_of_today().certify(by="ayse", at=WHEN), MARK, WHEN)
    store = FileFlowStore(tmp_path)
    made_sense_of.clear()
    for _ in range(3):
        assert {one.name for one in store.all()} == {first.name, second.name}
        assert store.altered() == [] and store.get(first.name) == first
    assert sorted(made_sense_of) == sorted([f"{first.name}.yaml", f"{second.name}.yaml"])


def _same_size_and_time(path: Path) -> None:
    at, text = path.stat(), path.read_text(encoding="utf-8")
    changed = text.replace("ayse", "esya")
    assert changed != text and len(changed) == len(text)
    path.write_text(changed, encoding="utf-8")
    os.utime(path, ns=(at.st_atime_ns, at.st_mtime_ns))


def _asked(store: FileFlowStore, name: str) -> list[object]:
    def get() -> StoredFlow | str:
        try:
            return store.get(name)
        except FlowStoreError as error:
            return str(error)

    return [store.all(), store.altered(), get()]


@pytest.mark.parametrize(
    "change",
    [
        lambda path, other: _same_size_and_time(path),
        lambda path, other: path.write_text(path.read_text() + "\n# by hand\n"),
        lambda path, other: path.write_text("flow: ["),
        lambda path, other: path.unlink(),
        lambda path, other: other.remove(path.stem),
        lambda path, other: other.save(certified(), MARK, WHEN + timedelta(days=1)),
        lambda path, other: other.redraw(path.stem, {"placed": (480.0, 0.0)}, {}, WHEN),
    ],
    ids=["same size and time", "by hand", "broken", "gone", "removed", "certified", "redrawn"],
)
def test_whoever_changes_a_file_is_seen_at_the_next_read(
    tmp_path: Path, change: Callable[[Path, FileFlowStore], object]
) -> None:
    store, other = FileFlowStore(tmp_path), FileFlowStore(tmp_path)
    kept = store.save(certified(), MARK, WHEN)
    path = tmp_path / f"{kept.name}.yaml"
    was = _asked(store, kept.name)
    whole = path.read_bytes()

    change(path, other)
    now = _asked(store, kept.name)
    assert now == _asked(FileFlowStore(tmp_path), kept.name)
    assert now != was or path.read_bytes() != whole
    # And put back as it was, it is what it was.
    path.write_bytes(whole)
    other.as_certified(kept.name)
    assert _asked(store, kept.name) == was


def test_nothing_is_kept_of_a_file_that_is_gone_or_cannot_be_read(
    tmp_path: Path, made_sense_of: list[str]
) -> None:
    store = FileFlowStore(tmp_path)
    kept = store.save(certified(), MARK, WHEN)
    other = store.save(a_flow_of_today().certify(by="ayse", at=WHEN), MARK, WHEN)
    store.all()
    assert set(store._read_as) == {f"{kept.name}.yaml", f"{other.name}.yaml"}
    (tmp_path / f"{other.name}.yaml").write_text("flow: [", encoding="utf-8")
    store.all()
    assert set(store._read_as) == {f"{kept.name}.yaml"}
    (tmp_path / f"{kept.name}.yaml").unlink()
    store.all()
    assert store._read_as == {}
    store.save(certified(), MARK, WHEN)
    store.all()
    shutil.rmtree(tmp_path)
    assert store.all() == [] and store._read_as == {}


def test_saved_positions_are_laid_over_what_is_kept_and_not_into_it(tmp_path: Path) -> None:
    store = FileFlowStore(tmp_path)
    kept = store.save(certified(), MARK, WHEN)
    assert store.get(kept.name) == kept
    store.redraw(kept.name, {"placed": (480.0, 0.0)}, {}, WHEN)
    assert store.get(kept.name).flow.layout.positions["placed"] == (480.0, 0.0)
    store.as_certified(kept.name)
    assert store.get(kept.name) == kept


def test_two_that_read_at_once_make_sense_of_a_file_once_between_them(
    tmp_path: Path, monkeypatch, made_sense_of: list[str]
) -> None:
    """The writing ahead reads every file as the first request comes."""
    kept = FileFlowStore(tmp_path).save(certified(), MARK, WHEN)
    store, real = FileFlowStore(tmp_path), flow_store.read_no_key_twice
    made_sense_of.clear()

    def slowly(text: str):
        time.sleep(0.2)
        return real(text)

    monkeypatch.setattr(flow_store, "read_no_key_twice", slowly)
    with ThreadPoolExecutor(4) as readers:
        assert list(readers.map(lambda _: store.all(), range(4))) == [[kept]] * 4
    assert made_sense_of == [f"{kept.name}.yaml"]
