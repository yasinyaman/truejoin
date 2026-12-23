"""Preset files: the package's and a firm's folder, held to the trial's ``hand.yaml``.

The two sources are pointed at the trial's own folders (``package=``), which were committed
with what they should give before anything read them.
"""

from __future__ import annotations

import builtins
import os
from pathlib import Path

import pytest
import yaml

from truejoin.adapters.outbound.flows.preset_files import PresetFiles
from truejoin.domain.flows.presets import Presets

ROOT = Path(__file__).parents[3]
TRIAL = ROOT / "docs" / "plans" / "flows" / "spike" / "presets"
HAND = yaml.safe_load((TRIAL / "hand.yaml").read_text(encoding="utf-8"))


def trial(firm: Path | None = TRIAL / "firm") -> PresetFiles:
    """The product's reader, its "package" the trial's folder of that name."""
    return PresetFiles(firm, package=TRIAL / "packaged")


def write(folder: Path, name: str, **said: object) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"{name}.yaml"
    file.write_text(yaml.safe_dump({"preset": name, **said}), encoding="utf-8")
    return file


def reasons(found: Presets) -> dict[str, str]:
    return {one.where: one.why for one in found.refused}


# -- the trial's two folders -----------------------------------------------------------


def test_the_two_folders_give_what_was_written_by_hand() -> None:
    found = trial().found()
    listed = {
        name: {"from": one.origin, "chain": [step.name for step in found.chain(name)]}
        for name, one in found.usable.items()
    }
    assert listed == HAND["listing"]["usable"] and len(listed) == 5
    assert len(found.refused) == len(HAND["listing"]["refused"]) == 9


@pytest.mark.parametrize("file", HAND["listing"]["refused"])
def test_each_file_that_cannot_be_used_says_why(file: str) -> None:
    assert HAND["listing"]["refused"][file] in reasons(trial().found())[file]


def test_both_files_on_the_ring_are_told_they_are_on_it() -> None:
    told = reasons(trial().found())
    for name in ("dongu-a", "dongu-b"):
        assert f"{name} is on a ring" in told[f"firm/{name}.yaml"]


def test_a_folder_in_the_firms_folder_is_not_looked_into(monkeypatch) -> None:
    seen: list[str] = []
    for owner, name in ((os, "listdir"), (os, "scandir"), (os, "open"), (builtins, "open")):
        real = getattr(owner, name)

        def watching(path=".", *a, _real=real, **k):
            seen.append(str(path))
            return _real(path, *a, **k)

        monkeypatch.setattr(owner, name, watching)
    found = trial().found()
    monkeypatch.undo()
    assert seen and not [one for one in seen if "/alt" in one]
    assert "gizli" not in found.usable and "gizli" not in str(found.refused)


# -- the ones that ship ----------------------------------------------------------------


def test_the_packages_presets_are_these_three() -> None:
    found = PresetFiles(None).found()
    assert found.refused == ()
    assert {name: found.rules_of(name) for name in found.usable} == {
        "production": {"entry": "last", "backdated": "kept", "grace_days": 2},
        "retail": {"due_day": "end", "days": "calendar"},
        "services": {"shared": "equal", "grace_days": 5},
    }
    folder = ROOT / "truejoin" / "adapters" / "outbound" / "flows" / "presets"
    for name, one in found.usable.items():
        assert one.origin == "package" and one.title and one.extends is None
        assert "starting point" in (folder / f"{name}.yaml").read_text(encoding="utf-8")


# -- the firm's folder -----------------------------------------------------------------


@pytest.mark.parametrize("firm", ["", None, "nowhere", "empty"])
def test_no_folder_or_an_empty_one_is_no_firms_presets(tmp_path, monkeypatch, firm) -> None:
    # "": not the folder the process happens to stand in.
    monkeypatch.chdir(tmp_path)
    write(tmp_path, "stray")
    (tmp_path / "empty").mkdir()
    found = PresetFiles(firm).found()
    assert set(found.usable) == {"production", "retail", "services"} and found.refused == ()


def test_a_folder_that_is_a_file_is_told_and_takes_nothing_down(tmp_path) -> None:
    found = PresetFiles(write(tmp_path, "acme")).found()
    assert len(found.usable) == 3
    (why,) = reasons(found).values()
    assert "folder cannot be read" in why and str(tmp_path) not in why
    # Whoever names one of the firm's is not told that there is none: that is not known.
    assert "folder cannot be read" in found.why_not("acme")
    assert "there is no preset" not in found.why_not("acme")


def test_only_yaml_files_directly_in_the_folder_are_looked_at(tmp_path) -> None:
    write(tmp_path, "acme")
    write(tmp_path / "sub", "hidden")
    (tmp_path / "other.yml").write_text("preset: other")
    (tmp_path / "README.md").write_text("ours")
    found = PresetFiles(tmp_path).found()
    assert set(found.usable) == {"production", "retail", "services", "acme"}
    assert found.refused == ()


def test_what_cannot_be_read_takes_nothing_else_down(tmp_path) -> None:
    write(tmp_path, "acme", extends="production")
    (tmp_path / "folder.yaml").mkdir()
    (tmp_path / "bytes.yaml").write_bytes(b"preset: \xff\xfe")
    (tmp_path / "deep.yaml").write_text("rules: " + "[" * 5000)
    (tmp_path / "dangling.yaml").symlink_to(tmp_path / "gone")
    (tmp_path / "loop.yaml").symlink_to(tmp_path / "loop.yaml")
    os.mkfifo(tmp_path / "pipe.yaml")  # opened, it would wait for a writer for ever
    (tmp_path / "empty.yaml").write_text("")
    found = PresetFiles(tmp_path).found()
    assert set(found.usable) == {"production", "retail", "services", "acme"}
    told = reasons(found)
    names = ("folder", "bytes", "deep", "dangling", "loop", "pipe", "empty")
    assert set(told) == {f"firm/{name}.yaml" for name in names}
    assert all("cannot be read" in why for why in told.values()), told
    assert str(tmp_path) not in str(told)


def test_a_file_its_reader_may_not_open_is_told(tmp_path, monkeypatch) -> None:
    locked, real = write(tmp_path, "locked"), Path.read_text
    write(tmp_path, "acme")

    def read(self: Path, *a, **k) -> str:  # root may read anything, so the mode is not enough
        if self.name == locked.name:
            raise PermissionError(13, "Permission denied", str(self))
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", read)
    found = PresetFiles(tmp_path).found()
    assert "acme" in found.usable
    assert reasons(found) == {"firm/locked.yaml": "cannot be read (Permission denied)"}


def test_a_link_out_of_the_folder_is_not_followed_and_one_within_it_is(tmp_path) -> None:
    outside = write(tmp_path / "outside", "away", rules={"entry": "last"})
    firm = tmp_path / "firm"
    # As Kubernetes mounts a ConfigMap: every file a link through ..data, all inside the mount.
    write(firm / "..2026_12_23", "mounted", rules={"grace_days": 4})
    (firm / "..data").symlink_to("..2026_12_23")
    (firm / "mounted.yaml").symlink_to(Path("..data") / "mounted.yaml")
    (firm / "away.yaml").symlink_to(outside)
    found = PresetFiles(firm).found()
    assert found.rules_of("mounted") == {"grace_days": 4}
    assert "away" not in found.usable
    assert "outside the folder" in reasons(found)["firm/away.yaml"]
    # The folder itself may be a link: the operator named it.
    (tmp_path / "link").symlink_to(firm)
    assert "mounted" in PresetFiles(tmp_path / "link").found().usable


def test_two_names_that_differ_by_case_are_never_one_for_the_other(tmp_path) -> None:
    write(tmp_path, "acme", rules={"grace_days": 1})
    write(tmp_path, "Acme", rules={"grace_days": 9})
    found = PresetFiles(tmp_path).found()
    assert found.rules_of("acme") == {"grace_days": 1}
    assert "no preset's name" in reasons(found)["firm/Acme.yaml"]
    # Where the system takes the two for one file, the listing gives the name as it was made.
    (tmp_path / "acme.yaml").unlink()
    assert "acme" not in PresetFiles(tmp_path).found().usable


def test_a_file_is_read_as_it_is_now(tmp_path) -> None:
    files = PresetFiles(tmp_path)
    write(tmp_path, "acme", rules={"grace_days": 1})
    assert files.found().rules_of("acme") == {"grace_days": 1}
    write(tmp_path, "acme", rules={"grace_days": 2})
    assert files.found().rules_of("acme") == {"grace_days": 2}
    (tmp_path / "acme.yaml").unlink()
    assert "acme" not in files.found().usable


def test_five_hundred_files_are_all_there(tmp_path) -> None:
    for number in range(500):
        base = f"p{number - 1}" if number % 10 else "production"
        write(tmp_path, f"p{number}", extends=base, rules={"grace_days": number % 366})
    found = PresetFiles(tmp_path).found()
    assert len(found.usable) == 503 and len(found.chain("p499")) == 11
