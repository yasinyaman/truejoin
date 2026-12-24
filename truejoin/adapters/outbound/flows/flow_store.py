"""Certified flows as files in one folder.

One YAML file per flow, named after what it follows and its definition, so the
same flow certified twice is one file, and so is one whose stages were only
moved on the screen. A file is written whole beside its place and moved into
it, so a reader never sees half of one. A name is only ever one this module
made: nothing outside the folder can be named, and a file somebody else put in
it under a name of their own is no kept flow.

A definition is no secret, and the command that keeps one and the server that
serves it may be two users of the system: a file is as readable as the
process's umask makes any other.
"""

from __future__ import annotations

import logging
import math
import os
import re
import secrets
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
from truejoin.adapters.outbound.flows.yaml_text import read_no_key_twice
from truejoin.domain.dashboards.fingerprint import Fingerprint
from truejoin.domain.flows.flow import Flow
from truejoin.domain.flows.passed import PassedBy, passed_in
from truejoin.domain.flows.presets import are_sources
from truejoin.domain.flows.rules import shown
from truejoin.ports.flow_store import FlowStoreError, StoredFlow

logger = logging.getLogger(__name__)

STORED_FORMAT = "truejoin-stored-flow/0"
_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,120}$")
_NOT_NAME = re.compile(r"[^a-z0-9]+")


def name_of(flow: Flow) -> str:
    """A file name for ``flow``: its dialect, the table it follows and its definition.

    Not the flow's own name, which is no part of what was certified: renamed,
    it is the same flow.
    """
    followed = flow.objects[flow.follows].table
    table = _NOT_NAME.sub("-", followed.lower()).strip("-")[:60] or "table"
    return f"{flow.dialect}-{table}-{flow.digest}"


def _with_places(flow: Flow) -> Flow:
    """``flow`` without the positions that are none, a stage's or a place's: a file may say
    ``.nan``."""
    layout = flow.layout
    finite = {
        part: {name: at for name, at in positions.items() if all(map(math.isfinite, at))}
        for part, positions in (
            ("positions", layout.positions),
            ("place_positions", layout.place_positions),
        )
    }
    return flow.model_copy(update={"layout": layout.model_copy(update=finite)})


class FileFlowStore:
    """Implements :class:`truejoin.ports.flow_store.FlowStore`."""

    def __init__(self, folder: str | Path) -> None:
        self._folder = Path(folder)
        #: Files said to be none of the store's, so that each is said once.
        self._strays: set[str] = set()

    def _path(self, name: str) -> Path:
        if not _NAME.fullmatch(name):
            raise FlowStoreError(f"'{name}' is not the name of a stored flow")
        return self._folder / f"{name}.yaml"

    def save(
        self,
        flow: Flow,
        fingerprint: Fingerprint,
        now: datetime,
        rules_from: Mapping[str, str] | None = None,
        passed_by: PassedBy | None = None,
    ) -> StoredFlow:
        if flow.status != "certified":
            raise FlowStoreError("only a certified flow is kept")
        name = name_of(flow)
        self._refuse_another(name, flow)
        content = {
            "format": STORED_FORMAT,
            "fingerprint": {"needed": fingerprint.needed, "whole": fingerprint.whole},
            "saved_at": now.isoformat(),
            **({} if rules_from is None else {"rules_from": dict(rules_from)}),
            **({} if passed_by is None else {"passed_by": passed_by.written()}),
            "flow": yaml.safe_load(write_flow(flow)),
        }
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            temporary = self._folder / f".writing-{secrets.token_hex(8)}.yaml"
            # Not mkstemp, whose files only this user may read.
            handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
            try:
                with os.fdopen(handle, "w", encoding="utf-8") as file:
                    yaml.safe_dump(content, file, allow_unicode=True, sort_keys=False)
                os.replace(temporary, self._path(name))
            except BaseException:
                temporary.unlink(missing_ok=True)
                raise
        except OSError as error:
            raise FlowStoreError(f"the flow could not be written: {error.strerror}") from None
        return StoredFlow(name, flow, fingerprint, now, rules_from, passed_by)

    def _refuse_another(self, name: str, flow: Flow) -> None:
        """Refuse to write ``flow`` over the file of another definition.

        A name holds twelve characters of the digest, which two definitions can share. What a
        file was certified as is what counts: one changed by hand since, or that cannot be
        read, is written anew.
        """
        try:
            kept = self._read(self._path(name)).flow
        except FlowStoreError:  # none, or nothing that can be told
            return
        certified = kept.certification
        if certified is not None and certified.definition != flow.definition:
            raise FlowStoreError(
                f"{name}.yaml keeps another flow, {shown(kept.name)}, whose definition is not "
                "this one though both digests start the same: it is not replaced, and this "
                "one is not kept"
            )

    def _read(self, path: Path) -> StoredFlow:
        try:
            content: Any = read_no_key_twice(path.read_text(encoding="utf-8"))
            if not isinstance(content, dict) or content.get("format") != STORED_FORMAT:
                raise ValueError(f"not a {STORED_FORMAT} file")
            flow = read_flow(
                yaml.safe_dump(content["flow"], allow_unicode=True, sort_keys=False), str(path)
            )
            marks = content["fingerprint"]
            rules_from = content.get("rules_from")
            saved_at = datetime.fromisoformat(str(content["saved_at"]))
            if saved_at.utcoffset() is None:
                raise ValueError("saved_at has no offset")
            return StoredFlow(
                name=path.stem,
                flow=_with_places(flow),
                fingerprint=Fingerprint(str(marks["needed"]), str(marks["whole"])),
                saved_at=saved_at,
                rules_from=rules_from if are_sources(rules_from) else None,
                passed_by=passed_in(content.get("passed_by")),
            )
        except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as error:
            raise FlowStoreError(f"{path.name} cannot be read: {error}") from None
        except Exception as error:  # whatever a file somebody wrote may bring about
            kind = type(error).__name__
            raise FlowStoreError(f"{path.name} cannot be read ({kind})") from None

    def all(self) -> list[StoredFlow]:
        # A file edited by hand into a draft is not something that was approved.
        return [stored for stored in self._files() if stored.flow.status == "certified"]

    def altered(self) -> list[StoredFlow]:
        return [stored for stored in self._files() if stored.flow.status != "certified"]

    def _files(self) -> list[StoredFlow]:
        """Every file that reads as a kept flow, newest first."""
        if not self._folder.is_dir():
            return []
        found = []
        for path in sorted(self._folder.glob("*.yaml")):
            if path.name.startswith("."):
                continue
            if not _NAME.fullmatch(path.stem):
                if path.name not in self._strays:
                    self._strays.add(path.name)
                    logger.warning("Not a kept flow, not named by the store: %r", path.name)
                continue
            try:
                found.append(self._read(path))
            except FlowStoreError as error:
                logger.warning("Stored flow skipped: %s", error)
        return sorted(found, key=lambda stored: stored.saved_at, reverse=True)

    def get(self, name: str) -> StoredFlow:
        path = self._path(name)
        if not path.is_file():
            raise FlowStoreError(f"no stored flow named '{name}'")
        return self._read(path)

    def remove(self, name: str) -> bool:
        path = self._path(name)
        if not path.is_file():
            return False
        try:
            path.unlink()
        except OSError as error:
            raise FlowStoreError(f"'{name}' could not be removed: {error.strerror}") from None
        return True
