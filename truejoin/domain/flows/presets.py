"""Presets: named sets of counting rules a flow's definition may start from.

A preset says some of the rules (``domain/flows/rules.py``), and may rest on one other
(``extends``). Those of the package and those of the firm are one set of names, and a name
of the package's is not the firm's to give: it has to mean one thing. What cannot be used
is kept with the reason, so that whoever names it hears that and not that there is none,
and takes nothing else down.

The order is the defaults, the preset a chain rests on and then each on top of it, the
definition. Where a value came from is the **last** of them that says it, also when it
says what the one before did.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from truejoin.domain.flows.rules import DEFAULTS, RulesError, said_rules, shown, shown_key

Origin = Literal["package", "firm"]
#: Where a rule came from when no preset says it.
DEFAULT, DEFINITION = "default", "definition"

_NAME = re.compile(r"[a-z][a-z0-9_-]{0,63}")
_KEYS = ("preset", "title", "extends", "rules")


class PresetError(ValueError):
    """A file that is no preset, with what is wrong with it."""


def is_preset_name(name: object) -> bool:
    return isinstance(name, str) and _NAME.fullmatch(name) is not None


def no_name(name: object) -> str:
    """What to say of ``name``, which is none."""
    return (
        f"{shown(name)} is no preset's name: lower-case letters, digits, '-' and '_', starting "
        "with a letter, at most 64"
    )


@dataclass(frozen=True, slots=True)
class Preset:
    name: str
    origin: Origin
    #: The settings it says, and no other.
    rules: Mapping[str, str | int]
    title: str = ""
    extends: str | None = None


@dataclass(frozen=True, slots=True)
class RefusedFile:
    """A file that gives no preset. ``why`` may quote it: it is for who keeps the files."""

    origin: Origin
    #: Its name; "" for the folder itself, when that could not be listed.
    file: str
    why: str

    @property
    def where(self) -> str:
        return f"{self.origin}/{self.file}"

    @property
    def name(self) -> str:
        """What a definition would call it."""
        return self.file.removesuffix(".yaml")


def preset_in(written: Any, name: str, origin: Origin) -> Preset:
    """The preset ``written`` in the file called ``name``.

    Raises:
        PresetError: It says another name, what no preset says, or a rule there is none of.
    """
    if not isinstance(written, Mapping):
        raise PresetError("cannot be read as a preset: it is no mapping")
    unknown = [shown_key(key) for key in written if key not in _KEYS]
    if unknown:
        raise PresetError(f"says what no preset says: {', '.join(unknown[:5])}")
    if written.get("preset") != name:
        said = written.get("preset")
        raise PresetError(f"preset: says {shown(said)}, and the file is called '{name}'")
    title, extends = written.get("title"), written.get("extends")
    if title is not None and not isinstance(title, str):
        raise PresetError("title: has to be text")
    if extends is not None and not is_preset_name(extends):
        raise PresetError(f"extends: {no_name(extends)}")
    rules = written.get("rules")
    try:
        said_here = said_rules({} if rules is None else rules)
    except RulesError as error:
        raise PresetError(str(error)) from None
    return Preset(name, origin, said_here, title or "", extends)


@dataclass(frozen=True, slots=True)
class Presets:
    """The presets there are at one moment: those that can be used, and the files that cannot."""

    usable: Mapping[str, Preset] = field(default_factory=dict)
    refused: tuple[RefusedFile, ...] = ()

    @classmethod
    def gathered(cls, read: Iterable[Preset], refused: Iterable[RefusedFile] = ()) -> Presets:
        """Those of ``read`` whose name is theirs to have and whose bases hold.

        None at all while the package's folder is among the ``refused``.
        """
        given, bad = list(read), list(refused)
        unread = next((one.why for one in bad if one.origin == "package" and not one.file), None)
        if unread is not None:
            # Which names are the package's is not known, so none is known to be the firm's.
            why = f"the package's presets are not known: {unread}"
            bad += [RefusedFile(one.origin, f"{one.name}.yaml", why) for one in given]
            return cls({}, tuple(bad))
        packaged = {one.name for one in given if one.origin == "package"}
        packaged |= {one.name for one in bad if one.origin == "package"}
        known: dict[str, Preset] = {}
        for one in given:
            if one.origin == "firm" and one.name in packaged:
                why = (
                    f"'{one.name}' is a preset of the package, which stands: give this one "
                    f"another name, and extends: {one.name} to rest on it"
                )
                bad.append(RefusedFile("firm", f"{one.name}.yaml", why))
            else:
                known[one.name] = one
        broken = {one.name: one.why for one in bad}
        usable: dict[str, Preset] = {}
        for name, one in known.items():
            failing = _base_failing(name, known, broken)
            if failing is None:
                usable[name] = one
            else:
                bad.append(RefusedFile(one.origin, f"{name}.yaml", failing))
        return cls(usable, tuple(bad))

    def chain(self, name: str) -> tuple[Preset, ...]:
        """The usable preset ``name`` and what it rests on, the lowest first."""
        steps = []
        at: str | None = name
        while at is not None:
            steps.append(self.usable[at])
            at = self.usable[at].extends
        return tuple(reversed(steps))

    def rules_of(self, name: str) -> dict[str, str | int]:
        """The rules ``name`` ends with, less those nothing on its chain says."""
        return {rule: value for one in self.chain(name) for rule, value in one.rules.items()}

    def sources_of(self, name: str) -> dict[str, str]:
        """Which preset each of :meth:`rules_of` came from."""
        return {rule: f"preset {one.name}" for one in self.chain(name) for rule in one.rules}

    def why_not(self, name: str) -> str:
        """Why ``name``, which is not among the usable, is not, and what to do instead."""
        return self._spoiled(name) or (
            f"{self.what_of(name)}; write its rules under rules instead, and leave preset out"
        )

    def what_of(self, name: str) -> str:
        """What there is to say of ``name``, which is not among the usable."""
        there = f" ({', '.join(sorted(self.usable))})" if self.usable else ""
        return self._spoiled(name) or f"there is no preset called '{name}' here{there}"

    def _spoiled(self, name: str) -> str | None:
        """What keeps ``name`` from being used, or from being looked for; None for neither."""
        for one in self.refused:
            if one.name == name:
                return f"'{name}' cannot be used: {one.why}"
        unread = [f"{one.origin}/: {one.why}" for one in self.refused if not one.file]
        if unread:
            return f"'{name}' was not found, and {'; '.join(unread)}"
        return None


def sources_of(
    said: Mapping[str, str | int], preset: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Where each rule of a definition that says ``said`` came from.

    ``preset`` is :meth:`Presets.sources_of` of the one it names.
    """
    return {
        **dict.fromkeys(DEFAULTS, DEFAULT),
        **(preset or {}),
        **dict.fromkeys(said, DEFINITION),
    }


def are_sources(written: Any) -> bool:
    """Whether ``written`` says of every rule, and of nothing else, where it came from."""
    return (
        isinstance(written, Mapping)
        and written.keys() == DEFAULTS.keys()
        and all(_is_source(source) for source in written.values())
    )


def _is_source(source: Any) -> bool:
    if not isinstance(source, str):
        return False
    kind, _, name = source.partition(" ")
    return source in (DEFAULT, DEFINITION) or (kind == "preset" and is_preset_name(name))


def _base_failing(name: str, known: Mapping[str, Preset], broken: Mapping[str, str]) -> str | None:
    """Why the chain under ``name`` does not hold; None when it does."""
    walked = {name}
    base = known[name].extends
    while base is not None:
        if base == name:
            return f"extends: {name} is on a ring: {_ring(name, known)}"
        if base in walked:
            return f"extends: leads to a ring: {_ring(base, known)}"
        if base not in known:
            if base in broken:
                return f"extends: '{base}' cannot be used: {broken[base]}"
            return f"extends: there is no preset called '{base}'"
        walked.add(base)
        base = known[base].extends
    return None


def _ring(name: str, known: Mapping[str, Preset]) -> str:
    """The ring ``name`` is on, from it round to itself; a long one by its first few."""
    passed, at = [name], known[name].extends
    while at is not None and at != name and len(passed) < 6:
        passed.append(at)
        at = known[at].extends
    between = " > ".join(passed) + (" > ..." if at != name else "")
    return f"{between} > {name}, so {name} comes back to itself"
