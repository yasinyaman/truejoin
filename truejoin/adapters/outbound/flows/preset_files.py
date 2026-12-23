"""Presets as YAML files: the ones shipped with the package, and a firm's own in one folder.

A folder is listed and what it holds is compared by name: no name out of a definition is
ever made into a path. Only ``*.yaml`` directly in it is looked at. Nothing is remembered,
so a file edited a moment ago is what the next check reads.

Whoever may write in the firm's folder is not thereby one who may read what this process
can. A link is followed when it ends in the folder (Kubernetes mounts a ConfigMap as links
within it); nothing outside is ever looked at, and every other link gets the same words, so
that none tells whether a path is there. What was judged is what is read: the file is opened
from the folder down, following no link, and read from what was opened. That last takes calls
Windows has not: there a file swapped for a link after it was judged is followed, and all the
rest holds.

A file is small and plain (:mod:`~truejoin.adapters.outbound.flows.yaml_text`), and whatever
else it brings about is its own refusal and takes no other preset down.
"""

from __future__ import annotations

import errno
import os
import stat
from collections.abc import Callable, Iterator
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any, BinaryIO

from truejoin.adapters.outbound.flows.yaml_text import YamlRefused, read_plain
from truejoin.domain.flows.presets import (
    Origin,
    Preset,
    PresetError,
    Presets,
    RefusedFile,
    is_preset_name,
    no_name,
    preset_in,
)

_PACKAGE = "truejoin.adapters.outbound.flows.presets"
_ENDING = ".yaml"
#: How much of a file is read. The largest that ships is under 500 bytes.
_MOST_BYTES = 64 * 1024
#: How many links one file may stand behind; a loop ends here.
_MOST_LINKS = 40
_LEADS_OUT = "cannot be read: it is a link that leads nowhere or outside the folder"
_NO_FILE = "cannot be read: it is no file"

#: Opens the file some steps below a folder, both judged already, and gives its descriptor.
Opener = Callable[[Path, tuple[str, ...]], int]


class PresetFiles:
    """Implements :class:`truejoin.ports.flow_presets.FlowPresets`.

    ``firm`` is a folder that need not be there; none at all when it is empty. ``package``
    stands in for the package's own folder, for a test, and ``opener`` for what this system
    opens the firm's files with. The package's are nobody's to swap, and are opened as any.
    """

    def __init__(
        self,
        firm: str | Path | None,
        package: Traversable | None = None,
        opener: Opener | None = None,
    ) -> None:
        self._firm = Path(firm) if firm else None
        self._package = package
        self._opener = opener or _OPENER

    def found(self) -> Presets:
        read: list[Preset] = []
        refused: list[RefusedFile] = []
        for origin, listed in (("package", self._packaged), ("firm", self._firms)):
            _gather(origin, listed, read, refused)  # type: ignore[arg-type]
            if origin == "package" and not (read or refused):
                why = "the folder holds no preset, and the package has some"
                refused.append(RefusedFile("package", "", why))
        return Presets.gathered(read, refused)

    def _packaged(self) -> Iterator[tuple[str, Callable[[], str]]]:
        folder = self._package if self._package is not None else resources.files(_PACKAGE)
        for entry in sorted(folder.iterdir(), key=lambda one: one.name):
            yield entry.name, lambda entry=entry: _text_of(entry.open("rb"))  # type: ignore[misc]

    def _firms(self) -> Iterator[tuple[str, Callable[[], str]]]:
        folder = self._firm
        if folder is None:
            return
        try:
            names = sorted(os.listdir(folder))
        except FileNotFoundError:
            return
        for name in names:
            yield name, lambda name=name: _within(folder, name, self._opener)  # type: ignore[misc]


def _gather(
    origin: Origin,
    listed: Callable[[], Iterator[tuple[str, Callable[[], str]]]],
    read: list[Preset],
    refused: list[RefusedFile],
) -> None:
    """Every preset of one folder, and what cannot be one: each file is read on its own."""
    try:
        for file, text in listed():
            if file.endswith(_ENDING):
                try:
                    read.append(_preset(file.removesuffix(_ENDING), origin, text))
                except PresetError as error:
                    refused.append(RefusedFile(origin, file, str(error)))
    except Exception as error:  # OSError, or no such package: an import says no more
        refused.append(RefusedFile(origin, "", f"the folder cannot be read ({_kind(error)})"))


def _preset(name: str, origin: Origin, text: Callable[[], str]) -> Preset:
    if not is_preset_name(name):
        raise PresetError(no_name(name))
    try:
        return preset_in(read_plain(text()), name, origin)
    except PresetError:
        raise
    except YamlRefused as error:
        raise PresetError(str(error)) from None
    except Exception as error:  # whatever a file somebody wrote may bring about
        raise PresetError(f"cannot be read ({_kind(error)})") from None


def _text_of(file: BinaryIO) -> str:
    """The text of an open file, which is closed.

    Raises:
        PresetError: It is larger than a preset is. The rest is not read.
    """
    with file:
        raw = file.read(_MOST_BYTES + 1)
    if len(raw) > _MOST_BYTES:
        raise PresetError(f"is larger than {_MOST_BYTES // 1024} kB, which no preset is")
    return raw.decode("utf-8")


def _within(folder: Path, name: str, opener: Opener) -> str:
    """The text of a file listed in ``folder``.

    Raises:
        PresetError: It is a link that does not end in the folder, or no plain file: a pipe
            would be waited for.
    """
    root = folder.resolve()
    place, linked = _followed(root, folder.absolute(), name)
    try:
        opened = opener(root, place.relative_to(root).parts)
    except OSError as error:
        became_a_link = error.errno in (errno.ELOOP, errno.ENOTDIR)
        if became_a_link or (linked and error.errno == errno.ENOENT):
            raise PresetError(_LEADS_OUT) from None
        raise
    if not stat.S_ISREG(os.fstat(opened).st_mode):
        os.close(opened)
        raise PresetError(_NO_FILE)
    return _text_of(os.fdopen(opened, "rb"))


def _followed(root: Path, spelled: Path, name: str) -> tuple[Path, bool]:
    """Where ``name`` in ``root`` leads, and whether through a link.

    ``spelled`` is the folder as it was configured, which may be through links of its own.
    Each step is read from the folder alone. A step outside it is only written down, since a
    link may come back in, and never looked at: whether it did would tell what is there.

    Raises:
        PresetError: It does not end in the folder.
    """
    at, ahead, links = root, [name], 0
    while ahead:
        step = ahead.pop()
        if step == os.pardir:
            at = at.parent
            continue
        at = at / step
        if at == spelled:
            at = root
        if at == root or not at.is_relative_to(root):
            continue
        try:
            target = Path(os.readlink(at))
        except OSError:  # no link, or not there: opening it tells
            continue
        links += 1
        if links > _MOST_LINKS:
            raise PresetError(_LEADS_OUT)
        at = Path(target.anchor) if target.is_absolute() else at.parent
        ahead += reversed(target.parts[1:] if target.is_absolute() else target.parts)
    if at == root or not at.is_relative_to(root):
        raise PresetError(_LEADS_OUT)
    return at, links > 0


def _opener_of(system: Any) -> Opener:
    """The careful opener where ``system`` (the module ``os``) has all it uses."""
    flags = ("O_NOFOLLOW", "O_DIRECTORY", "O_NONBLOCK")
    careful = all(hasattr(system, flag) for flag in flags) and system.open in system.supports_dir_fd
    return _open_below if careful else _open_plainly


def _open_plainly(root: Path, steps: tuple[str, ...]) -> int:
    """As :func:`_open_below`, with what every system has: a step that has become a link since
    it was judged is followed.

    Raises:
        PresetError: It is no file. Asked before it is opened: a pipe would be waited for, and
            Windows does not open a folder.
    """
    place = root.joinpath(*steps)
    if not stat.S_ISREG(os.lstat(place).st_mode):
        raise PresetError(_NO_FILE)
    # Windows reads a file as text, and to the first Ctrl-Z, unless told otherwise.
    return os.open(place, os.O_RDONLY | getattr(os, "O_BINARY", 0))


def _open_below(root: Path, steps: tuple[str, ...]) -> int:
    """A descriptor of the file ``steps`` below ``root``. No step may be a link by now."""
    at = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    for number, step in enumerate(steps, 1):
        # Not waiting: a pipe with no writer would never open.
        kind = os.O_NONBLOCK if number == len(steps) else os.O_DIRECTORY
        try:
            below = os.open(step, os.O_RDONLY | os.O_NOFOLLOW | kind, dir_fd=at)
        finally:
            os.close(at)
        at = below
    return at


#: Decided once, when this is loaded.
_OPENER = _opener_of(os)


def _kind(error: Exception) -> str:
    """What went wrong, without the path or the text an error quotes."""
    return (isinstance(error, OSError) and error.strerror) or type(error).__name__
