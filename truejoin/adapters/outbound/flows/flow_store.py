"""Certified flows as files in one folder.

One YAML file per flow, named after what it follows and its definition, so the
same flow certified twice is one file, and so is one whose stages were only
moved on the screen. A file is written whole beside its place and moved into
it, so a reader never sees half of one. A name is only ever one this module
made: nothing outside the folder can be named.
"""

from __future__ import annotations

import logging
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
from truejoin.domain.dashboards.fingerprint import Fingerprint
from truejoin.domain.flows.flow import Flow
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


class FileFlowStore:
    """Implements :class:`truejoin.ports.flow_store.FlowStore`."""

    def __init__(self, folder: str | Path) -> None:
        self._folder = Path(folder)

    def _path(self, name: str) -> Path:
        if not _NAME.fullmatch(name):
            raise FlowStoreError(f"'{name}' is not the name of a stored flow")
        return self._folder / f"{name}.yaml"

    def save(self, flow: Flow, fingerprint: Fingerprint, now: datetime) -> StoredFlow:
        if flow.status != "certified":
            raise FlowStoreError("only a certified flow is kept")
        name = name_of(flow)
        content = {
            "format": STORED_FORMAT,
            "fingerprint": {"needed": fingerprint.needed, "whole": fingerprint.whole},
            "saved_at": now.isoformat(),
            "flow": yaml.safe_load(write_flow(flow)),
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
            raise FlowStoreError(f"the flow could not be written: {error.strerror}") from None
        return StoredFlow(name, flow, fingerprint, now)

    def _read(self, path: Path) -> StoredFlow:
        try:
            content: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(content, dict) or content.get("format") != STORED_FORMAT:
                raise ValueError(f"not a {STORED_FORMAT} file")
            flow = read_flow(
                yaml.safe_dump(content["flow"], allow_unicode=True, sort_keys=False), str(path)
            )
            marks = content["fingerprint"]
            return StoredFlow(
                name=path.stem,
                flow=flow,
                fingerprint=Fingerprint(str(marks["needed"]), str(marks["whole"])),
                saved_at=datetime.fromisoformat(str(content["saved_at"])),
            )
        except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as error:
            raise FlowStoreError(f"{path.name} cannot be read: {error}") from None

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
