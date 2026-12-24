"""Where a flow's places are drawn: worked out and kept at certification, and told by the look.

What the positions are is the trial's output (``docs/plans/flows/spike/layout-places/``).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from itertools import combinations
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.flows.adapters.test_places import PLACES, WORLD_FLOWS, gathered
from tests.flows.support import FIXTURES, Served
from tests.flows.test_commands import Desk
from tests.flows.test_places_served import GATHERED, ORDER, SUPPLY, certify, placed_site
from tests.flows.test_routes import Site
from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
from truejoin.application.flows.service import FlowRefusedError
from truejoin.domain.flows.flow import Flow
from truejoin.domain.flows.layout import overlap

TRIAL: dict[str, Any] = json.loads(
    (
        Path(__file__).parents[2]
        / "docs" / "plans" / "flows" / "spike" / "layout-places" / "layout.json"
    ).read_text(encoding="utf-8")
)  # fmt: skip
#: The kept files and the look's answers of the worlds' flows, which say no place, as 5120845
#: gave them, before a layout held more than the stages' positions.
BEFORE: dict[str, dict[str, Any]] = json.loads(
    (FIXTURES / "before_place_layout.json").read_text(encoding="utf-8")
)
_WHEN = re.compile(r"\d{4}-\d\d-\d\dT[\d:.]+(\+00:00|Z)")


def drawn(flow: Flow, **layout: Any) -> Flow:
    """``flow`` with ``layout``, read as a file is."""
    raw = yaml.safe_load(write_flow(flow))
    return read_flow(yaml.safe_dump({**raw, "layout": layout}, sort_keys=False))


def places_of(served: Served, name: str = "supply-chain") -> dict[str, tuple[float, float]]:
    return served.flows.kept_as(name).flow.layout.place_positions


def told_before(served: Served, site: Site, name: str) -> dict[str, Any]:
    """What is held of a flow that says no place: its moments of certification left out."""

    def hashed(text: str) -> str:
        return hashlib.sha256(_WHEN.sub("WHEN", text).encode("utf-8")).hexdigest()

    kept = served.flows.kept_as(name)
    file = (served.folder / f"{kept.name}.yaml").read_text(encoding="utf-8")
    look = site.get(f"/flows/{name}", database=served.world.name)
    assert look.status_code == 200 and _WHEN.search(file) and _WHEN.search(look.text)
    return {
        "layout": yaml.safe_load(file)["flow"]["layout"],
        "kept file": hashed(file),
        "look": hashed(look.text),
    }


# -- worked out at certification -------------------------------------------------------


@pytest.mark.parametrize("world", list(PLACES))
async def test_the_places_stand_where_the_trial_put_them(tmp_path: Path, world: str) -> None:
    served = Served(tmp_path, world)
    flow = gathered(served.world.flow, PLACES[world])
    kept = (await served.flows.certify(flow, world, by="ayse")).stored.flow
    by_trial = TRIAL[f"{world}/place"]["at Y1 (laid_out over places)"]
    assert kept.layout.place_positions == {place: tuple(at) for place, at in by_trial.items()}
    assert list(kept.layout.place_positions) == list(kept.places)
    # The stages stand where they stood with no place said.
    stages = TRIAL[f"{world}/stage"]["at server"]
    assert kept.layout.positions == {stage: tuple(at) for stage, at in stages.items()}
    assert served.flows.kept_as(flow.name).flow == kept


async def test_a_place_that_has_a_position_keeps_it_when_a_place_and_a_move_come(
    tmp_path: Path,
) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served, drawn(GATHERED, place_positions={"factory": [500, 40]}))
    before = places_of(served)
    assert before["factory"] == (500, 40) and list(before) == ORDER
    # What was stored in the warehouse now stands on a shelf: a new place, between two moves.
    shelf = {**PLACES["tedarik"], "warehouse": ["received"], "shelf": ["stored"]}
    await certify(served, gathered(SUPPLY.flow, shelf))
    after = places_of(served)
    assert list(after) == ["vendor", "warehouse", "shelf", "factory", "customer", "returned"]
    assert {place: at for place, at in after.items() if place != "shelf"} == before
    assert not any(overlap(after["shelf"], at) for at in before.values())
    assert before["warehouse"][0] < after["shelf"][0] < before["factory"][0]


async def test_a_file_that_brings_a_position_wins_over_the_kept_one(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served)
    before = places_of(served)
    await certify(served, drawn(GATHERED, place_positions={"vendor": [-300, 7]}))
    assert places_of(served) == {**before, "vendor": (-300, 7)}


async def test_a_flow_of_today_has_its_places_in_their_order(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served, gathered(SUPPLY.flows["work-orders"], {"shop": ["waiting", "running"]}))
    assert places_of(served, "work-orders") == {"shop": (0, 0), "finished": (240, 0)}


# -- no place said ---------------------------------------------------------------------


@pytest.mark.parametrize(("world", "name"), WORLD_FLOWS)
def test_a_flow_with_no_place_is_kept_and_told_as_it_was(tmp_path: Path, world, name) -> None:
    site = Site(tmp_path, world)
    assert told_before(site.served, site, name) == BEFORE[name]


async def test_a_flow_that_says_no_place_any_more_has_no_place_drawn(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served)
    assert places_of(served)
    await certify(served, drawn(SUPPLY.flow, place_positions={"requested": [1, 2]}))
    assert places_of(served) == {}


# -- positions that are none -----------------------------------------------------------


@pytest.mark.parametrize("position", ["[.nan, 0]", "[0, .inf]", "[-.inf, 0]"])
async def test_a_place_drawn_nowhere_is_refused_by_its_key(tmp_path: Path, position: str) -> None:
    served = Served(tmp_path, "tedarik")
    flow = drawn(GATHERED, place_positions={"vendor": yaml.safe_load(position)})
    with pytest.raises(FlowRefusedError, match=r"^layout\.place_positions\.vendor: not a posi"):
        await certify(served, flow)
    assert served.flows.kept() == []


async def test_a_position_of_no_place_is_left_out_as_one_of_no_stage_is(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    nobody = {"nobody": [5, 5]}
    # A stage inside a place is no place either.
    await certify(
        served, drawn(GATHERED, positions=nobody, place_positions={**nobody, "requested": [9, 9]})
    )
    layout = served.flows.kept_as("supply-chain").flow.layout
    assert "nobody" not in layout.positions and list(layout.place_positions) == ORDER
    assert layout.place_positions["vendor"] == (0, 0)


async def test_a_kept_place_drawn_nowhere_is_told_another(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served)
    before = places_of(served)
    (file,) = served.folder.iterdir()
    content = yaml.safe_load(file.read_text(encoding="utf-8"))
    content["flow"]["layout"]["place_positions"]["factory"] = [float("nan"), 0]
    file.write_text(yaml.safe_dump(content), encoding="utf-8")
    assert "factory" not in places_of(served)
    look = await served.flows.look("supply-chain", "tedarik")
    told = look.stored.flow.layout.place_positions
    assert list(told) == ORDER and look.stored.flow.status == "certified"
    assert all(told[place] == before[place] for place in ORDER if place != "factory")
    assert not any(overlap(a, b) for a, b in combinations(told.values(), 2))


# -- display, not definition -----------------------------------------------------------


async def test_places_drawn_elsewhere_leave_the_digest_and_the_certification(
    tmp_path: Path,
) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served)
    kept = served.flows.kept_as("supply-chain").flow
    moved = drawn(kept, place_positions={"vendor": [70, 700]})
    assert moved.definition == kept.definition == GATHERED.definition
    assert moved.status == "certified"
    # Moved in the kept file by hand, it is still the flow that was certified.
    (file,) = served.folder.iterdir()
    content = yaml.safe_load(file.read_text(encoding="utf-8"))
    content["flow"]["layout"]["place_positions"]["vendor"] = [70, 700]
    file.write_text(yaml.safe_dump(content), encoding="utf-8")
    assert served.flows.altered() == [] and places_of(served)["vendor"] == (70, 700)


# -- the look --------------------------------------------------------------------------


def test_the_look_says_where_each_place_is_drawn(tmp_path: Path) -> None:
    site = placed_site(tmp_path)
    said = site.get("/flows/supply-chain").json()
    assert said["place_positions"] == TRIAL["tedarik/place"]["at Y1 (laid_out over places)"]
    assert list(said["place_positions"]) == [place["name"] for place in said["places"]]
    assert "layout" not in said["definition"]
    assert "place_positions" not in site.get("/flows/work-orders").json()
    listed = site.get("/flows").json()["flows"]
    assert all("place_positions" not in flow and "positions" not in flow for flow in listed)


def test_a_flow_kept_before_its_places_were_drawn_is_told_them(tmp_path: Path) -> None:
    site = placed_site(tmp_path)
    kept = site.served.flows.kept_as("supply-chain")
    file = site.served.folder / f"{kept.name}.yaml"
    content = yaml.safe_load(file.read_text(encoding="utf-8"))
    del content["flow"]["layout"]["place_positions"]
    file.write_text(yaml.safe_dump(content), encoding="utf-8")
    said = site.get("/flows/supply-chain").json()
    # By their order alone: nothing is asked of the data by a look.
    assert said["place_positions"] == {place: [240 * n, 0] for n, place in enumerate(ORDER)}


@pytest.mark.parametrize(
    ("key", "status"), [(None, 401), ("nope", 401), ("k-asker", 403), ("k-ruled", 403)]
)
def test_who_is_refused_a_look_is_refused_it_the_same(tmp_path: Path, key, status: int) -> None:
    placed, plain = placed_site(tmp_path / "a"), Site(tmp_path / "b", least=1)
    said, was = (site.get("/flows/supply-chain", key=key) for site in (placed, plain))
    assert said.status_code == was.status_code == status
    assert said.json() == was.json() and "vendor" not in said.text


# -- pictograms ------------------------------------------------------------------------

DRAWN_WITH = {"vendor": "delivery-truck", "warehouse": "inventory-management", "approved": "task"}


async def test_a_stage_and_a_place_are_kept_with_their_pictograms(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served, drawn(GATHERED, icons=DRAWN_WITH))
    kept = served.flows.kept_as("supply-chain").flow
    assert kept.layout.icons == DRAWN_WITH and set(kept.layout.positions) == set(
        SUPPLY.flow.stands_in("stage")
    )
    assert read_flow(write_flow(kept)) == kept


async def test_a_pictogram_left_out_stays_and_one_of_what_is_gone_goes(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served, drawn(GATHERED, icons=DRAWN_WITH))
    await certify(served, drawn(GATHERED, icons={"vendor": "van"}))
    icons = served.flows.kept_as("supply-chain").flow.layout.icons
    assert icons == {**DRAWN_WITH, "vendor": "van"}
    await certify(served, SUPPLY.flow)  # no place any more
    assert served.flows.kept_as("supply-chain").flow.layout.icons == {"approved": "task"}


async def test_another_pictogram_leaves_the_digest_and_the_certification(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served, drawn(GATHERED, icons=DRAWN_WITH))
    (file,) = served.folder.iterdir()
    content = yaml.safe_load(file.read_text(encoding="utf-8"))
    content["flow"]["layout"]["icons"]["vendor"] = "van"
    file.write_text(yaml.safe_dump(content), encoding="utf-8")
    kept = served.flows.kept_as("supply-chain").flow
    assert (kept.layout.icons["vendor"], kept.status) == ("van", "certified")
    assert kept.definition == GATHERED.definition


def test_the_look_says_the_pictograms_of_a_flow_that_has_any(tmp_path: Path) -> None:
    site = placed_site(tmp_path)
    assert "icons" not in site.get("/flows/supply-chain").json()
    asyncio.run(certify(site.served, drawn(GATHERED, icons=DRAWN_WITH)))
    said = site.get("/flows/supply-chain").json()
    assert said["icons"] == DRAWN_WITH and "icons" not in json.dumps(said["definition"])
    assert all("icons" not in flow for flow in site.get("/flows").json()["flows"])
    refused = site.get("/flows/supply-chain", key="k-ruled")
    assert refused.status_code == 403 and "delivery-truck" not in refused.text


def test_show_prints_the_layout_a_flow_can_be_certified_from_again(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    desk.file.write_text(write_flow(drawn(GATHERED, icons=DRAWN_WITH)), encoding="utf-8")
    assert desk.on("certify", "--by", "ayse").exit_code == 0
    layout = read_flow(desk.run("show", "supply-chain").output).layout
    assert layout == desk.served.flows.kept_as("supply-chain").flow.layout
    assert layout.icons == DRAWN_WITH and list(layout.place_positions) == ORDER
