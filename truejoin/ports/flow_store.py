"""Port: where certified flows are kept, to be found again.

Only certified flows are kept: the store is what was approved, not what was
tried. A flow comes with the fingerprint of the database it was certified on,
which is how another database is recognised as the same.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from truejoin.domain.dashboards.fingerprint import Fingerprint
from truejoin.domain.flows.flow import Flow


class FlowStoreError(RuntimeError):
    """A flow that cannot be kept or read back."""


@dataclass(frozen=True, slots=True)
class StoredFlow:
    #: The store's name for it, which follows its definition; the flow has a name of its own.
    name: str
    flow: Flow
    fingerprint: Fingerprint
    saved_at: datetime


class FlowStore(Protocol):
    def save(self, flow: Flow, fingerprint: Fingerprint, now: datetime) -> StoredFlow:
        """Keep a certified flow; one of the same definition is replaced.

        Where its stages are drawn is no part of the definition: a flow whose
        positions changed and nothing else replaces the one kept.

        Raises:
            FlowStoreError: For a draft, or when it cannot be written.
        """
        ...

    def all(self) -> list[StoredFlow]:
        """Every flow kept, newest first. One that cannot be read or ordered is skipped.

        Nor is anything a flow that the store did not name. A stage whose kept
        position is no place (not a finite number) comes back without one.
        """
        ...

    def altered(self) -> list[StoredFlow]:
        """Kept flows that read back as drafts, newest first: their files were changed by hand.

        None of them is what was approved. They are told apart so that whoever asks
        for one by its name hears that, and not that there is none.
        """
        ...

    def get(self, name: str) -> StoredFlow:
        """
        Raises:
            FlowStoreError: When there is none of that name.
        """
        ...

    def remove(self, name: str) -> bool:
        """Forget a flow; False when there was none.

        Raises:
            FlowStoreError: When it is there and cannot be removed.
        """
        ...
