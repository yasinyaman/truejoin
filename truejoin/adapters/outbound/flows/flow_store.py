"""Certified flows as files in one folder.

One YAML file per flow, named after what it follows and its definition, so the
same flow certified twice is one file, and so is one whose stages were only
moved on the screen. A file is written whole beside its place and moved into
it, so a reader never sees half of one. A name is only ever one this module
made: nothing outside the folder can be named, and a file somebody else put in
it under a name of their own is no kept flow.

Where a person has put things since is in a file of its own beside the flow's,
``<name>.layout.json``, and laid over the certified positions when the flow is
read. The certified file is not written for it. It is display: whatever is in it, the
flow beside it stays what was certified. Without its flow nothing reads it.

A definition is no secret, and the command that keeps one and the server that
serves it may be two users of the system: a file is as readable as the
process's umask makes any other.

A file is read each time it is asked for, since another process may have certified, removed or
changed it, and made sense of only when its bytes are not those of the last time: that is
what takes long. What is given is shared by whoever asked, and is not to be changed.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import threading
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import IO, Any

import yaml

from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
from truejoin.adapters.outbound.flows.yaml_text import read_no_key_twice
from truejoin.domain.dashboards.fingerprint import Fingerprint
from truejoin.domain.flows.flow import Flow
from truejoin.domain.flows.layout import Position, within_reach
from truejoin.domain.flows.passed import PassedBy, passed_in
from truejoin.domain.flows.presets import are_sources
from truejoin.domain.flows.rules import shown
from truejoin.ports.flow_store import FlowStoreError, StoredFlow

logger = logging.getLogger(__name__)

STORED_FORMAT = "truejoin-stored-flow/0"
LAYOUT_FORMAT = "truejoin-flow-layout/0"
#: How much of a file of saved positions is read, and how much of one is written.
LAYOUT_BYTES = 64 * 1024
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
    """``flow`` without the positions it cannot be drawn by, a stage's or a place's: a file may
    say ``.nan``, and one certified before they were held to a reach may say ``1e13``."""
    layout = flow.layout
    usable = {
        part: {name: at for name, at in positions.items() if within_reach(at)}
        for part, positions in (
            ("positions", layout.positions),
            ("place_positions", layout.place_positions),
        )
    }
    return flow.model_copy(update={"layout": layout.model_copy(update=usable)})


#: Positions of stages, and of places, by their names; under the names a layout has for them.
_Drawn = dict[str, dict[str, Position]]


def _usable(flow: Flow, content: Any) -> tuple[_Drawn, bool]:
    """The positions ``content`` says that ``flow`` can be drawn by, and whether that is all
    it says."""
    names = {
        "positions": set(flow.stands_in("stage")),
        "place_positions": set(flow.places) if flow.says_places else set[str](),
    }
    if not isinstance(content, dict):
        return {part: {} for part in names}, False
    drawn, whole = _Drawn(), True
    for part, known in names.items():
        said = content.get(part, {})
        whole = whole and isinstance(said, dict)
        said = said if isinstance(said, dict) else {}
        drawn[part] = {
            name: (float(at[0]), float(at[1]))
            for name, at in said.items()
            if name in known and _is_position(at)
        }
        whole = whole and len(drawn[part]) == len(said)
    return drawn, whole


def _is_position(at: Any) -> bool:
    return (
        isinstance(at, list | tuple)
        and len(at) == 2
        # By its type: True is 1 to Python.
        and all(type(number) in (int, float) for number in at)
        and within_reach((at[0], at[1]))
    )


def _over(flow: Flow, drawn: _Drawn) -> Flow:
    """``flow`` with the positions ``drawn`` laid over its own."""
    layout = flow.layout
    laid = {part: {**getattr(layout, part), **positions} for part, positions in drawn.items()}
    return flow.model_copy(update={"layout": layout.model_copy(update=laid)})


class FileFlowStore:
    """Implements :class:`truejoin.ports.flow_store.FlowStore`."""

    def __init__(self, folder: str | Path) -> None:
        self._folder = Path(folder)
        #: Files said to be none of the store's, so that each is said once.
        self._strays: set[str] = set()
        #: Files said to hold positions that cannot be used, a flow's own or those saved
        #: beside it, each once.
        self._unusable: set[str] = set()
        #: What each file was read as, by its name, beside the bytes it was read from.
        self._read_as: dict[str, tuple[bytes, StoredFlow]] = {}
        #: Held while anything is written: saving positions reads, merges and writes. Another
        #: process has its own.
        self._writing = threading.Lock()
        #: Held while one file is made sense of, inside ``_writing`` where both are.
        self._making = threading.Lock()

    def _path(self, name: str) -> Path:
        if not _NAME.fullmatch(name):
            raise FlowStoreError(f"'{name}' is not the name of a stored flow")
        return self._folder / f"{name}.yaml"

    def _beside(self, name: str) -> Path:
        """Where the positions saved of the flow ``name`` are: no name of a kept flow's file."""
        return self._path(name).with_name(f"{name}.layout.json")

    def _write(self, path: Path, fill: Callable[[IO[str]], object]) -> None:
        """Write ``path`` whole beside its place, and move it there."""
        self._folder.mkdir(parents=True, exist_ok=True)
        temporary = self._folder / f".writing-{secrets.token_hex(8)}{path.suffix}"
        # Not mkstemp, whose files only this user may read.
        handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                fill(file)
            os.replace(temporary, path)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise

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
        content = {
            "format": STORED_FORMAT,
            "fingerprint": {"needed": fingerprint.needed, "whole": fingerprint.whole},
            "saved_at": now.isoformat(),
            **({} if rules_from is None else {"rules_from": dict(rules_from)}),
            **({} if passed_by is None else {"passed_by": passed_by.written()}),
            "flow": yaml.safe_load(write_flow(flow)),
        }

        def fill(file: IO[str]) -> None:
            yaml.safe_dump(content, file, allow_unicode=True, sort_keys=False)

        with self._writing:
            self._refuse_another(name, flow)
            try:
                self._write(self._path(name), fill)
            except OSError as error:
                raise FlowStoreError(f"the flow could not be written: {error.strerror}") from None
            self._forget_beside(name)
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
        """What ``path`` says now; made sense of again only when its bytes changed."""
        try:
            raw = path.read_bytes()
        except OSError as error:
            self._read_as.pop(path.name, None)
            raise FlowStoreError(f"{path.name} cannot be read: {error}") from None
        with self._making:  # another that reads it now has made it by the time this one looks
            before = self._read_as.get(path.name)
            if before is not None and before[0] == raw:
                return before[1]
            self._read_as.pop(path.name, None)
            stored = self._made_sense_of(path, raw)
            self._read_as[path.name] = (raw, stored)
            return stored

    def _made_sense_of(self, path: Path, raw: bytes) -> StoredFlow:
        try:
            content: Any = read_no_key_twice(raw.decode("utf-8"))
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
            drawable = _with_places(flow)
            if drawable.layout != flow.layout:
                self._say_unusable(path)
            return StoredFlow(
                name=path.stem,
                flow=drawable,
                fingerprint=Fingerprint(str(marks["needed"]), str(marks["whole"])),
                saved_at=saved_at,
                rules_from=rules_from if are_sources(rules_from) else None,
                passed_by=passed_in(content.get("passed_by")),
            )
        except (ValueError, KeyError, TypeError, yaml.YAMLError) as error:
            raise FlowStoreError(f"{path.name} cannot be read: {error}") from None
        except Exception as error:  # whatever a file somebody wrote may bring about
            kind = type(error).__name__
            raise FlowStoreError(f"{path.name} cannot be read ({kind})") from None

    def _drawn(self, stored: StoredFlow) -> StoredFlow:
        """``stored`` with what was saved since of where it is drawn."""
        saved = self._saved(stored)
        return replace(stored, flow=_over(stored.flow, saved)) if any(saved.values()) else stored

    def _saved(self, stored: StoredFlow) -> _Drawn:
        """The positions saved of ``stored`` that can be used; a file with others is said once."""
        path, content = self._beside(stored.name), None
        try:
            with path.open("rb") as file:
                raw = file.read(LAYOUT_BYTES + 1)
            if len(raw) <= LAYOUT_BYTES:
                content = json.loads(raw)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, RecursionError):
            pass
        if isinstance(content, dict) and content.get("format") != LAYOUT_FORMAT:
            content = None
        saved, whole = _usable(stored.flow, content)
        if not whole:
            self._say_unusable(path)
        return saved

    def _say_unusable(self, path: Path) -> None:
        if path.name not in self._unusable:
            self._unusable.add(path.name)
            logger.warning("Positions that cannot be used are left out: %r", path.name)

    def redraw(
        self,
        name: str,
        positions: Mapping[str, Position],
        place_positions: Mapping[str, Position],
        now: datetime,
        judge: Callable[[Flow], None] | None = None,
    ) -> StoredFlow:
        path = self._path(name)
        with self._writing:
            stored = self._kept(name)
            if stored.flow.status != "certified":
                raise FlowStoreError(f"{path.name} was changed by hand: it is no certified flow")
            said, whole = _usable(
                stored.flow,
                {"positions": dict(positions), "place_positions": dict(place_positions)},
            )
            if not whole:
                raise FlowStoreError("a position is said that cannot be used")
            before = self._saved(stored)
            if judge is not None:
                judge(_over(stored.flow, before))
            drawn = {part: {**before.get(part, {}), **said[part]} for part in said}
            text = json.dumps(
                {"format": LAYOUT_FORMAT, "saved_at": now.isoformat(), **drawn}, ensure_ascii=False
            )
            if len(text.encode("utf-8")) > LAYOUT_BYTES:
                raise FlowStoreError("the positions could not be written: they are too many")
            try:
                self._write(self._beside(name), lambda file: file.write(text))
            except OSError as error:
                raise FlowStoreError(
                    f"the positions could not be written: {error.strerror}"
                ) from None
            # Another process may have certified another flow of the name meanwhile and removed
            # this one. It removes the flow's file first and the one beside it then, so one of
            # the two finds what was just written.
            if not path.is_file():
                self._forget_beside(name)
                raise FlowStoreError(f"no stored flow named '{name}' any more")
        return replace(stored, flow=_over(stored.flow, drawn))

    def as_certified(self, name: str) -> bool:
        path = self._beside(name)
        with self._writing:
            try:
                path.unlink()
            except FileNotFoundError:
                return False
            except OSError as error:
                raise FlowStoreError(
                    f"the positions saved of '{name}' could not be removed: {error.strerror}"
                ) from None
        return True

    def _forget_beside(self, name: str) -> None:
        """Remove what was saved beside a flow that is certified anew or gone: that has taken
        effect by now, so a file that stays is told in the log and not raised."""
        path = self._beside(name)
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            logger.warning("%r could not be removed: %s", path.name, error.strerror)

    def all(self) -> list[StoredFlow]:
        # A file edited by hand into a draft is not something that was approved.
        return [stored for stored in self._files() if stored.flow.status == "certified"]

    def altered(self) -> list[StoredFlow]:
        return [stored for stored in self._files() if stored.flow.status != "certified"]

    def _files(self) -> list[StoredFlow]:
        """Every file that reads as a kept flow, newest first."""
        paths = sorted(self._folder.glob("*.yaml")) if self._folder.is_dir() else []
        for gone in set(self._read_as) - {path.name for path in paths}:
            self._read_as.pop(gone, None)
        found = []
        for path in paths:
            if path.name.startswith("."):
                continue
            if not _NAME.fullmatch(path.stem):
                if path.name not in self._strays:
                    self._strays.add(path.name)
                    logger.warning("Not a kept flow, not named by the store: %r", path.name)
                continue
            try:
                found.append(self._drawn(self._read(path)))
            except FlowStoreError as error:
                logger.warning("Stored flow skipped: %s", error)
        return sorted(found, key=lambda stored: stored.saved_at, reverse=True)

    def get(self, name: str) -> StoredFlow:
        return self._drawn(self._kept(name))

    def _kept(self, name: str) -> StoredFlow:
        """The flow as its own file has it."""
        path = self._path(name)
        if not path.is_file():
            raise FlowStoreError(f"no stored flow named '{name}'")
        return self._read(path)

    def remove(self, name: str) -> bool:
        path = self._path(name)
        with self._writing:
            if not path.is_file():
                return False
            try:
                path.unlink()
            except OSError as error:
                raise FlowStoreError(f"'{name}' could not be removed: {error.strerror}") from None
            self._forget_beside(name)
        return True
