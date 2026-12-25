"""Certified profiles as files in one folder.

One YAML file per profile, named after what it reads and its definition, so
the same profile certified twice is one file. A file is written whole beside
its place and moved into it, so a reader never sees half of one. A name is
only ever one this module made: nothing outside the folder can be named.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import tempfile
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from truejoin.adapters.outbound.dashboards.profile_files import read_profile, write_profile
from truejoin.domain.dashboards.fingerprint import Fingerprint
from truejoin.domain.dashboards.profile import Profile
from truejoin.domain.dashboards.questions import Answered, Unanswered
from truejoin.ports.profile_store import ProfileStoreError, StoredProfile

logger = logging.getLogger(__name__)

STORED_FORMAT = "truejoin-stored-profile/0"
_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,120}$")
_NOT_NAME = re.compile(r"[^a-z0-9]+")


def name_of(profile: Profile) -> str:
    """A file name for ``profile``: its dialect, its fact table, its definition and its
    plan's name, so two dashboards over one definition are two files."""
    table = _NOT_NAME.sub("-", profile.fact.table.lower()).strip("-")[:60] or "table"
    name = f"{profile.dialect}-{table}-{profile.digest}"
    if not profile.plan_name:
        return name
    # The name's letters may not be a file's: its digest tells two alike ones apart.
    mark = hashlib.sha256(profile.plan_name.encode("utf-8")).hexdigest()[:6]
    slug = _NOT_NAME.sub("-", profile.plan_name.lower()).strip("-")[:20].strip("-")
    return "-".join(part for part in (name, slug, mark) if part)


class FileProfileStore:
    """Implements :class:`truejoin.ports.profile_store.ProfileStore`."""

    def __init__(self, folder: str | Path) -> None:
        self._folder = Path(folder)

    def _path(self, name: str) -> Path:
        if not _NAME.fullmatch(name):
            raise ProfileStoreError(f"'{name}' is not the name of a stored profile")
        return self._folder / f"{name}.yaml"

    def save(
        self,
        profile: Profile,
        fingerprint: Fingerprint,
        now: datetime,
        answers: Sequence[Answered] = (),
    ) -> StoredProfile:
        if profile.status != "certified":
            raise ProfileStoreError("only a certified profile is kept")
        name = name_of(profile)
        content = {
            "format": STORED_FORMAT,
            "fingerprint": {"needed": fingerprint.needed, "whole": fingerprint.whole},
            "saved_at": now.isoformat(),
            "profile": yaml.safe_load(write_profile(profile)),
            "answers": [
                {
                    **asdict(a),
                    "labels": list(a.labels),
                    "unanswered": [asdict(u) for u in a.unanswered],
                }
                for a in answers
            ],
        }
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            handle, temporary = tempfile.mkstemp(
                dir=self._folder, prefix=".writing-", suffix=".yaml"
            )
            try:
                with os.fdopen(handle, "w", encoding="utf-8") as file:
                    yaml.safe_dump(content, file, allow_unicode=True, sort_keys=False)
                os.replace(temporary, self._path(name))
            except BaseException:
                Path(temporary).unlink(missing_ok=True)
                raise
        except OSError as error:
            raise ProfileStoreError(f"the profile could not be written: {error.strerror}") from None
        return StoredProfile(name, profile, fingerprint, now, tuple(answers))

    def _read(self, path: Path) -> StoredProfile:
        try:
            content: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(content, dict) or content.get("format") != STORED_FORMAT:
                raise ValueError(f"not a {STORED_FORMAT} file")
            profile = read_profile(
                yaml.safe_dump(content["profile"], allow_unicode=True), str(path)
            )
            marks = content["fingerprint"]
            saved_at = datetime.fromisoformat(str(content["saved_at"]))
            if saved_at.utcoffset() is None:  # it could not be ordered among the others
                raise ValueError("saved_at has no offset")
            return StoredProfile(
                name=path.stem,
                profile=profile,
                fingerprint=Fingerprint(str(marks["needed"]), str(marks["whole"])),
                saved_at=saved_at,
                answers=tuple(
                    Answered(
                        str(a["about"]),
                        str(a["ask"]),
                        int(a["choices"]),
                        tuple(str(label) for label in a["labels"]),
                        str(a.get("need") or ""),
                        tuple(
                            Unanswered(**{key: str(said) for key, said in u.items()})
                            for u in a.get("unanswered") or ()
                        ),
                    )
                    for a in content.get("answers") or ()
                ),
            )
        except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as error:
            raise ProfileStoreError(f"{path.name} cannot be read: {error}") from None

    def all(self) -> list[StoredProfile]:
        if not self._folder.is_dir():
            return []
        found = []
        for path in sorted(self._folder.glob("*.yaml")):
            if path.name.startswith("."):
                continue
            try:
                stored = self._read(path)
            except ProfileStoreError as error:
                logger.warning("Stored profile skipped: %s", error)
                continue
            # A file edited by hand into a draft is not something that was approved.
            if stored.profile.status == "certified":
                found.append(stored)
        return sorted(found, key=lambda stored: stored.saved_at, reverse=True)

    def get(self, name: str) -> StoredProfile:
        path = self._path(name)
        if not path.is_file():
            raise ProfileStoreError(f"no stored profile named '{name}'")
        return self._read(path)

    def remove(self, name: str) -> bool:
        path = self._path(name)
        if not path.is_file():
            return False
        path.unlink()
        return True
