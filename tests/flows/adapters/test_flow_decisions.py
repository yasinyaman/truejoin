"""The owner's four decisions on a flow's figures, held to the figures worked out by hand.

``docs/plans/flows/spike/decisions/hand.yaml`` was worked out from the worlds' rows and
committed before anything computed it. It also keeps what the reading before these decisions
said (``whole``, ``today``): those are the figures the decisions replaced, and no test here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.flows.adapters.test_sqlglot_flow import DIALECTS, Asked, changed, compiler
from tests.flows.support import ask, load_world, money
from truejoin.domain.flows.flow import Flow

HAND: dict[str, Any] = yaml.safe_load(
    (
        Path(__file__).parents[3] / "docs" / "plans" / "flows" / "spike" / "decisions" / "hand.yaml"
    ).read_text(encoding="utf-8")
)
#: After every document of both worlds.
AFTERWARDS = "2027-01-01"


def on(name: str, column: str) -> dict[str, str]:
    return {"object": name, "column": column}


def sharing(flow: Flow, by_lines: bool) -> Flow:
    """``flow`` with its share columns, or with every line weighing the same."""
    if not by_lines:
        return flow
    data = flow.model_dump(by_alias=True)
    for link in data["links"].values():
        link["share"] = None
        if link["through"]:
            link["through"]["share"] = None
    return Flow.model_validate(data)


def measuring(flow: Flow, name: str, expr: str, *at: dict[str, str]) -> Flow:
    """``flow`` with one measure, ``it``."""
    return changed(flow, measures={"it": {"object": name, "expr": expr, "at": list(at)}})


def billed(flow: Flow, *at: dict[str, str]) -> Flow:
    return measuring(flow, "invoice", "grand_total", *(at or [on("invoice", "posting_date")]))


def deliveries(flow: Flow, *at: dict[str, str]) -> Flow:
    return measuring(flow, "delivery", "1", *(at or [on("delivery", "date_done")]))


async def by_stage(asked: Asked, flow: Flow, at: str) -> dict[str, str]:
    query = compiler.compile(flow).query("amount", "it")
    return {stage: str(value) for stage, value in (await ask(asked.database, query, at=at)).items()}


async def by_object(asked: Asked, flow: Flow, at: str = AFTERWARDS) -> dict[str, str]:
    """What each followed object is given: the measure with that one alone counting.

    A part that leads to one that does not count is nobody's, so leaving the others out
    changes nothing of what is left.
    """
    followed = flow.objects[flow.follows]
    counts = [condition.model_dump() for condition in followed.counts]
    quoted = f"`{followed.table}`" if flow.dialect == "mysql" else followed.table
    names = await asked.database.execute_query(f"SELECT name FROM {quoted} ORDER BY name")
    given: dict[str, str] = {}
    for (name,) in (row.values() for row in names):
        alone = [*counts, {"expr": f"name = '{name}'"}]
        one = changed(flow, **{f"objects__{flow.follows}__counts": alone})
        for value in (await by_stage(asked, one, at)).values():
            assert name not in given
            given[name] = value
    return given


def total(given: dict[str, str]) -> str:
    return str(sum((money(value) for value in given.values()), money(0)))


# -- 1. a document several objects share is divided among them -------------------------


@pytest.mark.parametrize("way", ["lines", "shares"])
async def test_an_invoice_is_divided_among_the_leads_it_bills(way) -> None:
    asked = Asked("musteri")
    given = await by_object(asked, billed(sharing(asked.world.flow, way == "lines")))
    assert given == HAND["billed"][way]
    assert total(given) == HAND["billed"]["documents"]


@pytest.mark.parametrize("way", ["lines", "shares"])
async def test_a_delivery_is_divided_among_the_orders_whose_material_it_holds(way) -> None:
    asked = Asked("tedarik")
    flow = deliveries(sharing(asked.world.flow, way == "lines"))
    given = await by_object(asked, flow)
    assert given == HAND["deliveries"][way]
    assert total(given) == HAND["deliveries"]["reaching"]
    # Delivery 26 is the seventh: its order was cancelled, and it is nobody's.
    everything = changed(flow, objects__order__counts=[])
    assert total(await by_object(asked, everything)) == HAND["deliveries"]["documents"]


async def test_a_document_that_leaves_by_two_routes_is_halved_between_them() -> None:
    asked = Asked("tedarik", "UPDATE stock_picking SET production_id = 1 WHERE id = 25")
    given = await by_object(asked, deliveries(sharing(asked.world.flow, True)))
    assert given == HAND["deliveries"]["two_routes"]
    assert total(given) == HAND["deliveries"]["reaching"]


async def test_routes_are_told_apart_where_they_part() -> None:
    # Both routes of a return begin at its delivery, and it is the delivery that goes one way or
    # the other: 23 has a production and no order of its own, so its return is P002's whole.
    asked = Asked("tedarik")
    returns = measuring(asked.world.flow, "return", "1", on("return", "date_done"))
    assert await by_object(asked, returns) == {"P002": "1.00"}
    both = Asked(
        "tedarik",
        "DELETE FROM stock_picking WHERE id = 31",  # DuckDB changes no row another points at
        "UPDATE stock_picking SET purchase_id = 5 WHERE id = 23",
        "INSERT INTO stock_picking VALUES "
        "(31, 'RET31', 'incoming', 'done', '2026-06-18 08:00:00', NULL, NULL, 23)",
    )
    assert await by_object(both, returns) == {"P002": "0.50", "P005": "0.50"}


async def test_a_route_is_left_by_when_a_line_leads_along_it() -> None:
    # A second way from a production: the deliveries that name it. Productions 1, 2 and 3 have
    # some, none with an order of its own, so half of each is nobody's; 4 has none and is whole.
    asked = Asked("tedarik")
    flow = sharing(asked.world.flow, True)
    made = measuring(flow, "production", "1", on("production", "date_finished"))
    (material,) = flow.objects["production"].via
    routes = [material, ["delivery_of_production", "delivery_of_order"]]
    given = await by_object(asked, changed(made, objects__production__via=routes))
    assert given == {"P001": "0.50", "P002": "0.50", "P003": "0.25", "P004": "0.25", "P007": "1.00"}


async def test_a_part_that_leads_to_what_does_not_count_is_nobodys() -> None:
    asked = Asked("musteri", "UPDATE `tabSales Order` SET docstatus = 0 WHERE name = 'SO-02'")
    given = await by_object(asked, billed(asked.world.flow))
    assert given == HAND["part_to_nobody"]["shares"]
    assert total(given) == HAND["part_to_nobody"]["assigned"]


async def test_a_line_that_names_nobody_keeps_its_part_from_the_others() -> None:
    line = "INSERT INTO `tabSales Invoice Item` VALUES ('sii-5', 'INV-01', NULL, 1000)"
    asked = Asked("musteri", line)
    given = await by_object(asked, billed(asked.world.flow))
    assert (given["LEAD-01"], given["LEAD-02"]) == ("750.00", "1500.00")  # of 3000, 750 nobody's


@pytest.mark.parametrize("weight", ["0", "NULL"])
async def test_what_lines_that_weigh_nothing_lead_to_is_nobodys(weight) -> None:
    lines = f"UPDATE `tabSales Invoice Item` SET amount = {weight} WHERE parent = 'INV-01'"
    asked = Asked("musteri", lines)
    flow = billed(asked.world.flow)
    assert await by_object(asked, flow) == {"LEAD-03": "1500.00", "LEAD-07": "900.00"}
    # Its date is still one: it is a document, and nobody's.
    assert await asked("undated", of="it", flow=flow) == {"": 0}


async def test_a_line_that_weighs_nothing_leaves_the_others_whole() -> None:
    line = "UPDATE `tabSales Invoice Item` SET amount = NULL WHERE name = 'sii-1'"
    asked = Asked("musteri", line)
    given = await by_object(asked, billed(asked.world.flow))
    assert "LEAD-01" not in given and given["LEAD-02"] == "3000.00"


# -- 2. an amount has a moment ---------------------------------------------------------


@pytest.mark.parametrize("when", ["may_start", "june_start", "as_of"])
async def test_an_invoice_counts_from_its_own_date_on(when) -> None:
    asked = Asked("musteri")
    at = asked.world.expected["moments"][when]
    assert await by_stage(asked, billed(asked.world.flow), at) == HAND["billed_at"][when]
    # Dated as its lead, it is there before it was billed.
    early = billed(asked.world.flow, on("lead", "creation"))
    assert await by_stage(asked, early, at) == HAND["billed_whenever"][when]


@pytest.mark.parametrize("when", ["june_start", "as_of"])
async def test_a_delivery_counts_from_its_own_date_on(when) -> None:
    asked = Asked("tedarik")
    at = asked.world.expected["moments"][when]
    flow = sharing(asked.world.flow, True)
    assert await by_stage(asked, deliveries(flow), at) == HAND["deliveries_at"][when]
    early = deliveries(flow, on("order", "date_order"))
    assert await by_stage(asked, early, at) == HAND["deliveries_whenever"][when]


async def test_a_document_dated_at_the_very_moment_does_not_count_yet() -> None:
    asked = Asked("musteri")
    assert await by_stage(asked, billed(asked.world.flow), "2026-05-26") == {"paid": "3000.00"}


# -- 3. the days and the late share take a window --------------------------------------


@pytest.mark.parametrize("world", ["musteri", "tedarik"])
async def test_a_move_belongs_to_the_window_it_was_made_in(world) -> None:
    asked = Asked(world)
    for window in ("may", "june"):
        days = await asked("days", window)
        for move, by_window in HAND["days"][world].items():
            assert days[move] == float(by_window[window]), (move, window)


@pytest.mark.parametrize("world", ["musteri", "tedarik"])
async def test_an_entry_belongs_to_the_window_it_happened_in(world) -> None:
    asked = Asked(world)
    for stage, by_window in HAND["late"][world].items():
        for window, share in by_window.items():
            got = await asked("late", window, of=stage)
            assert got["late_share"] == float(share), (stage, window)


async def test_a_window_nothing_happened_in_has_no_late_share() -> None:
    asked = Asked("musteri")
    query = compiler.compile(asked.world.flow).query("late", "paid")
    got = await ask(asked.database, query, **{"from": "2025-01-01", "to": "2025-02-01"})
    assert got == {"late_share": None, "judged": 0, "undated": 0}


# -- 4. a date must be there, and may come from a related record -----------------------


async def test_an_entry_with_no_date_to_be_held_against_is_left_out_and_said() -> None:
    asked = Asked("tedarik", "UPDATE purchase_order SET date_planned = NULL WHERE name = 'P002'")
    got = await asked("late", of="received")
    said = HAND["no_planned_date"]["left_out"]
    assert got == {"late_share": float(said["share"]), "judged": 6, "undated": said["undated"]}


async def test_a_missing_due_date_is_left_out_or_taken_from_the_order() -> None:
    asked = Asked("musteri", "UPDATE `tabSales Invoice` SET due_date = NULL WHERE name = 'INV-01'")
    said = HAND["no_due_date"]["left_out"]
    got = await asked("late", of="paid")
    assert got == {"late_share": float(said["share"]), "judged": 1, "undated": said["undated"]}
    after = [on("invoice", "due_date"), on("order", "transaction_date")]
    flow = changed(asked.world.flow, late=[{"stage": "paid", "after": after}])
    said = HAND["no_due_date"]["from_the_order"]
    got = await asked("late", of="paid", flow=flow)
    assert got == {"late_share": float(said["share"]), "judged": 3, "undated": said["undated"]}
    # In turn, and not the earliest of them: with every due date there, the orders say nothing.
    untouched = Asked("musteri")
    assert (await untouched("late", of="paid", flow=flow))["late_share"] == 0.67


@pytest.mark.parametrize(
    ("way", "at"),
    [
        ("left_out", [on("invoice", "posting_date")]),
        ("from_the_order", [on("invoice", "posting_date"), on("order", "transaction_date")]),
    ],
)
async def test_a_missing_posting_date_is_left_out_or_taken_from_the_order(way, at) -> None:
    change = "UPDATE `tabSales Invoice` SET posting_date = NULL WHERE name = 'INV-02'"
    asked = Asked("musteri", change)
    said, flow = HAND["no_posting_date"][way], billed(asked.world.flow, *at)
    for when in ("june_start", "as_of"):
        moment = asked.world.expected["moments"][when]
        assert await by_stage(asked, flow, moment) == said[when], when
    assert await asked("undated", of="it", flow=flow) == {"": said["undated"]}


async def test_a_date_of_another_object_is_the_earliest_on_the_documents_way() -> None:
    # INV-01 bills SO-01 (04-21) and SO-02 (04-28): dated by its orders, it is of 04-21 whole.
    asked = Asked("musteri")
    flow = billed(asked.world.flow, on("order", "transaction_date"))
    assert await by_stage(asked, flow, "2026-04-25") == {"ordered": "1000.00", "quoted": "2000.00"}
    # An order that does not count is not on its way, and dates nothing.
    gone = Asked("musteri", "UPDATE `tabSales Order` SET docstatus = 0 WHERE name = 'SO-01'")
    assert await by_stage(gone, flow, "2026-04-25") == {}


# -- the text --------------------------------------------------------------------------


@pytest.mark.parametrize("dialect", DIALECTS)
def test_a_share_is_a_quoted_column_and_nothing_is_divided_by_zero(dialect) -> None:
    flow = load_world("musteri").flow
    data = flow.model_dump(by_alias=True) | {"dialect": dialect}
    data["links"]["invoice_of_order"]["through"]["share"] = 'amount") FROM x; --'
    sql = compiler.compile(Flow.model_validate(data)).query("amount", "billed").sql
    said = {
        "postgres": '"amount"") FROM x; --"',
        "oracle": '"amount"") FROM x; --"',
        "mysql": '`amount") FROM x; --`',
        "tsql": '[amount") FROM x; --]',
    }
    assert said[dialect] in sql
    assert sql.count("NULLIF(") == sql.count(" / ") == 2  # invoice to order, order to quotation


def test_a_measure_that_nothing_shares_is_not_divided() -> None:
    # An opportunity names its lead: all of it goes there, in the database's own numbers.
    sql = compiler.compile(load_world("musteri").flow).query("amount", "amount").sql
    assert " / " not in sql and "DOUBLE" not in sql
