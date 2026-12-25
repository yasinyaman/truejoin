"""A flow's goal: what reached it in a window, and what stood before it at the window's end.

Held to ``docs/plans/flows/spike/goal/hand.yaml``, worked out by hand before it was tried.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from tests.flows.adapters.test_places import BEFORE, PLACES, WORLD_FLOWS, gathered, hashed
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from tests.flows.support import WORLDS, Served, aimed, check_goal, load_world, moments_of
from tests.flows.test_commands import Desk
from tests.flows.test_routes import JUNE, Site
from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.domain.flows.figures import FlowFigures, Given
from truejoin.domain.flows.flow import Flow

SUPPLY = load_world("tedarik")
METRICS = "/flows/supply-chain/metrics"
BEFORE_IT = ("requested", "approved", "received", "stored", "produced")


@pytest.fixture
def supply() -> Flow:
    """The supply world's flow with its goal."""
    return aimed(SUPPLY)


def aimed_site(folder: Path, least: int = 1) -> Site:
    """A site whose supply flow is certified with its places and its goal."""
    site = Site(folder, least=least)
    flow = aimed(SUPPLY, gathered(SUPPLY.flow, PLACES["tedarik"]))
    asyncio.run(site.served.flows.certify(flow, "tedarik", by="ayse"))
    return site


# -- the definition --------------------------------------------------------------------


@pytest.mark.parametrize(("world", "name"), WORLD_FLOWS)
def test_a_definition_that_says_no_goal_is_what_it_was_to_the_letter(world, name) -> None:
    flow = load_world(world).flows[name]
    assert flow.goal is None and flow.before_goal == ()
    assert flow.definition == BEFORE[name]["definition"]
    assert hashed(write_flow(flow)) == BEFORE[name]["file"]


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("name", WORLDS)
def test_a_goal_changes_the_digest_and_no_statement(name, dialect) -> None:
    world = load_world(name)
    flow = changed(world.flow, dialect=dialect)
    said = aimed(world, flow)
    assert said.definition != flow.definition
    for compiler in (SqlglotFlowCompiler(), SqlglotFlowCheckCompiler()):
        assert compiler.compile(said) == compiler.compile(flow)


def test_it_is_written_to_a_file_and_kept_and_read_back(tmp_path: Path, supply: Flow) -> None:
    text = write_flow(supply)
    assert "\ngoal: delivered\n" in text and read_flow(text) == supply
    served = Served(tmp_path, "tedarik")
    asyncio.run(served.flows.certify(supply, "tedarik", by="ayse"))
    (kept,) = FileFlowStore(served.folder).all()
    assert kept.flow.goal == "delivered" and kept.flow.before_goal == BEFORE_IT
    assert kept.flow.status == "certified" and kept.flow.digest == supply.digest


# -- the figures -----------------------------------------------------------------------


@pytest.mark.parametrize("name", WORLDS)
async def test_the_goals_figures_are_those_worked_out_by_hand(tmp_path: Path, name: str) -> None:
    served = Served(tmp_path, name, least=1)
    assert await check_goal(load_world(name), served.flows, name) >= 3


async def read(folder: Path, least: int, flow: Flow | None = None, **asked: Any) -> FlowFigures:
    served, june = Served(folder, "tedarik", least=least), moments_of(JUNE)
    flow = flow or aimed(SUPPLY)
    await served.flows.certify(flow, "tedarik", by="ayse")
    reading = await served.flows.read(flow.name, "tedarik", june["from"], june["to"], **asked)
    return reading.figures


async def test_what_waits_is_judged_as_one_figure_and_not_by_its_stages(tmp_path: Path) -> None:
    # 3,500 of six orders, in stages of which none has three.
    figures = await read(tmp_path, least=3)
    held = [stage for stage in BEFORE_IT if figures.amounts["amount"][stage].below]
    assert len(held) == 4
    assert figures.goal is not None and figures.goal.waiting["amount"] == Given(3500)


async def test_what_waits_is_held_back_when_it_is_about_too_few(tmp_path: Path) -> None:
    given = await read(tmp_path / "six", least=6)
    assert given.goal is not None and given.goal.waiting["amount"] == Given(3500)
    held = await read(tmp_path / "seven", least=7)
    assert held.goal is not None and held.goal.waiting["amount"] == Given(None, below=7)
    assert held.goal.reached == held.inflow["delivered"] == Given(None, below=7)


async def test_nothing_stands_before_a_goal_that_is_the_first_stage(tmp_path: Path) -> None:
    figures = await read(tmp_path, least=5, flow=changed(SUPPLY.flow, goal="requested"))
    assert figures.goal is not None and figures.goal.waiting == {"amount": Given(0)}


async def test_the_goals_figures_are_counted_and_are_the_stage_views_only(tmp_path: Path) -> None:
    flow = aimed(SUPPLY, gathered(SUPPLY.flow, PLACES["tedarik"]))
    fine = await read(tmp_path / "stage", least=1, flow=flow)
    plain = await read(tmp_path / "plain", least=1, flow=SUPPLY.flow)
    assert plain.goal is None and fine.count == plain.count + 2
    assert (await read(tmp_path / "place", least=1, flow=flow, by="place")).goal is None


# -- the routes ------------------------------------------------------------------------


def test_the_route_gives_the_goal_by_stage_only(tmp_path: Path) -> None:
    site = aimed_site(tmp_path)
    fine, placed = site.get(METRICS).json(), site.get(METRICS, by="place").json()
    assert fine["goal"] == {
        "stage": "delivered",
        "reached": {"value": 4},
        "waiting": {"amount": {"value": 3500}},
    }
    assert "goal" not in placed
    stage_read, place_read = site.served.events()
    assert stage_read["row_count"] == 1 + 7 * 4 + len(fine["transitions"]) * 2 + 3 + 2
    assert place_read["row_count"] == 1 + 5 * 4 + len(placed["transitions"]) * 2 + 3


def test_the_route_holds_the_goals_figures_back_as_any_other(tmp_path: Path) -> None:
    said = aimed_site(tmp_path, least=7).get(METRICS).json()["goal"]
    hidden = {"value": None, "below": 7}
    assert said == {"stage": "delivered", "reached": hidden, "waiting": {"amount": hidden}}


def test_a_flow_with_no_goal_answers_as_it_did(tmp_path: Path) -> None:
    plain, said = Site(tmp_path / "plain", least=1), aimed_site(tmp_path / "aimed")
    assert "goal" not in plain.get("/flows/supply-chain").json()["definition"]
    was, now = plain.get(METRICS).json(), said.get(METRICS).json()
    assert "goal" not in was
    assert {**now, "goal": None, "digest": None} == {**was, "goal": None, "digest": None}
    assert list(now) == [*was, "goal"]
    assert "goal" not in plain.get("/flows/work-orders/metrics").json()


def test_a_flow_is_told_with_its_goal(tmp_path: Path) -> None:
    look = aimed_site(tmp_path).get("/flows/supply-chain").json()
    assert look["definition"]["goal"] == "delivered"


# -- the commands ----------------------------------------------------------------------


def test_the_commands_say_the_goal_in_one_line_when_there_is_one(
    tmp_path: Path, supply: Flow
) -> None:
    desk, line = Desk(tmp_path), "its goal is the stage delivered"
    for said in (desk.on("check"), desk.on("certify"), desk.run("show", "supply-chain")):
        assert said.exit_code == 0 and "its goal" not in said.output
    desk.file.write_text(write_flow(supply), encoding="utf-8")
    checked, certified = desk.on("check"), desk.on("certify", "--by", "ayse")
    for said in (checked, certified):
        assert said.exit_code == 0 and said.output.count(f"  {line}\n") == 1, said.output
        # With the rules, before what the checks say.
        assert said.output.index("shared: by_line") < said.output.index(line)
        assert said.output.index(line) < said.output.index("read at")
    shown = desk.run("show", "supply-chain").output
    assert f"# {line}\n" in shown and read_flow(shown).goal == "delivered"


def test_another_goal_than_the_certified_one_is_said(tmp_path: Path, supply: Flow) -> None:
    desk, note = Desk(tmp_path), "its goal is not that of the certified supply-chain"

    def said(flow: Flow, command: str = "check") -> str:
        desk.file.write_text(write_flow(flow), encoding="utf-8")
        return desk.on(command).output

    assert note not in said(supply)  # nothing is certified yet
    assert note not in said(SUPPLY.flow, "certify") and note not in said(SUPPLY.flow)
    assert f"  note  {note}: that one says none\n" in said(supply)
    # Before anything is kept: the certified one is the one before.
    assert f"  note  {note}: that one says none\n" in said(supply, "certify")
    assert note not in said(supply)
    for other in (changed(supply, goal="stored"), SUPPLY.flow):
        assert f"  note  {note}: certified with the stage delivered\n" in said(other)
