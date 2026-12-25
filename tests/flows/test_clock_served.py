"""A flow that says its clock, certified, kept, read and told."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from tests.flows.adapters.test_clock import HAND
from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.support import Served, load_world, moments_of
from tests.flows.test_commands import Desk
from tests.flows.test_routes import Site
from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
from truejoin.application.flows.service import FlowMisfitError, FlowWindowError

SUPPLY = load_world("tedarik")
CLOCKED = changed(SUPPLY.flow, clock=HAND["clock"])
JUNE = moments_of(HAND["windows"]["june"])
SAID = "its days are those of Europe/Istanbul; a column with no time zone is read as UTC"


@pytest.fixture
def supply(tmp_path: Path) -> Served:
    return Served(tmp_path, "tedarik", least=1)


async def test_it_is_kept_and_read_by_the_businesss_months(supply: Served) -> None:
    kept = (await supply.flows.certify(CLOCKED, "tedarik", by="ayse")).stored
    assert kept.flow.clock == CLOCKED.clock and read_flow(write_flow(CLOCKED)) == CLOCKED
    read = await supply.flows.read("supply-chain", "tedarik", JUNE["from"], JUNE["to"])
    for figure, by_hand in (("stock", "as_of"), ("inflow", "june"), ("outflow", "june")):
        told = {name: one.value for name, one in getattr(read.figures, figure).items()}
        assert told == SUPPLY.expected[figure]["gives"][by_hand]
    months = await supply.flows.history(
        "supply-chain", "tedarik", end=JUNE["to"], count=2, every=1, unit="months"
    )
    may, june = months.moments
    assert (may.start, may.end) == (datetime(2026, 5, 1), JUNE["from"])
    assert {n: g.value for n, g in may.inflow.items()} == SUPPLY.expected["inflow"]["gives"]["may"]
    assert {n: g.value for n, g in june.stock.items()} == SUPPLY.expected["stock"]["gives"]["as_of"]
    with pytest.raises(FlowWindowError, match="without an offset"):
        aware = JUNE["to"].astimezone()
        await supply.flows.read("supply-chain", "tedarik", JUNE["from"], aware)


async def test_now_is_the_flows_and_not_the_servers(supply: Served) -> None:
    now = datetime.fromisoformat("2026-06-30T21:30:00+00:00")
    served = replace(supply.flows, clock=lambda: now)
    done = await served.certify(CLOCKED, "tedarik", by="ayse")
    assert done.checked.at == datetime(2026, 7, 1, 0, 30)
    past = await served.history("supply-chain", "tedarik", count=1)
    assert past.moments[-1].end == datetime(2026, 7, 1, 0, 30)


async def test_a_date_kept_as_text_is_refused_by_its_name(supply: Served) -> None:
    supply.factory.since["purchase_order", "date_planned"] = "character varying"
    with pytest.raises(FlowMisfitError, match="purchase_order.date_planned.*only a date"):
        await supply.flows.certify(CLOCKED, "tedarik", by="ayse")
    # A flow that says no clock is no other than it was.
    await supply.flows.certify(SUPPLY.flow, "tedarik", by="ayse")


def test_the_commands_say_it_before_it_is_certified_and_what_it_was(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    assert SAID not in desk.on("certify", "--by", "ayse").output
    desk.file.write_text(write_flow(CLOCKED), encoding="utf-8")
    checked = desk.on("check")
    assert SAID in checked.output and "by the clock of Europe/Istanbul" in checked.output
    note = "its clock is not that of the certified supply-chain"
    assert note in checked.output and "that one says none" in checked.output
    done = desk.on("certify", "--by", "ayse")
    assert done.exit_code == 0, done.output
    assert done.output.index(SAID) < done.output.index("Certified by")
    assert ", clock Europe/Istanbul from UTC" in desk.served.events()[-1]["change"]
    assert f"# {SAID}" in desk.run("show", "supply-chain").output
    assert note not in desk.on("check").output


def test_the_route_tells_it_with_the_definition(tmp_path: Path) -> None:
    site = Site(tmp_path)
    assert "clock" not in site.get("/flows/supply-chain").json()["definition"]
    asyncio.run(site.served.flows.certify(CLOCKED, "tedarik", by="ayse"))
    assert site.get("/flows/supply-chain").json()["definition"]["clock"] == HAND["clock"]
