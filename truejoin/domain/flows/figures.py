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
from datetime import datetime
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


def given_count(number: int | Decimal, least: int) -> Given:
    """A count, which is about what it counts."""
    return given(Decimal(number), int(number), least)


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
class GoalGiven:
    """What came to a flow's goal, and what was still on its way there."""

    #: The goal's stage.
    stage: str
    #: The entries into it in the window: its ``inflow``, about itself.
    reached: Given
    #: By measure, at the end of the window: the amount standing in all the stages written
    #: before the goal, as one figure. About the objects standing there that have a part in
    #: it, together, whatever each stage's own amount is about.
    waiting: Mapping[str, Given]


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
    #: Of a flow that says a goal, in the stage view only: the goal's place is not the goal.
    goal: GoalGiven | None = None
    #: Why the figures it does not have cannot be had, where there is a reason.
    without: str = ""

    @property
    def count(self) -> int:
        """How many figures there are, those held back too."""
        by_stage = len(self.stock) + len(self.inflow) + len(self.outflow)
        by_move = len(self.transitions) + len(self.days)
        amounts = sum(len(figures) for figures in self.amounts.values()) + len(self.undated)
        goal = 1 + len(self.goal.waiting) if self.goal else 0
        return 1 + by_stage + by_move + amounts + 3 * len(self.late) + goal


@dataclass(frozen=True, slots=True)
class PastMoment:
    """What a flow says of one moment of its history: three of :class:`FlowFigures`, each
    judged by itself as those are, whatever the moments beside it say."""

    #: The window that ends at the moment, which is not in it.
    start: datetime
    end: datetime
    counted: Given
    #: By stage or place, at the moment.
    stock: Mapping[str, Given]
    #: By stage or place, in the window.
    inflow: Mapping[str, Given]

    @property
    def count(self) -> int:
        """How many figures there are, those held back too."""
        return 1 + len(self.stock) + len(self.inflow)
