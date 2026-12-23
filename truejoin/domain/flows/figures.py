"""A flow's figures as they are given to a reader, with what is about too few held back.

Every figure is about a number of things, and one about fewer than the least the
installation says (``flows.min_group``) is not given as a number: :func:`given` says so and
is the one place it is decided. What each is about is written with it, in
:class:`FlowFigures`. A figure about nothing at all is given: no object is not a small group.

This is a rule of display and protects nobody: what is held back can often be worked out
from the figures beside it (docs/plans/flows/ANALIZ.md 5.10). What protects a flow's
figures is who may read them.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from truejoin.domain.flows.layout import Move


@dataclass(frozen=True, slots=True)
class Given:
    """One figure: a number; or ``below``, the least it falls under; or neither, when there is none."""

    value: Decimal | None
    below: int | None = None


def given(value: Decimal | None, about: int, least: int) -> Given:
    """``value``, unless it is about somebody and about fewer than ``least``."""
    return Given(None, below=least) if 0 < about < least else Given(value)


def in_order(stages: Sequence[str], moves: Iterable[Move]) -> list[Move]:
    """``moves`` as the definition orders its ``stages`` (or its places): by the one left, then the one come to.

    A source promises no order for its rows, so theirs is none. A move of a stage the
    definition does not have goes last, by name, and is not left out.
    """
    order = {stage: number for number, stage in enumerate(stages)}
    last = len(order)

    def place(move: Move) -> tuple[int, int, Move]:
        if move[0] in order and move[1] in order:
            return order[move[0]], order[move[1]], move
        return last, last, move

    return sorted(moves, key=place)


@dataclass(frozen=True, slots=True)
class LateGiven:
    """How late the entries into one stage were."""

    #: Of the entries that had a date to be held against: about those.
    share: Given
    #: How many had one, and how many had none: each about itself.
    judged: Given
    undated: Given


@dataclass(frozen=True, slots=True)
class FlowFigures:
    """What a flow says of one window, each figure as it is given.

    What is by stage here is by place in the place view, all but ``late``.
    """

    least: int
    #: The objects that count by the end of the window: about itself, as every count here is.
    counted: Given
    #: By stage, at the end of the window.
    stock: Mapping[str, Given]
    #: By stage, in the window: entries and leavings, so an object that came twice is two.
    inflow: Mapping[str, Given] = field(default_factory=dict)
    outflow: Mapping[str, Given] = field(default_factory=dict)
    #: By move, in the window; these and their days in the order of :func:`in_order`.
    transitions: Mapping[Move, Given] = field(default_factory=dict)
    #: The median days of each move: about the moves behind it.
    days: Mapping[Move, Given] = field(default_factory=dict)
    #: By measure and stage, at the end of the window: about the objects standing there that
    #: have a part in it, which may be fewer than stand there.
    amounts: Mapping[str, Mapping[str, Given]] = field(default_factory=dict)
    #: By measure: its documents that have no date and are in no amount.
    undated: Mapping[str, Given] = field(default_factory=dict)
    #: By stage in either view.
    late: Mapping[str, LateGiven] = field(default_factory=dict)
    #: Why the figures it does not have cannot be had, where there is a reason.
    without: str = ""

    @property
    def count(self) -> int:
        """How many figures there are, those held back too."""
        by_stage = len(self.stock) + len(self.inflow) + len(self.outflow)
        by_move = len(self.transitions) + len(self.days)
        amounts = sum(len(figures) for figures in self.amounts.values()) + len(self.undated)
        return 1 + by_stage + by_move + amounts + 3 * len(self.late)
