"""Profiles as YAML: read from text, and written so a person can review the file."""

from typing import Any

import yaml
from pydantic import ValidationError

from truejoin.domain.dashboards.profile import Profile, ProfileError


def read_profile(text: str, source: str = "profile") -> Profile:
    """The profile in ``text``.

    Raises:
        ProfileError: When it is not YAML, not a mapping, or does not hold
            together; ``source`` says which file.
    """
    try:
        raw: Any = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ProfileError(f"{source}: not YAML ({e})") from e
    if not isinstance(raw, dict):
        raise ProfileError(f"{source}: a profile is a mapping")
    try:
        return Profile.model_validate(raw)
    except ValidationError as e:
        first = e.errors()[0]
        place = ".".join(str(part) for part in first["loc"])
        message = f"{place}: {first['msg']}" if place else str(first["msg"])
        raise ProfileError(f"{source}: {message}") from e


def write_profile(profile: Profile) -> str:
    """``profile`` as YAML that :func:`read_profile` reads back to the same profile.

    Texts are written the short way (``title: {en: ...}``) and what is empty
    or default is left out, so the file shows what somebody decided.
    """
    return yaml.safe_dump(
        _slim(profile.model_dump(mode="json", exclude_defaults=True)),
        allow_unicode=True,
        sort_keys=False,
        width=100,
    )


def _slim(value: Any) -> Any:
    """Unwrap ``{"texts": {...}}`` and drop what became empty."""
    if isinstance(value, dict):
        if set(value) == {"texts"}:
            return value["texts"]
        slim = {key: _slim(item) for key, item in value.items()}
        return {key: item for key, item in slim.items() if item not in ({}, [], None)}
    if isinstance(value, list):
        return [_slim(item) for item in value]
    return value
