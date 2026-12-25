"""What to do when the console's settings do not fit the file: three candidates, six cases.

Run from the checkout: ``uv run --frozen python docs/plans/flows/spike/settings-fallback/trial.py``.
The thresholds are in THRESHOLDS.md, written and committed before this ran. Nothing here
changes the package: the candidates are functions of this file over the real settings
service, the real encrypted store and the real loader. Every key and secret is made up here.
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from cryptography.fernet import Fernet
from pydantic import ValidationError

from truejoin.adapters.outbound.settings_store.encrypted_json import EncryptedJsonSettingsStore
from truejoin.application.settings import Settings
from truejoin.application.settings_service import SettingsError, SettingsService, _put, value_at
from truejoin.bootstrap import load_settings
from truejoin.domain.settings_catalog import is_dangerous

HASH_SECRET = "sample-hash-secret-0123456789-abcdefghij"
SECRETS = (HASH_SECRET,)
ON = {"settings.masking.enabled": True}


class Refused(Exception):
    """The candidate does not start, and says why."""


@dataclass
class Case:
    name: str
    console: dict[str, Any]
    before: dict[str, Any] = field(default_factory=dict)  # the file while the console is used
    after: dict[str, Any] | None = None  # the file at the restart (None: unchanged)
    other_key: bool = False
    repair: dict[str, Any] = field(default_factory=dict)  # written to the file after a refusal


CASES = [
    Case(
        "D1 the pair",
        {
            **ON,
            "settings.flows.checks.warn_share": 0.6,
            "settings.flows.checks.stop_share": 0.9,
            "settings.flows.min_group": 20,
        },
        after={"settings": {"flows": {"checks": {"stop_share": 0.5}}}},
        repair={"settings": {"flows": {"checks": {"stop_share": 0.5, "warn_share": 0.2}}}},
    ),
    Case(
        "D2 hash secret gone",
        {**ON, "settings.masking.rules": {"tc_no": "hash"}},
        before={"settings": {"masking": {"hash_secret": HASH_SECRET}}},
        after={},
        repair={"settings": {"masking": {"rules": {"tc_no": "last4"}}}},
    ),
    Case(
        "D3 term tool, terms off",
        {**ON, "mcp.tools": ["list_sources", "search_terms"]},
        after={"olap": {"terms": "off"}},
        repair={"olap": {"terms": "off"}, "mcp": {"tools": ["list_sources"]}},
    ),
    Case(
        "D4 nothing changed",
        {
            **ON,
            "settings.flows.checks.warn_share": 0.3,
            "settings.flows.checks.stop_share": 0.6,
        },
    ),
    Case(
        "D5 the file locks, no conflict",
        {**ON, "settings.pagination.max_limit": 50},
        after={"settings": {"pagination": {"max_limit": 80}}},
    ),
    Case("D6 another key", {**ON, "settings.llm.default.api_key": "sample-model-key-000"}, other_key=True),
]


def written(folder: Path, name: str, extra: dict[str, Any]) -> Settings:
    data: dict[str, Any] = {
        "databases": [
            {
                "name": "x",
                "type": "postgresql",
                "host": "127.0.0.1",
                "database": "x",
                "username": "x",
                "password": "sample",
            }
        ],
        "settings": {"settings_store": {"path": str(folder / "settings.json")}},
    }
    for top, block in extra.items():
        for key, value in block.items():
            data.setdefault(top, {})
            if isinstance(value, dict) and isinstance(data[top].get(key), dict):
                data[top][key].update(value)
            else:
                data[top][key] = value
    path = folder / name
    path.write_text(yaml.safe_dump(data))
    return load_settings(str(path), environ={})


def laid(service: SettingsService, left_out: frozenset[str] = frozenset()) -> Settings:
    """What ``merged`` does, leaving ``left_out`` aside; the validation error is not reworded."""
    data = service._file.model_dump()
    for path, setting in service.stored().values.items():
        if path in service._paths and not service.locked_reason(path) and path not in left_out:
            _put(data, path, setting.value)
    return Settings.model_validate(data).with_file_paths(service._file.file_paths)


def at_fault(service: SettingsService, error: ValidationError) -> tuple[list[str], str]:
    """The console's settings under where the validation failed, and what it said."""
    places = [".".join(str(p) for p in item["loc"]) for item in error.errors()]
    held = [
        path
        for path in service.stored().values
        if path in service._paths and not service.locked_reason(path)
    ]
    named = sorted(
        path for path in held if any(not place or path.startswith(place) for place in places)
    )
    said = "; ".join(str(item["msg"]) for item in error.errors())
    return named, said


def f0(service: SettingsService, file: Settings) -> Settings:
    try:
        return service.merged()
    except SettingsError:
        return file


def f1(service: SettingsService, file: Settings) -> Settings:
    try:
        return laid(service)
    except ValidationError as error:
        named, said = at_fault(service, error)
        raise Refused(
            f"the settings kept from the console do not fit the file ({said}): "
            f"{', '.join(named)}. Write the one to change in the file, which then decides."
        ) from None


def f2(service: SettingsService, file: Settings) -> Settings:
    left: set[str] = set()
    for _ in range(20):
        try:
            return laid(service, frozenset(left))
        except ValidationError as error:
            named, said = at_fault(service, error)
            more = [path for path in named if path not in left]
            dangerous = [path for path in more if is_dangerous(path)]
            if not more or dangerous:
                raise Refused(
                    f"the settings kept from the console do not fit the file ({said}): "
                    f"{', '.join(named)}. Write the one to change in the file, which then decides."
                ) from None
            left.update(more)
    raise Refused("no end to what does not fit")


CANDIDATES: dict[str, Callable[[SettingsService, Settings], Settings]] = {
    "F0": f0,
    "F1": f1,
    "F2": f2,
}


def broken(service: SettingsService, got: Settings) -> list[str]:
    """E1: dangerous settings the store holds, the file does not lock, and ``got`` lacks."""
    found = []
    for path, setting in service.stored().values.items():
        if is_dangerous(path) and path in service._paths and not service.locked_reason(path):
            if json.dumps(value_at(got, path), sort_keys=True) != json.dumps(
                setting.value, sort_keys=True
            ):
                found.append(path)
    return sorted(found)


def main() -> None:
    met = {name: {"E1": True, "E2": True, "E3": True, "E4": True} for name in CANDIDATES}
    starts: dict[str, list[str]] = {name: [] for name in CANDIDATES}
    for case in CASES:
        print(f"\n{case.name}")
        for name, candidate in CANDIDATES.items():
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                key = Fernet.generate_key().decode()
                store = EncryptedJsonSettingsStore(folder / "settings.json", key)
                first = SettingsService(store, written(folder, "v1.yaml", case.before))
                _, kept = first.prepare(case.console, list(case.console), "admin", "development")
                first.commit(kept)
                now = written(
                    folder, "v2.yaml", case.before if case.after is None else case.after
                )
                if case.other_key:
                    store = EncryptedJsonSettingsStore(
                        folder / "settings.json", Fernet.generate_key().decode()
                    )
                service = SettingsService(store, now)
                try:
                    got = candidate(service, now)
                except Refused as refusal:
                    said = str(refusal)
                    named = all(p in said for p in at_fault_paths(service))
                    leaked = [s for s in (*SECRETS, "sample-model-key-000") if s in said]
                    met[name]["E3"] &= named and not leaked
                    print(f"  {name}: does not start. {said[:230]}")
                    if case.repair:
                        again = SettingsService(store, written(folder, "v3.yaml", case.repair))
                        try:
                            fixed = candidate(again, again._file)
                            lacks = broken(again, fixed)
                            met[name]["E4"] &= not lacks
                            print(f"      after the file is corrected: starts, E1 lacks {lacks}")
                        except Refused as still:
                            met[name]["E4"] = False
                            print(f"      after the file is corrected: still not ({still})"[:200])
                    continue
                except Exception as error:  # what a candidate did not foresee
                    print(f"  {name}: raises {type(error).__name__}: {str(error)[:150]}")
                    continue
                lacks = broken(service, got)
                met[name]["E1"] &= not lacks
                starts[name].append(case.name[:2])
                if case.name[:2] in ("D4", "D5"):
                    met[name]["E2"] &= got.model_dump() == service.merged().model_dump()
                masking = got.settings.masking.enabled
                print(f"  {name}: starts; masking.enabled {masking}; E1 lacks {lacks}")
    print("\nstarts in:", {name: " ".join(cases) for name, cases in starts.items()})
    for name, marks in met.items():
        print(name, {k: ("met" if v else "NOT MET") for k, v in marks.items()})


def at_fault_paths(service: SettingsService) -> list[str]:
    try:
        laid(service)
    except ValidationError as error:
        return at_fault(service, error)[0]
    return []


if __name__ == "__main__":
    main()
