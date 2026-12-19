"""The seal of a publication: how a later one tells what was changed by hand.

Every object a publication writes is reduced to the part of it that carries
meaning and hashed. The hashes are left with the publication, in the BI tool
itself. Before the next one, what the tool holds is hashed the same way: an
object whose hash moved was edited there, and is not written over unasked.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any

SEAL_LENGTH = 16


def seal_of(objects: Mapping[str, Any]) -> dict[str, str]:
    """One short hash per object, of its canonical JSON."""
    return {
        key: hashlib.sha256(
            json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        ).hexdigest()[:SEAL_LENGTH]
        for key, value in objects.items()
    }


def drift(
    sealed: Mapping[str, str] | None, held: Mapping[str, str], titles: Mapping[str, str]
) -> tuple[str, ...]:
    """What differs between what was sealed and what is held now, in words.

    Empty when nothing was touched. With no seal at all the publication was
    either not made here or its seal was removed: that is one difference.
    """
    if sealed is None:
        return ("it carries no seal: it was not published from here, or the seal was removed",)

    def name(key: str) -> str:
        return f"{key.split('/')[0]} '{titles[key]}'" if key in titles else key

    found = []
    for key in sorted(set(sealed) | set(held)):
        if key not in held:
            found.append(f"{name(key)} was removed")
        elif key not in sealed:
            found.append(f"{name(key)} was added")
        elif sealed[key] != held[key]:
            found.append(f"{name(key)} was changed")
    return tuple(found)
