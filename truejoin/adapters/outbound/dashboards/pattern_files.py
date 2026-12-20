"""Patterns as YAML: the ones shipped with the package, and one read from text."""

from importlib import resources
from typing import Any

import yaml
from pydantic import ValidationError

from truejoin.domain.dashboards.pattern import Pattern, PatternError

_PACKAGE = "truejoin.adapters.outbound.dashboards.patterns"


def read_pattern(text: str, source: str = "pattern") -> Pattern:
    """The pattern in ``text``.

    Raises:
        PatternError: When it is not YAML, not a mapping, or does not hold
            together; ``source`` says which file.
    """
    try:
        raw: Any = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise PatternError(f"{source}: not YAML ({e})") from e
    if not isinstance(raw, dict):
        raise PatternError(f"{source}: a pattern is a mapping")
    try:
        return Pattern.model_validate(raw)
    except ValidationError as e:
        first = e.errors()[0]
        place = ".".join(str(part) for part in first["loc"])
        raise PatternError(
            f"{source}: {place}: {first['msg']}" if place else f"{source}: {first['msg']}"
        ) from e


def builtin_patterns() -> dict[str, Pattern]:
    """The patterns shipped with the package, by name."""
    patterns: dict[str, Pattern] = {}
    for entry in sorted(resources.files(_PACKAGE).iterdir(), key=lambda e: e.name):
        if entry.name.endswith(".yaml"):
            pattern = read_pattern(entry.read_text(encoding="utf-8"), entry.name)
            patterns[pattern.name] = pattern
    return patterns
