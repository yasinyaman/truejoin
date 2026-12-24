"""Where a flow's stages are drawn, and that the ones with a place keep it.

The rules are held here on small made-up flows and on random ones; the worlds'
positions, worked out by hand, are in ``tests/flows/test_kept_and_known.py``.
"""

from __future__ import annotations

import random
import time
from itertools import combinations
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from truejoin.domain.flows.layout import (
    FARTHEST,
    LANE,
    LAYER,
    laid_out,
    moves_back,
    overlap,
    placed,
    within_reach,
)

Places = dict[str, tuple[float, float]]
Moves = list[tuple[str, str]]


def overlapping(positions: Places) -> list[tuple[str, str]]:
    return [(a, b) for a, b in combinations(positions, 2) if overlap(positions[a], positions[b])]


def pointing_left(positions: Places, stages: list[str], moves: Moves) -> list[tuple[str, str]]:
    back = set(moves_back(stages, moves))
    return [(a, b) for a, b in moves if (a, b) not in back and positions[b][0] <= positions[a][0]]


def a_made_up_flow(stages: int, seed: int) -> tuple[list[str], Moves]:
    """Each stage come to from one of the three before it, and moves that skip and go back."""
    rng = random.Random(seed)
    ids = [f"s{number:02d}" for number in range(stages)]
    moves = [(ids[rng.randrange(max(0, i - 3), i)], ids[i]) for i in range(1, stages)]
    for count, turned in ((15, False), (5, True)):
        for _ in range(count):
            a, b = sorted(rng.sample(range(stages), 2))
            moves.append((ids[b], ids[a]) if turned else (ids[a], ids[b]))
    return ids, moves


# -- a fresh layout --------------------------------------------------------------------


def test_a_stage_stands_a_layer_after_the_furthest_it_was_come_to_from() -> None:
    positions = laid_out(["a", "b", "c", "d"], [("a", "b"), ("a", "d"), ("b", "c"), ("a", "c")])
    assert positions == {"a": (0, 0), "b": (240, 0), "d": (240, 120), "c": (480, 0)}
    assert (LAYER, LANE) == (240, 120)


def test_a_stage_nothing_has_come_to_stands_after_the_one_before_it() -> None:
    assert laid_out(["a", "b", "c"], []) == {"a": (0, 0), "b": (240, 0), "c": (480, 0)}
    # Come to only by a move back, it was come to by nothing that says where it stands.
    assert laid_out(["a", "b", "c"], [("a", "c"), ("c", "b")])["b"] == (240, 0)


def test_the_lanes_of_a_layer_follow_the_lanes_it_was_come_to_from() -> None:
    # c and d share a layer, after b (the lower lane) and after a (the upper one):
    # the definition says c first, the lanes say d.
    moves = [("s", "a"), ("s", "b"), ("b", "c"), ("a", "d")]
    positions = laid_out(["s", "a", "b", "c", "d"], moves)
    assert (positions["a"], positions["b"]) == ((240, 0), (240, 120))
    assert (positions["d"], positions["c"]) == ((480, 0), (480, 120))
    # From one and the same place, the definition's order says.
    both = laid_out(["s", "x", "y"], [("s", "y"), ("s", "x")])
    assert (both["x"], both["y"]) == ((240, 0), (240, 120))


def test_a_stage_nothing_has_come_to_takes_its_lane_from_the_one_before_it() -> None:
    # `after` stands after `low`, on the second lane, and not before `far` on the first.
    stages = ["s", "high", "low", "after", "far"]
    positions = laid_out(stages, [("s", "high"), ("s", "low"), ("high", "far")])
    assert (positions["far"], positions["after"]) == ((480, 0), (480, 120))


def test_a_move_against_the_order_goes_back_and_changes_no_layer() -> None:
    stages, forward = ["a", "b", "c"], [("a", "b"), ("b", "c")]
    moves = [("c", "b"), *forward, ("b", "a"), ("c", "b")]
    assert moves_back(stages, moves) == (("b", "a"), ("c", "b"))
    assert laid_out(stages, moves) == laid_out(stages, forward)


def test_a_move_of_an_unknown_stage_or_to_itself_says_nothing() -> None:
    stages, known = ["a", "b"], [("a", "b")]
    odd = [("a", "gone"), ("gone", "b"), ("b", "gone"), ("a", "a"), ("b", "b")]
    assert laid_out(stages, known + odd) == laid_out(stages, known)
    assert placed({"a": (0, 0)}, stages, known + odd) == {"a": (0, 0), "b": (240, 0)}
    assert moves_back(stages, known + odd) == ()


def test_no_stages_no_places() -> None:
    assert laid_out([], []) == placed({}, [], []) == {}


@pytest.mark.parametrize("seed", range(20))
def test_whatever_the_moves_a_fresh_layout_reads_from_left_to_right(seed: int) -> None:
    stages, moves = a_made_up_flow(3 + seed, seed)
    positions = laid_out(stages, moves)
    assert list(positions) == stages
    assert overlapping(positions) == [] and pointing_left(positions, stages, moves) == []
    # The order the moves were read in, and one read twice, change nothing.
    again = [*moves, *moves[:4]]
    random.Random(seed).shuffle(again)
    assert laid_out(stages, again) == positions
    assert moves_back(stages, again) == moves_back(stages, moves)


# -- two stages in one place -----------------------------------------------------------


@pytest.mark.parametrize(
    ("other", "over"),
    [
        ((0, 0), True),
        ((120, 0), True),  # halfway to the next layer, on the same lane
        ((-239, 0), True),
        ((0, 119), True),  # a person's hand does not keep to the lanes
        ((100, -60), True),
        ((240, 0), False),
        ((0, 120), False),
        ((120, 120), False),
        ((239.9999999999, 0), False),  # a sum of floats that fell short
    ],
)
def test_two_stages_nearer_than_a_layer_and_a_lane_overlap(other, over) -> None:
    assert overlap((0, 0), other) is overlap(other, (0, 0)) is over


# -- placing the ones that have no place -------------------------------------------------


def test_a_stage_placed_between_two_layers_does_not_lie_over_its_neighbours() -> None:
    # The trial's first rule put it at (120, 0): no figure showed that, the picture did
    # (docs/plans/flows/evidence/store-layout-a-stage-in-between-first-run.svg).
    before = {"a": (0, 0), "c": (240, 0)}
    after = placed(before, ["a", "b", "c"], [("a", "c"), ("a", "b"), ("b", "c")])
    assert after == {"a": (0, 0), "b": (120, 120), "c": (240, 0)}
    assert overlapping(after) == []


def test_where_there_is_room_it_stands_a_layer_after_its_sources() -> None:
    stages, moves = ["a", "b", "c", "d"], [("a", "c"), ("b", "c"), ("c", "d")]
    there = {"a": (0, 0), "b": (300, 0), "d": (1000, 0)}
    assert placed(there, stages, moves)["c"] == (540, 0)


def test_a_new_stage_nothing_has_come_to_stands_after_the_one_before_it() -> None:
    assert placed({"a": (50, 240), "c": (900, 0)}, ["a", "b", "c"], [])["b"] == (290, 240)


def test_a_new_first_stage_stands_before_what_it_leads_to() -> None:
    moves = [("new", "a")]
    assert placed({"a": (0, 0)}, ["new", "a"], moves)["new"] == (-240, 0)
    assert placed({"a": (960, 0)}, ["new", "a"], moves)["new"] == (0, 0)


def test_it_takes_the_free_lane_nearest_its_neighbours() -> None:
    # They were dragged far down, and so is where the new one belongs.
    there = {"a": (0, 2400), "b": (240, 2400), "x": (240, 2280)}
    assert placed(there, ["a", "b", "x", "c"], [("a", "c")])["c"] == (240, 2520)


def test_a_place_kept_for_a_stage_that_is_gone_takes_no_room() -> None:
    there = {"a": (0, 0), "gone": (240, 0)}
    assert placed(there, ["a", "b"], [("a", "b")]) == {"a": (0, 0), "b": (240, 0)}


@pytest.mark.parametrize("across", [FARTHEST, -FARTHEST])
@pytest.mark.parametrize("down", [FARTHEST, 0, -FARTHEST])
def test_beside_one_at_the_edge_of_the_reach_it_stands_within_it(across, down) -> None:
    stages, moves = ["a", "b", "c", "d"], [("a", "b"), ("b", "c"), ("b", "d")]
    after = placed({"b": (across, down)}, stages, moves)
    assert after["b"] == (across, down) and all(map(within_reach, after.values()))
    assert overlapping(after) == []


@st.composite
def a_flow_and_some_places(draw: st.DrawFn) -> tuple[Places, list[str], Moves]:
    stages = [f"s{number}" for number in range(draw(st.integers(1, 14)))]
    stage = st.sampled_from(stages)
    moves = draw(st.lists(st.tuples(stage, stage), max_size=30))
    as_laid_out = st.tuples(
        st.integers(0, 6).map(lambda layer: layer * LAYER),
        st.integers(0, 3).map(lambda lane: lane * LANE),
    )
    as_dragged = st.tuples(st.floats(-1500, 3000), st.floats(-600, 1200))
    there = draw(st.dictionaries(stage, as_laid_out | as_dragged))
    return there, stages, moves


@given(a_flow_and_some_places())
@settings(max_examples=500, deadline=None)
def test_whatever_the_places_none_changes_and_nothing_is_placed_over_one(given_: Any) -> None:
    there, stages, moves = given_
    kept = dict(there)
    after = placed(there, stages, moves)

    assert there == kept and list(after) == stages
    assert {stage: after[stage] for stage in there} == there
    # Only two that a person put over each other may be.
    assert [pair for pair in overlapping(after) if not set(pair) <= set(there)] == []
    assert placed(after, stages, moves) == after


def test_fifty_stages_built_up_five_at_a_time(record_property) -> None:
    stages, moves = a_made_up_flow(50, 7)
    started = time.perf_counter()
    afresh = laid_out(stages, moves)
    took = time.perf_counter() - started
    record_property("laid_out_ms", round(took * 1000, 2))
    print(f"50 stages laid out afresh in {took * 1000:.2f} ms")
    assert took < 1  # a generous bound: the trial's was 0.4 ms
    assert overlapping(afresh) == [] and pointing_left(afresh, stages, moves) == []

    built: Places = {}
    for upto in range(5, 51, 5):
        now, before = stages[:upto], built
        seen = [move for move in moves if set(move) <= set(now)]
        built = placed(before, now, seen)
        assert {stage: built[stage] for stage in before} == before
        assert len(built) == upto and overlapping(built) == []
        assert pointing_left(built, now, seen) == []
