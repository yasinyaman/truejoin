"""Port: where certified flows are kept, to be found again.

Only certified flows are kept: the store is what was approved, not what was
tried. A flow comes with the fingerprint of the database it was certified on,
which is how another database is recognised as the same.

Where its stages and places are drawn is display. What a person saves of that later is kept
beside the certified flow and never in it, and every flow read here comes with it laid over.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from truejoin.domain.dashboards.fingerprint import Fingerprint
from truejoin.domain.flows.flow import Flow
from truejoin.domain.flows.layout import Position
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
        positions changed and nothing else replaces the one kept. What :meth:`redraw` saved
        of the definition is forgotten: what is certified now says where everything stands.

        Raises:
            FlowStoreError: For a draft, when it cannot be written, or when its place is
                taken by a flow of another definition, which is never replaced.
        """
        ...

    def all(self) -> list[StoredFlow]:
        """Every flow kept, newest first. One that cannot be read or ordered is skipped.

        Nor is anything a flow that the store did not name. A stage or place whose kept
        position is none (not a finite number, or too far to be drawn) comes back without one,
        and one whose
        word of where its rules came from, or of what it passed by, is not that comes back
        without it. Of the positions saved since, those that can be used are laid over the
        certified ones, and the rest is left out: it takes nothing else down.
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
        """Forget a flow, and what was saved of where it is drawn; False when there was none.

        Raises:
            FlowStoreError: When it is there and cannot be removed.
        """
        ...

    def redraw(
        self,
        name: str,
        positions: Mapping[str, Position],
        place_positions: Mapping[str, Position],
        now: datetime,
        judge: Callable[[Flow], None] | None = None,
    ) -> StoredFlow:
        """Save where stages and places of a kept flow are drawn, over what was saved before.

        ``judge`` is given the flow as it is drawn by then, with what was saved before laid
        over it, and nobody else of this process saves between that and the writing. What it
        raises is raised, and nothing is saved: what may lie where is not the store's to say.

        ``name`` is the store's own. What was certified is not written again. A flow another
        process certifies under the name meanwhile, and so removes this one, is not brought
        back. What is saved while that process is between reading where things stood and
        removing this one is lost with it.

        Raises:
            FlowStoreError: When there is no such flow, when it was changed by hand, when a
                position is one it would not lay over, or when it cannot be written.
        """
        ...

    def as_certified(self, name: str) -> bool:
        """Forget what was saved of where a flow is drawn; False when there was nothing.

        Raises:
            FlowStoreError: When it is there and cannot be removed.
        """
        ...
