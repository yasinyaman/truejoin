"""Port: where certified flows are kept, to be found again.

Only certified flows are kept: the store is what was approved, not what was
tried. A flow comes with the fingerprint of the database it was certified on,
which is how another database is recognised as the same.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from truejoin.domain.dashboards.fingerprint import Fingerprint
from truejoin.domain.flows.flow import Flow
from truejoin.domain.flows.passed import PassedBy
from truejoin.domain.flows.presets import sources_of
from truejoin.domain.flows.rules import DEFAULTS


class FlowStoreError(RuntimeError):
    """A flow that cannot be kept or read back."""


@dataclass(frozen=True, slots=True)
class StoredFlow:
    #: The store's name for it, which follows its definition; the flow has a name of its own.
    name: str
    flow: Flow
    fingerprint: Fingerprint
    saved_at: datetime
    #: Where each rule came from when it was certified (``domain/flows/presets.py``). Not a
    #: part of the flow, whose file could then claim it. None where it was not kept.
    rules_from: Mapping[str, str] | None = None
    #: What its certification passed by (``domain/flows/passed.py``); no part of the flow
    #: either. None where it was not kept.
    passed_by: PassedBy | None = None

    @property
    def sources(self) -> dict[str, str | None]:
        """Where each rule came from; None for each where that was not kept.

        A flow that says no rule and names no preset is counted by the defaults, whoever
        kept it.
        """
        if self.rules_from is not None:
            return dict(self.rules_from)
        if self.flow.preset is None and not self.flow.rules:
            return dict(sources_of({}))
        return dict.fromkeys(DEFAULTS)


class FlowStore(Protocol):
    def save(
        self,
        flow: Flow,
        fingerprint: Fingerprint,
        now: datetime,
        rules_from: Mapping[str, str] | None = None,
        passed_by: PassedBy | None = None,
    ) -> StoredFlow:
        """Keep a certified flow; one of the same definition is replaced.

        Where its stages and places are drawn is no part of the definition: a flow whose
        positions changed and nothing else replaces the one kept.

        Raises:
            FlowStoreError: For a draft, when it cannot be written, or when its place is
                taken by a flow of another definition, which is never replaced.
        """
        ...

    def all(self) -> list[StoredFlow]:
        """Every flow kept, newest first. One that cannot be read or ordered is skipped.

        Nor is anything a flow that the store did not name. A stage or place whose kept
        position is none (not a finite number) comes back without one, and one whose
        word of where its rules came from, or of what it passed by, is not that comes back
        without it.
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
