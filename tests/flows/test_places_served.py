"""A flow's places served and certified: the route, the service and the commands.

What the place view's figures are is held in ``adapters/test_places.py``.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from tests.flows.adapters.test_places import PLACES, across_and_inside, gathered, summed
from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.support import Served, load_world, moments_of
from tests.flows.test_commands import Desk
from tests.flows.test_masking import L_MONEY, Installation, get
from tests.flows.test_routes import JUNE, Site
from tests.flows.test_service import Counting
from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
from truejoin.application.flows.statements import Statements
from truejoin.domain.flows.flow import Flow
from truejoin.ports.flow_sql import FlowSqlError

SUPPLY = load_world("tedarik")
GATHERED = gathered(SUPPLY.flow, PLACES["tedarik"])
ORDER = ["vendor", "warehouse", "factory", "customer", "returned"]
METRICS = "/flows/supply-chain/metrics"


async def certify(served: Served, flow: Flow = GATHERED) -> None:
    await served.flows.certify(flow, "tedarik", by="ayse")


def placed_site(folder: Path, least: int = 1) -> Site:
    """A site whose supply flow is certified with its places."""
    site = Site(folder, least=least)
    asyncio.run(certify(site.served))
    return site


@pytest.fixture
def site(tmp_path: Path) -> Site:
    return placed_site(tmp_path)


def values(figures: dict[str, Any]) -> dict[str, float]:
    return {name: figure["value"] for name, figure in figures.items()}


# -- the route -------------------------------------------------------------------------


def test_by_place_gives_the_same_shape_with_places_for_stages(site: Site) -> None:
    fine, said = site.get(METRICS).json(), site.get(METRICS, by="place").json()
    assert (fine["by"], said["by"]) == ("stage", "place")
    assert fine == site.get(METRICS, by="stage").json()
    assert said.keys() == fine.keys() and said["counted"] == fine["counted"] == {"value": 11}
    by_hand = SUPPLY.expected
    for figure in ("stock", "inflow", "outflow"):
        assert list(said[figure]) == ORDER
    assert {k: v for k, v in values(said["stock"]).items() if v} == summed(
        SUPPLY, by_hand["stock"]["gives"]["as_of"]
    )
    assert list(said["measures"]["amount"]["amount"]) == ORDER
    across, inside = across_and_inside(SUPPLY, by_hand["transitions"]["gives"]["june"])
    assert inside  # some moves are within a place, and are none here
    moves = [(move["from"], move["to"]) for move in said["transitions"]]
    assert {
        " > ".join(move): one["objects"]["value"]
        for move, one in zip(moves, said["transitions"], strict=True)
    } == across
    assert moves == sorted(moves, key=lambda m: (ORDER.index(m[0]), ORDER.index(m[1])))
    # How late an entry is stays a stage's.
    assert said["late"] == fine["late"] and list(said["late"]) == ["received"]


def test_a_view_there_is_none_of_is_refused_as_any_bad_word_is(site: Site) -> None:
    for wrong in ("places", "Place", "", "stage,place"):
        refused = site.get(METRICS, by=wrong)
        assert refused.status_code == 422, wrong
        assert refused.json()["detail"][0]["loc"] == ["query", "by"]
    assert site.served.events() == []


def test_a_flow_with_no_place_answers_by_place_with_each_stage_as_its_own(tmp_path: Path) -> None:
    site = Site(tmp_path, least=3)
    fine, said = site.get(METRICS).json(), site.get(METRICS, by="place").json()
    assert said == {**fine, "by": "place"}
    places = site.get("/flows/supply-chain").json()["places"]
    assert places == [{"name": s.id, "stages": [s.id]} for s in SUPPLY.flow.stages]


def test_a_flow_is_told_with_its_places_in_order(site: Site) -> None:
    said = site.get("/flows/supply-chain").json()
    assert said["places"] == [
        {"name": "vendor", "stages": ["requested", "approved"]},
        {"name": "warehouse", "stages": ["received", "stored"]},
        {"name": "factory", "stages": ["produced"]},
        {"name": "customer", "stages": ["delivered"]},
        {"name": "returned", "stages": ["returned"]},
    ]
    stages = said["definition"]["stages"]
    assert stages[0]["place"] == "vendor" and "place" not in stages[-1]
    assert said["digest"] == GATHERED.digest != SUPPLY.flow.digest


def test_a_flow_of_today_is_given_by_place(site: Site) -> None:
    orders = gathered(SUPPLY.flows["work-orders"], {"shop": ["waiting", "running"]})
    asyncio.run(certify(site.served, orders))
    said = site.get("/flows/work-orders/metrics", by="place").json()
    by_hand = SUPPLY.expected["snapshots"]["stock"]["gives"]
    assert values(said["stock"]) == {
        "shop": by_hand["waiting"] + by_hand["running"],
        "finished": by_hand["finished"],
    }
    assert "only today's state" in said["without"] and said["transitions"] == []


def test_a_places_own_number_says_whether_it_is_a_small_group(tmp_path: Path) -> None:
    # Three wait at the vendor's: two stages of fewer than three, and a place of three.
    site = placed_site(tmp_path, least=3)
    stock = SUPPLY.expected["stock"]["gives"]["as_of"]
    assert 0 < stock["approved"] < 3 and stock["requested"] + stock["approved"] == 3
    hidden = {"value": None, "below": 3}
    fine, said = site.get(METRICS).json(), site.get(METRICS, by="place").json()
    assert fine["stock"]["approved"] == hidden
    assert said["stock"]["vendor"] == {"value": 3}
    amount = SUPPLY.expected["amount"]["gives"]["as_of"]
    assert said["measures"]["amount"]["amount"]["vendor"]["value"] == float(
        amount["requested"]
    ) + float(amount["approved"])
    # And a place of fewer is held back as a stage is.
    assert 0 < stock["received"] + stock["stored"] < 3
    assert said["stock"]["warehouse"] == hidden
    assert said["measures"]["amount"]["amount"]["warehouse"] == hidden


def test_row_rules_close_the_place_view_as_the_other(site: Site) -> None:
    for by in ("stage", "place"):
        refused = site.get(METRICS, key="k-ruled", by=by)
        assert refused.status_code == 403 and "row rules" in refused.json()["detail"]
    one, other = site.served.events()
    apart = {"at", "request_id"}
    assert {k: v for k, v in one.items() if k not in apart} == {
        k: v for k, v in other.items() if k not in apart
    }
    assert other["status"] == 403 and other["flow"] == "supply-chain"


def test_a_mask_closes_the_place_view_as_the_other(tmp_path: Path) -> None:
    here = Installation(tmp_path, L_MONEY)
    asyncio.run(certify(here.served))
    with here.running() as client:
        here.served.factory.accounts.clear()
        said = [get(client, "okur", "/supply-chain/metrics", **by) for by in ({}, {"by": "place"})]
        assert [one.status_code for one in said] == [403, 403]
        assert said[0].json() == said[1].json()
        assert here.served.factory.accounts == []  # and the source was asked nothing
        assert get(client, "finans", "/supply-chain/metrics", by="place").status_code == 200
    assert [event["flow"] for event in here.refusals()] == ["supply-chain"] * 2


def test_a_read_by_place_is_one_event_of_names_and_counts(site: Site) -> None:
    said = site.get(METRICS, by="place").json()
    (event,) = site.served.events()
    assert (event["action"], event["flow"]) == ("read", "supply-chain")
    moves = len(said["transitions"])
    assert event["row_count"] == 1 + 5 * 4 + moves * 2 + 3
    assert "vendor" not in json.dumps(event) and "SELECT" not in json.dumps(event)


# -- the service -----------------------------------------------------------------------


async def test_each_view_is_written_once_and_kept_by_itself(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served)
    compiler = Counting()
    flows = replace(served.flows, compiler=compiler)
    june = moments_of(JUNE)

    async def read(by: Any) -> Any:
        reading = await flows.read("supply-chain", "tedarik", june["from"], june["to"], by=by)
        assert reading.by == by
        return list(reading.figures.stock)

    assert await read("stage") == [stage.id for stage in GATHERED.stages]
    assert len(compiler.compiled) == 1
    for _ in range(2):
        assert await read("place") == ORDER
        assert await read("stage") == [stage.id for stage in GATHERED.stages]
    assert compiler.compiled == [GATHERED.digest] * 2


async def test_a_flow_with_no_place_has_one_view_and_forgetting_takes_both() -> None:
    compiler = Counting()
    statements = Statements(compiler)
    assert await statements.of(SUPPLY.flow, "place") is await statements.of(SUPPLY.flow)
    fine, placed = await statements.of(GATHERED), await statements.of(GATHERED, "place")
    assert fine != placed and len(statements) == len(compiler.compiled) == 3
    statements.keep_only([GATHERED])
    assert len(statements) == 2 and await statements.of(GATHERED, "place") is placed
    statements.keep_only([])
    assert len(statements) == 0


async def test_a_flow_that_cannot_be_read_by_place_is_not_certified(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    flow = changed(GATHERED, objects__production__table="tj_in_place")
    for asked in (
        served.flows.check(flow, "tedarik"),
        served.flows.certify(flow, "tedarik", by="ayse"),
    ):
        with pytest.raises(FlowSqlError, match="'tj_in_place' has the name of a step"):
            await asked
    assert served.flows.kept() == []


# -- the commands ----------------------------------------------------------------------

TOLD = (
    "its stages are gathered into these places:",
    "  vendor: requested, approved",
    "  warehouse: received, stored",
    "  factory: produced",
    "  customer: delivered",
    "  returned: a stage with no place, its own",
)


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    desk = Desk(tmp_path)
    desk.file.write_text(write_flow(GATHERED), encoding="utf-8")
    return desk


def test_whoever_checks_or_certifies_is_told_the_places(desk: Desk) -> None:
    told = "\n".join(f"  {line}" for line in TOLD)
    checked = desk.on("check")
    assert checked.exit_code == 0 and told in checked.output
    assert desk.served.flows.kept() == []
    said = desk.on("certify", "--by", "ayse")
    assert said.exit_code == 0 and told in said.output, said.output
    # With the rules, before what the checks say and before it is kept.
    assert said.output.index("shared: by_line") < said.output.index(TOLD[0])
    assert said.output.index(TOLD[-1]) < said.output.index("read at")
    kept = desk.served.flows.kept_as("supply-chain").flow
    assert kept.places == GATHERED.places and kept.status == "certified"
    (event,) = desk.served.events()
    assert event["change"] == f"flow certify {GATHERED.digest}"


def test_show_says_each_stages_place(desk: Desk) -> None:
    desk.on("certify", "--by", "ayse")
    shown = desk.run("show", "supply-chain").output
    assert "\n".join(f"# {line}" for line in TOLD) in shown
    assert shown.count("place: warehouse") == 2
    again = read_flow(shown)
    assert again.status == "certified" and again.places == GATHERED.places


def test_other_places_than_the_certified_ones_are_said(desk: Desk) -> None:
    note = "its places are not those of the certified supply-chain"
    assert note not in desk.on("certify", "--by", "ayse").output
    assert note not in desk.on("check").output
    desk.file.write_text(write_flow(SUPPLY.flow), encoding="utf-8")  # they are gone from it
    said = desk.on("certify", "--by", "ayse").output
    assert f"{note}: certified with vendor: requested, approved; warehouse:" in said
    assert "gathered into" not in said
    desk.file.write_text(write_flow(GATHERED), encoding="utf-8")
    assert f"{note}: that one says none" in desk.on("check").output


def test_a_flow_with_no_place_is_told_and_shown_as_it_was(desk: Desk) -> None:
    desk.file.write_text(write_flow(SUPPLY.flow), encoding="utf-8")
    for said in (desk.on("certify", "--by", "ayse"), desk.run("show", "supply-chain")):
        assert said.exit_code == 0 and "gathered" not in said.output
        assert "its places" not in said.output and "place:" not in said.output
