"""A strict loader and a size cap for preset files, tried against what the repository holds.

Run from the checkout: ``PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/preset-files/trial.py``.
THRESHOLDS.md was committed before this ran. Nothing in the package is changed.
"""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[5]
CAP = 64 * 1024


class Refused(Exception):
    pass


class Strict(yaml.SafeLoader):
    """SafeLoader that refuses aliases, anchors' reuse, merge keys and a key written twice."""

    def compose_node(self, parent: Any, index: Any) -> Any:
        if self.check_event(yaml.AliasEvent):
            raise Refused("uses an alias, which a preset may not")
        return super().compose_node(parent, index)

    def construct_mapping(self, node: Any, deep: bool = False) -> Any:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                raise Refused("uses a merge key, which a preset may not")
            key = self.construct_object(key_node, deep=True)
            if key in seen:
                raise Refused(f"writes the key {str(key)[:40]!r} twice")
            seen.add(key)
        return super().construct_mapping(node, deep)


class NoTwice(yaml.SafeLoader):
    """SafeLoader that refuses only a key written twice (for a flow definition)."""

    def construct_mapping(self, node: Any, deep: bool = False) -> Any:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            if key_node.tag != "tag:yaml.org,2002:merge":
                key = self.construct_object(key_node, deep=True)
                if key in seen:
                    raise Refused(f"writes the key {str(key)[:40]!r} twice")
                seen.add(key)
        return super().construct_mapping(node, deep)


def strictly(path: Path) -> Any:
    with open(path, "rb") as file:
        raw = file.read(CAP + 1)
    if len(raw) > CAP:
        raise Refused("is larger than 64 kB")
    return yaml.load(raw.decode("utf-8"), Loader=Strict)  # noqa: S506 - a SafeLoader


def bomb(levels: int) -> str:
    lines = ["a0: &a0 {k0: 0, k1: 1, k2: 2, k3: 3, k4: 4, k5: 5, k6: 6, k7: 7, k8: 8, k9: 9}"]
    for i in range(1, levels):
        lines.append(f"a{i}: &a{i} {{<<: [{', '.join([f'*a{i - 1}'] * 8)}], x{i}: {i}}}")
    return "\n".join([*lines, "preset: slow", "rules: {grace_days: 1}"]) + "\n"


def main() -> None:
    marks: dict[str, bool] = {}
    # R1, R5: every preset file the repository holds.
    folders = [
        ROOT / "truejoin/adapters/outbound/flows/presets",
        ROOT / "docs/plans/flows/spike/presets/firm",
        ROOT / "docs/plans/flows/spike/presets/packaged",
        ROOT / "docs/plans/flows/spike/tuning/presets",
    ]
    files = sorted(f for folder in folders if folder.is_dir() for f in folder.glob("*.yaml"))
    same = differ = refused = 0
    for file in files:
        try:
            today = yaml.safe_load(file.read_text(encoding="utf-8"))
        except Exception:
            today = "unreadable today"
        try:
            strict = strictly(file)
        except Refused as error:
            refused += 1
            if today != "unreadable today" and isinstance(today, dict):
                print(f"   refused though read today: {file.relative_to(ROOT)}: {error}")
            continue
        except yaml.YAMLError:
            strict = "unreadable today"
        same += strict == today
        differ += strict != today
    largest = max(f.stat().st_size for f in files)
    print(f"R1: {len(files)} preset files: {same} read the same, {differ} differently, {refused} refused (listed above if they are read today)")
    marks["R1"] = differ == 0 and not any(True for _ in ())
    print(f"R5: the largest is {largest} bytes; a twentieth of the cap is {CAP // 20}")
    marks["R5"] = largest < CAP // 20
    # R2: the bombs and a large file.
    slowest = 0.0
    with tempfile.TemporaryDirectory() as tmp:
        for levels in (4, 6, 7, 8, 12):
            path = Path(tmp) / "slow.yaml"
            path.write_text(bomb(levels))
            started = time.perf_counter()
            try:
                strictly(path)
                said = "READ"
            except Refused as error:
                said = f"refused: {error}"
            took = time.perf_counter() - started
            slowest = max(slowest, took)
            print(f"R2: merge keys, {levels} levels, {path.stat().st_size} bytes: {said} in {took:.3f} s")
        big = Path(tmp) / "big.yaml"
        with open(big, "wb") as file:
            file.write(b"preset: big\ntitle: ")
            file.seek(300 * 1024 * 1024)
            file.write(b"x\n")
        started = time.perf_counter()
        try:
            strictly(big)
            said = "READ"
        except Refused as error:
            said = f"refused: {error}"
        took = time.perf_counter() - started
        slowest = max(slowest, took)
        print(f"R2: a file of {os.path.getsize(big) // (1024 * 1024)} MB: {said} in {took:.3f} s")
        marks["R2"] = slowest < 0.5
        # R3: a key written twice.
        twice = Path(tmp) / "twice.yaml"
        twice.write_text("preset: twice\nrules:\n  grace_days: 3\n  grace_days: 200\n")
        try:
            strictly(twice)
            marks["R3"] = False
            print("R3: READ")
        except Refused as error:
            marks["R3"] = "grace_days" in str(error)
            print(f"R3: refused: {error}")
    # R4: every flow definition the repository holds.
    places = ["tests/flows/fixtures", "docker/smoke/flows", "scripts/demo", "docs/plans/flows/spike"]
    seen = same = differ = refused = 0
    for place in places:
        for file in sorted((ROOT / place).rglob("*.yaml")):
            text = file.read_text(encoding="utf-8")
            if "truejoin-flow/" not in text:
                continue
            seen += 1
            try:
                today = yaml.safe_load(text)
            except yaml.YAMLError:
                continue
            try:
                strict = yaml.load(text, Loader=NoTwice)  # noqa: S506 - a SafeLoader
            except Refused as error:
                refused += 1
                print(f"   R4 refused: {file.relative_to(ROOT)}: {error}")
                continue
            same += strict == today
            differ += strict != today
    print(f"R4: {seen} definitions: {same} the same, {differ} differently, {refused} refused")
    marks["R4"] = differ == 0 and refused == 0
    print({k: ("met" if v else "NOT MET") for k, v in sorted(marks.items())})


if __name__ == "__main__":
    main()
