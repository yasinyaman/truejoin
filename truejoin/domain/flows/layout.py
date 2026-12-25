"""Where a flow's stages are drawn.

Two ways to lay stages out, from the definition's order and the moves that have
been seen between them: afresh, and by finding a place only for the stages that
have none. A person learns where a stage stands, and may have dragged it there,
so the second never moves one that has a place.

A place is the corner of a stage's cell, ``LAYER`` wide and ``LANE`` high.
Objects move to the right: a stage stands a layer after the furthest it was come
to from. A move against the definition's order goes back, and says nothing of
where a stage stands; nor does a move of a stage the definition does not have,
or from a stage to itself.
"""

from __future__ import annotations

import math
from collections.abc import Container, Iterable, Mapping, Sequence

#: How wide a layer is, and how high a lane.
LAYER = 240.0
LANE = 120.0
#: How far from the first corner something may be put, by hand or by a definition, either way: some four hundred
#: layers across, and more lanes down.
FARTHEST = 100_000.0
#: Two cells that share less than this only touch: places are sums of floats.
_TOUCH = 1e-6

Position = tuple[float, float]
#: From one stage to another, by their ids.
Move = tuple[str, str]


def laid_out(stages: Sequence[str], moves: Iterable[Move]) -> dict[str, Position]:
    """A place for every stage, as if none had one.

    ``stages`` are in the definition's order. The stages of a layer take its
    lanes by the mean lane of the stages they stand after, and in the
    definition's order where that is the same.
    """
    after = _stands_after(stages, moves)
    layers: dict[str, int] = {}
    for stage in stages:
        layers[stage] = max((layers[source] + 1 for source in after[stage]), default=0)
    lanes: dict[str, int] = {}
    for layer in range(max(layers.values(), default=-1) + 1):
        here = [stage for stage in stages if layers[stage] == layer]
        # The sort keeps the definition's order between equals.
        here.sort(key=lambda stage: _mean([lanes[source] for source in after[stage]]))
        lanes.update({stage: lane for lane, stage in enumerate(here)})
    return {stage: (layers[stage] * LAYER, lanes[stage] * LANE) for stage in stages}


def placed(
    positions: Mapping[str, Position], stages: Sequence[str], moves: Iterable[Move]
) -> dict[str, Position]:
    """The places there are, and one for every stage that has none.

    A new stage stands a layer after the furthest it was come to from; if that
    is not before the nearest stage it leads to, halfway between the two. There
    it takes the free lane nearest its neighbours. Beside a stage at the edge of what is
    within reach it stands within it too, and not a layer further. A place of something that
    is no stage of ``stages`` is left out.
    """
    seen = list(moves)
    after, leads_to = _stands_after(stages, seen), _leads_to(stages, seen)
    places = {stage: positions[stage] for stage in stages if stage in positions}
    for stage in stages:
        if stage in places:
            continue
        # What it stands after comes before it in the definition, so it has a place by now.
        sources = [places[source] for source in after[stage]]
        targets = [places[target] for target in leads_to[stage] if target in places]
        x = _across([x for x, _ in sources], [x for x, _ in targets])
        places[stage] = (x, _free_lane(x, _mean([y for _, y in sources + targets]), places))
    return {stage: places[stage] for stage in stages}


def moves_back(stages: Sequence[str], moves: Iterable[Move]) -> tuple[Move, ...]:
    """The moves that go against the definition's order, each once, in that order."""
    order = {stage: number for number, stage in enumerate(stages)}
    back = {(a, b) for a, b in moves if a in order and b in order and order[a] > order[b]}
    return tuple(sorted(back, key=lambda move: (order[move[0]], order[move[1]])))


def overlap(one: Position, other: Position) -> bool:
    """Whether two stages lie over each other: nearer than a layer across and a lane down."""
    across, down = abs(one[0] - other[0]), abs(one[1] - other[1])
    return across < LAYER - _TOUCH and down < LANE - _TOUCH


def over_another(positions: Mapping[str, Position], said: Container[str]) -> list[tuple[str, str]]:
    """Each that lies over one before it, with the first such; of the two, one is ``said``."""
    names = list(positions)
    found = []
    for number, name in enumerate(names):
        for other in names[:number]:
            if (name in said or other in said) and overlap(positions[name], positions[other]):
                found.append((name, other))
                break
    return found


def within_reach(position: Position) -> bool:
    """Whether something may be put there, by hand or by a definition: two finite numbers, neither too far."""
    # Nothing is told of NaN by comparing it, so it is not within.
    return all(abs(number) <= FARTHEST for number in position)


def _forward(stages: Sequence[str], moves: Iterable[Move]) -> list[Move]:
    """The moves that go with the definition's order, each once, in that order."""
    order = {stage: number for number, stage in enumerate(stages)}
    forward = {(a, b) for a, b in moves if a in order and b in order and order[a] < order[b]}
    return sorted(forward, key=lambda move: (order[move[0]], order[move[1]]))


def _stands_after(stages: Sequence[str], moves: Iterable[Move]) -> dict[str, list[str]]:
    """The stages each was come to from; for one nothing has come to yet, the one before it."""
    after: dict[str, list[str]] = {stage: [] for stage in stages}
    for source, target in _forward(stages, moves):
        after[target].append(source)
    for before, stage in zip(stages, stages[1:], strict=False):
        after[stage] = after[stage] or [before]
    return after


def _leads_to(stages: Sequence[str], moves: Iterable[Move]) -> dict[str, list[str]]:
    leads_to: dict[str, list[str]] = {stage: [] for stage in stages}
    for source, target in _forward(stages, moves):
        leads_to[source].append(target)
    return leads_to


def _across(sources: Sequence[float], targets: Sequence[float]) -> float:
    """How far to the right a new stage stands, between what it follows and what it leads to."""
    if not sources:  # the first stage of the definition
        return max(min([0.0, *(target - LAYER for target in targets)]), -FARTHEST)
    x = min(max(sources) + LAYER, FARTHEST)
    if targets and x >= min(targets):
        return (max(sources) + min(targets)) / 2
    return x


def _free_lane(x: float, wanted: float, places: Mapping[str, Position]) -> float:
    """The lane nearest ``wanted`` where a stage at ``x`` lies over none; of two, the upper.
    One within reach before any that is not."""
    near = [place for place in places.values() if abs(place[0] - x) < LAYER]
    # Each takes two lanes at most, so one of this many further down is free.
    middle = max(0, math.floor(wanted / LANE))
    reach = 2 * len(near) + 1
    lanes = [lane * LANE for lane in range(max(0, middle - reach), middle + reach + 1)]
    free = [y for y in lanes if not any(overlap((x, y), place) for place in near)]
    return min(free, key=lambda y: (y > FARTHEST, abs(y - wanted), y))


def _mean(numbers: Sequence[float]) -> float:
    return sum(numbers) / len(numbers) if numbers else 0.0
