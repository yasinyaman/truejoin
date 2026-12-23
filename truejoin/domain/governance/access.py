"""Who is asking, and what that lets them see: the scope every analytical query runs under.

The table routes apply a caller's row rules and masks themselves, one table
at a time. SQL has no such seam, so the same two things travel with the query
instead: an :class:`AccessScope` says which rows and which masks apply, and a
:class:`TableView` is one table as that caller is allowed to see it.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from truejoin.domain.governance.masking import CatalogMasking
from truejoin.domain.governance.row_policy import EMPTY_POLICY, PolicyError, RowPolicy

#: The store function that the ``hash`` mask calls; keyed, so it is registered
#: by whoever holds the key rather than spelled out in SQL.
PSEUDONYM_FUNCTION = "truejoin_pseudonym"


@dataclass(frozen=True)
class AccessScope:
    """One caller's restrictions.

    ``masking`` is per source (database), because the labels masks key on come
    from that database's approved catalog. ``masked`` says the caller is
    subject to masking at all; it is separate from ``masking`` so that a
    source nobody built labels for is refused rather than served raw.
    """

    actor: str | None = None
    tenant: str | None = None
    roles: tuple[str, ...] = ()
    policy: RowPolicy = EMPTY_POLICY
    masking: Mapping[str, CatalogMasking] = field(default_factory=dict)
    masked: bool = False
    request_id: str = ""
    #: The roles masks are worked out for, when they are not the caller's own:
    #: ``()`` masks them as someone with no roles. ``roles`` stays what the
    #: audit trail records, so a run under forced masks is still theirs.
    mask_roles: tuple[str, ...] | None = None

    @property
    def is_restricted(self) -> bool:
        """Whether anything at all is withheld from this caller."""
        return self.masked or not self.policy.is_empty

    def conditions_for(self, table: str) -> tuple[tuple[str, str, Any], ...]:
        """The row conditions on ``table`` (a bare name, as row rules are written)."""
        return tuple(self.policy.conditions_for(table))

    def masks_for(self, source: str, table: str) -> dict[str, str]:
        """``column -> strategy`` for one table.

        Raises:
            PolicyError: When the caller is masked and nothing is known about
                this source. No labels is not the same as nothing to mask.
        """
        if not self.masked:
            return {}
        masking = self.masking.get(source)
        if masking is None or not masking.semantic_types:
            raise PolicyError(
                f"Column masking applies to this caller, but '{source}' has no masking "
                f"labels in this process, so its tables cannot be served masked."
            )
        return masking.masks_for(table, self.roles if self.mask_roles is None else self.mask_roles)

    def masked_of(
        self, source: str, reads: Mapping[str, Collection[str]]
    ) -> frozenset[tuple[str, str]]:
        """Which of the columns ``reads`` names, by table, are masked for this caller.

        For a figure over whole tables, which no mask can be put into: what reads one of
        these is not theirs to see. Names are compared without their case, as row rules
        are: a label written in another case than the reader's still counts.

        Raises:
            PolicyError: As :meth:`masks_for`, also when ``reads`` is empty.
        """
        if not self.masked:
            return frozenset()
        self.masks_for(source, "")  # raises where nothing is known of the source
        read = {table.casefold() for table in reads}
        masked: dict[str, set[str]] = {}
        # A copy: a catalog approved meanwhile changes the labels in place, from a thread.
        for table in list(self.masking[source].semantic_types):
            if table.casefold() in read:
                columns = {column.casefold() for column in self.masks_for(source, table)}
                masked.setdefault(table.casefold(), set()).update(columns)
        return frozenset(
            (table, column)
            for table, columns in reads.items()
            for column in columns
            if column.casefold() in masked.get(table.casefold(), ())
        )

    def under_default_masks(self) -> AccessScope:
        """This caller, masked as someone with no roles is: no exemption, no role's own rule.

        For a read whose rows leave the process (to a model outside it), where
        being allowed to see a value is not the same as being allowed to send it.
        """
        return replace(self, masked=True, mask_roles=())


UNRESTRICTED = AccessScope()
"""Sees everything: an SDK caller, or a key with no row rules and no masks."""


@dataclass(frozen=True)
class TableView:
    """One table as a caller may see it: where it lives, which rows, which masks.

    ``columns`` are the ones the stored table really has, in order; a slice
    may hold fewer than the source table does.
    """

    name: str
    columns: tuple[str, ...]
    conditions: tuple[tuple[str, str, Any], ...] = ()
    masks: Mapping[str, str] = field(default_factory=dict)

    @property
    def masked_columns(self) -> tuple[str, ...]:
        """The columns of this view that are actually masked."""
        return tuple(column for column in self.columns if column in self.masks)
