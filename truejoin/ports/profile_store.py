"""Port: where certified profiles are kept, to be found again.

Only certified profiles are kept: the store is what was approved, not what
was tried. A profile comes with the fingerprint of the database it was
certified on, which is how another database is recognised as the same.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from truejoin.domain.dashboards.fingerprint import Fingerprint
from truejoin.domain.dashboards.profile import Profile
from truejoin.domain.dashboards.questions import Answered


class ProfileStoreError(RuntimeError):
    """A profile that cannot be kept or read back."""


@dataclass(frozen=True, slots=True)
class StoredProfile:
    name: str
    profile: Profile
    fingerprint: Fingerprint
    saved_at: datetime
    #: What was answered to make it, to start from when it is changed. Empty for one
    #: kept from a file, or before answers were.
    answers: tuple[Answered, ...] = ()


class ProfileStore(Protocol):
    def save(
        self,
        profile: Profile,
        fingerprint: Fingerprint,
        now: datetime,
        answers: Sequence[Answered] = (),
    ) -> StoredProfile:
        """Keep a certified profile; one of the same definition and
        plan name is replaced.

        Raises:
            ProfileStoreError: For a draft, or when it cannot be written.
        """
        ...

    def all(self) -> list[StoredProfile]:
        """Every profile kept, newest first. One that cannot be read is skipped."""
        ...

    def get(self, name: str) -> StoredProfile:
        """
        Raises:
            ProfileStoreError: When there is none of that name.
        """
        ...

    def remove(self, name: str) -> bool:
        """Forget a profile; False when there was none."""
        ...
