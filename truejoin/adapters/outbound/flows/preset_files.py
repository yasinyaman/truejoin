"""Presets as YAML files: the ones shipped with the package, and a firm's own in one folder.

A folder is listed and what it holds is compared by name: no name out of a definition is
ever made into a path. Only ``*.yaml`` directly in it is looked at. Nothing is remembered,
so a file edited a moment ago is what the next check reads.

A link is followed as far as it stays in the folder (Kubernetes mounts a ConfigMap as links
within it) and refused when it leads out: what is outside is not the firm's presets.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path

import yaml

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


class PresetFiles:
    """Implements :class:`truejoin.ports.flow_presets.FlowPresets`.

    ``firm`` is a folder that need not be there; none at all when it is empty. ``package``
    stands in for the package's own folder, for a test.
    """

    def __init__(self, firm: str | Path | None, package: Traversable | None = None) -> None:
        self._firm = Path(firm) if firm else None
        self._package = package

    def found(self) -> Presets:
        read: list[Preset] = []
        refused: list[RefusedFile] = []
        for origin, listed in (("package", self._packaged), ("firm", self._firms)):
            _gather(origin, listed, read, refused)  # type: ignore[arg-type]
        return Presets.gathered(read, refused)

    def _packaged(self) -> Iterator[tuple[str, Callable[[], str]]]:
        folder = self._package if self._package is not None else resources.files(_PACKAGE)
        for entry in sorted(folder.iterdir(), key=lambda one: one.name):
            yield entry.name, lambda entry=entry: entry.read_text(encoding="utf-8")  # type: ignore[misc]

    def _firms(self) -> Iterator[tuple[str, Callable[[], str]]]:
        folder = self._firm
        if folder is None:
            return
        try:
            names = sorted(os.listdir(folder))
        except FileNotFoundError:
            return
        for name in names:
            yield name, lambda name=name: _within(folder, name)  # type: ignore[misc]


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
    except OSError as error:
        refused.append(RefusedFile(origin, "", f"the folder cannot be read ({_kind(error)})"))


def _preset(name: str, origin: Origin, text: Callable[[], str]) -> Preset:
    if not is_preset_name(name):
        raise PresetError(no_name(name))
    try:
        written = yaml.safe_load(text())
    except PresetError:
        raise
    except Exception as error:  # whatever a file somebody wrote may bring about
        raise PresetError(f"cannot be read ({_kind(error)})") from None
    return preset_in(written, name, origin)


def _within(folder: Path, name: str) -> str:
    """The text of a file listed in ``folder``.

    Raises:
        PresetError: It is a link that leads out, or no plain file: a pipe would be waited for.
    """
    real = (folder / name).resolve(strict=True)
    if not real.is_relative_to(folder.resolve()):
        raise PresetError("is a link to outside the folder, which is not followed")
    if not real.is_file():
        raise PresetError("cannot be read: it is no file")
    return real.read_text(encoding="utf-8")


def _kind(error: Exception) -> str:
    """What went wrong, without the path or the text an error quotes."""
    return (isinstance(error, OSError) and error.strerror) or type(error).__name__
