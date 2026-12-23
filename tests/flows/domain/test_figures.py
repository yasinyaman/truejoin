"""The order a flow's moves are given in."""

from __future__ import annotations

from itertools import permutations

from truejoin.domain.flows.figures import in_order


def test_moves_go_by_the_stage_left_and_then_the_one_come_to() -> None:
    by_hand = [("z", "a"), ("z", "m"), ("a", "m"), ("m", "z")]
    for moves in permutations(by_hand):
        assert in_order(["z", "a", "m"], moves) == by_hand


def test_a_move_of_no_stage_of_the_definition_is_last_by_name_and_kept() -> None:
    by_hand = [("m", "z"), ("a", "gone"), ("gone", "z"), ("z", "gone")]
    for moves in permutations(by_hand):
        assert in_order(["z", "a", "m"], moves) == by_hand
