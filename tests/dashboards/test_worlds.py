"""The hand-written profiles read their worlds right, and every trap is a real one.

These hold the fixtures themselves: if a world, its profile or its expected
figures drift apart, the tests of everything built on them would mean nothing.
"""

import pytest

from tests.dashboards.support import WORLDS, DuckDbSpeaking, check_world, load_world


@pytest.fixture(params=WORLDS)
def world(request):
    return load_world(request.param)


async def test_the_world_reads_as_worked_out_by_hand(world):
    await check_world(world, DuckDbSpeaking.holding(world))


def test_a_trap_on_the_amount_differs_from_the_right_figure(world):
    right = world.expected["referee"]["measure_1"]
    amounts = [t["gives"] for t in world.expected["traps"].values() if "." in t["gives"]]
    assert amounts and right not in amounts
