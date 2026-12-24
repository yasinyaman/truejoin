"""The pictograms a definition may name, and what it may give them to."""

import re
from pathlib import Path

import pytest

from tests.flows.domain.test_flow import a_flow, certified
from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
from truejoin.domain.flows.flow import FlowError
from truejoin.domain.flows.icons import ICONS

GUIDE = Path(__file__).parents[3] / "docs" / "docs" / "flows.md"


def test_the_list_is_in_order_and_names_none_twice():
    assert list(ICONS) == sorted(set(ICONS))
    assert {
        "customer", "delivery-truck", "industry", "inventory-management", "return",
    } <= set(ICONS)  # fmt: skip


def test_the_guide_lists_the_same():
    listed = GUIDE.read_text(encoding="utf-8").split("### Pictograms")[1].split("A name that")[0]
    assert re.findall(r"`([^`]+)`", listed.split("Carbon", 1)[1]) == list(ICONS)


@pytest.mark.parametrize("icon", ICONS)
def test_a_stage_and_a_place_take_each(icon):
    flow = a_flow({"stages.0.place": "desk", "layout.icons": {"desk": icon, "shipped": icon}})
    assert flow.layout.icons == {"desk": icon, "shipped": icon}
    assert read_flow(write_flow(flow)) == flow


@pytest.mark.parametrize("name", ["nobody", "Placed", "order", ""])
def test_one_for_what_is_neither_a_stage_nor_a_place_is_refused(name):
    with pytest.raises(ValueError, match=f"layout.icons: '{name}' is no stage and no place"):
        a_flow({"layout.icons": {name: "store"}})


@pytest.mark.parametrize("icon", ["truck", "Store", "../store", "", "store.svg"])
def test_a_name_that_is_not_on_the_list_is_refused_with_where_the_list_is(icon):
    text = write_flow(a_flow({"layout.icons": {"placed": "store"}}))
    with pytest.raises(FlowError) as refused:
        read_flow(text.replace("placed: store", f"placed: '{icon}'"), "orders.yaml")
    said = str(refused.value)
    assert f"layout.icons.placed: there is no pictogram '{icon}'" in said
    assert 'docs/docs/flows.md, "Pictograms"' in said


def test_a_refusal_quotes_nothing_a_terminal_would_act_on():
    for icons in ({"placed": "\x1b[2J"}, {"\x1b[2J": "store"}):
        with pytest.raises(ValueError, match=r"layout\.icons") as refused:
            a_flow({"layout.icons": icons})
        assert "\x1b[2J" not in refused.value.errors()[0]["msg"]


def test_pictograms_and_the_places_positions_are_no_part_of_the_definition():
    said = certified()
    layout = said.layout.model_copy(
        update={"icons": {"placed": "store"}, "place_positions": {"placed": (1, 2)}}
    )
    other = said.model_copy(update={"layout": layout})
    assert other.definition == said.definition and other.status == "certified"
