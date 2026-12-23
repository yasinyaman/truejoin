"""What the checks say of the worlds' definitions, and of each with a mistake planted in it.

Held to ``docs/plans/flows/spike/checks/hand.yaml``, worked out from the rows before
anything asked them (two places in it are marked as corrected or found after the trial ran).
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

import pytest
import sqlglot
from sqlglot import exp

from bench.discovery.worlds import ENGINE_OF
from tests.flows.adapters.test_flow_decisions import billed, deliveries, measuring, on, sharing
from tests.flows.adapters.test_lines_name_one import BY_NO
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, FLOWS, Asked, changed
from tests.flows.support import (
    CHECKS_BY_HAND,
    SAYS,
    BindingDuckDb,
    ask,
    check_the_checks,
    figures_of,
    load_world,
    report_on,
    said_of,
    speaking,
)
from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.domain.flows.checks import CHECKS, blocking
from truejoin.domain.flows.flow import Flow
from truejoin.ports.dataset_sql import TableFacts
from truejoin.ports.flow_sql import FlowSqlError

compiler = SqlglotFlowCheckCompiler()
PLANTED, UNSEEN = CHECKS_BY_HAND["planted"], CHECKS_BY_HAND["unseen"]


async def report(asked: Asked, flow: Flow | None = None, **given: Any):
    return await report_on(asked.world, flow or asked.world.flow, asked.database, **given)


def at_least(said: str, wanted: str) -> bool:
    return SAYS.index(said) >= SAYS.index(wanted)


def counting(flow: Flow, name: str, *conditions: str) -> Flow:
    return changed(flow, **{f"objects__{name}__counts": [{"expr": c} for c in conditions]})


# -- the definitions as they are -------------------------------------------------------


@pytest.mark.parametrize(("name", "flow"), FLOWS)
async def test_the_checks_say_of_a_definition_what_was_worked_out_by_hand(name, flow) -> None:
    world = load_world(name)
    held = await check_the_checks(world, world.flows[flow], BindingDuckDb.holding(world))
    assert held == list(CHECKS_BY_HAND[flow])


async def test_every_check_is_asked_of_some_definition() -> None:
    asked = set()
    for name, flow in FLOWS:
        asked |= {check for check, _ in compiler.compile(load_world(name).flows[flow]).queries}
    # No line of the worlds names a record by other than its key: there is nothing to ask of it.
    # test_lines_name_one.py asks it of flows whose lines do.
    assert asked == set(CHECKS) - {"lines_name_one"}
    by_number = {check for check, _ in compiler.compile(BY_NO).queries}
    assert "lines_name_one" in by_number and asked | by_number == set(CHECKS)


# -- one mistake planted ---------------------------------------------------------------


async def test_a_route_left_out() -> None:
    asked, by_hand = Asked("tedarik"), PLANTED["no_straight_route"]
    data = asked.world.flow.model_dump(by_alias=True)
    del data["links"]["delivery_of_order"]
    for name in ("delivery", "return"):
        routes = data["objects"][name]["via"]
        data["objects"][name]["via"] = [r for r in routes if "delivery_of_order" not in r]
    flow = Flow.model_validate(data)
    june = await asked("inflow", "june", flow=flow)
    assert june["delivered"] == by_hand["figure"]["inflow_june_delivered"]
    found = await report(asked, flow)
    delivery = figures_of(found, "routes_reach")["delivery"]
    assert delivery == by_hand["routes_reach"]["delivery"]
    assert at_least(said_of(found)["routes_reach"], by_hand["says"])


async def test_a_share_left_out() -> None:
    asked, by_hand = Asked("musteri"), PLANTED["no_share"]
    data = asked.world.flow.model_dump(by_alias=True)
    data["links"]["invoice_of_order"]["through"]["share"] = None
    flow = Flow.model_validate(data)
    # INV-01's 3000 halved between its two orders, where its lines say 1000 and 2000.
    lone = counting(flow, "lead", "name = 'LEAD-01'")
    assert (await asked("amount", "as_of", of="billed", flow=lone))["paid"] == 1500
    found = await report(asked, flow)
    assert figures_of(found, "link_fans") == by_hand["link_fans"]
    assert at_least(found.of("link_fans", "invoice_of_order").outcome, by_hand["says"])
    # With the share written it fans as much, and there is nothing to warn of.
    assert (await report(asked)).of("link_fans", "invoice_of_order").outcome == "info"


async def test_stages_in_the_wrong_order() -> None:
    asked, by_hand = Asked("tedarik"), PLANTED["stages_swapped"]
    stages = [stage.model_dump() for stage in asked.world.flow.stages]
    stages[1], stages[2] = stages[2], stages[1]
    found = await report(asked, changed(asked.world.flow, stages=stages))
    assert figures_of(found, "order_holds") == by_hand["order_holds"]
    assert at_least(said_of(found)["order_holds"], by_hand["says"])


async def test_an_object_with_no_first_date() -> None:
    by_hand = PLANTED["no_first_date"]
    change = "UPDATE purchase_order SET date_order = NULL WHERE name = 'P011'"
    found = await report(Asked("tedarik", change))
    assert figures_of(found, "stages_cover") == by_hand["stages_cover"]
    assert at_least(said_of(found)["stages_cover"], by_hand["says"])


def waiting(flow: Flow, where: str) -> Flow:
    first, *others = [stage.model_dump() for stage in flow.stages]
    return changed(flow, stages=[first | {"where": where}, *others])


async def test_a_state_no_stage_covers() -> None:
    asked, by_hand = Asked("tedarik"), PLANTED["state_not_covered"]
    flow = waiting(asked.world.flows["work-orders"], "state = 'ready'")
    found = await report(asked, flow)
    assert figures_of(found, "stages_cover") == by_hand["stages_cover"]
    assert at_least(said_of(found)["stages_cover"], by_hand["says"])


async def test_a_state_two_stages_cover() -> None:
    asked = Asked("tedarik")
    flow = waiting(asked.world.flows["work-orders"], "state IN ('pending', 'ready', 'progress')")
    found = (await report(asked, flow)).of("stages_cover")
    assert (found.outcome, found.detail) == ("stop", {"in_no_stage": 0, "in_several": 1})


async def test_a_log_value_written_wrong() -> None:
    asked, by_hand = Asked("musteri"), PLANTED["wrong_log_value"]
    stages = [stage.model_dump() for stage in asked.world.flow.stages]
    next(stage for stage in stages if stage["id"] == "lost")["becomes"] = "Closed"
    found = await report(asked, changed(asked.world.flow, stages=stages))
    assert figures_of(found, "has_objects") == by_hand["has_objects"]
    assert at_least(said_of(found)["has_objects"], by_hand["says"])
    assert found.of("has_objects").detail["stages"] == ["lost"]


@pytest.mark.parametrize("name", ["supply-chain", "work-orders"])
async def test_a_condition_nothing_meets(name) -> None:
    asked, by_hand = Asked("tedarik"), PLANTED["nothing_counts"]
    flow = asked.world.flows[name]
    found = await report(asked, counting(flow, flow.follows, "state = 'nope'"))
    assert figures_of(found, "has_objects")["objects"] == by_hand["has_objects"]["objects"]
    assert at_least(said_of(found)["has_objects"], by_hand["says"])
    assert blocking(found)


async def test_a_part_that_is_nobodys() -> None:
    by_hand = PLANTED["part_to_nobody"]
    change = "UPDATE `tabSales Order` SET docstatus = 0 WHERE name = 'SO-02'"
    found = await report(Asked("musteri", change))
    assert figures_of(found, "nobodys")["billed"] == by_hand["nobodys"]["billed"]
    assert at_least(found.of("nobodys", "billed").outcome, by_hand["says"])


async def test_a_due_date_taken_away() -> None:
    by_hand = PLANTED["no_due_date"]
    change = "UPDATE `tabSales Invoice` SET due_date = NULL WHERE name = 'INV-01'"
    found = (await report(Asked("musteri", change))).of("undated", "late.paid")
    assert found.detail == {
        "undated": by_hand["undated"]["paid"],
        "of": by_hand["undated"]["of"],
    }
    assert at_least(found.outcome, by_hand["says"])


async def test_two_currencies_under_one_measure() -> None:
    by_hand = PLANTED["two_currencies"]
    change = "UPDATE purchase_order SET currency = 'USD' WHERE name = 'P010'"
    found = await report(Asked("tedarik", change))
    assert figures_of(found, "units") == by_hand["units"]
    assert at_least(said_of(found)["units"], by_hand["says"])


# -- a condition or a stage that is not there ------------------------------------------


async def test_a_condition_too_narrow_shows_as_what_it_leaves_out() -> None:
    asked, by_hand = Asked("musteri"), UNSEEN["narrow_condition"]
    flow = counting(asked.world.flow, "order", "docstatus = 1")
    may = await asked("inflow", "may", flow=flow)
    assert may["ordered"] == by_hand["figure"]["inflow_may_ordered"]
    found = await report(asked, flow)
    for name, rows in by_hand["excluded"].items():
        assert figures_of(found, "excluded")[name] == rows
    assert at_least(said_of(found)["excluded"], by_hand["says"])
    # Found by the trial's first run: nothing ever enters `cancelled` any more.
    assert figures_of(found, "has_objects") == by_hand["found"]["has_objects"]
    assert at_least(said_of(found)["has_objects"], by_hand["found"]["says"])


async def test_a_stage_left_out_shows_as_a_row_nobody_claims() -> None:
    asked, by_hand = Asked("tedarik"), UNSEEN["missing_stage"]
    data = asked.world.flow.model_dump(by_alias=True)
    del data["objects"]["return"], data["links"]["return_of_delivery"]
    data["stages"] = [stage for stage in data["stages"] if stage["id"] != "returned"]
    flow = Flow.model_validate(data)
    stock = await asked("stock", "as_of", flow=flow)
    assert stock["delivered"] == by_hand["figure"]["stock_as_of_delivered"]
    found = await report(asked, flow)
    assert figures_of(found, "unclaimed") == by_hand["unclaimed"]
    assert at_least(said_of(found)["unclaimed"], by_hand["says"])


@pytest.mark.parametrize(
    ("trap", "world", "name", "stage"),
    [
        ("cancelled_after_shipping", "tedarik", "order", "delivered"),
        ("draft_payment", "musteri", "payment", "paid"),
    ],
)
async def test_a_condition_that_is_not_there_shows_in_no_check(trap, world, name, stage) -> None:
    asked = Asked(world)
    flow = counting(asked.world.flow, name)
    wrong = UNSEEN["missing_condition"][trap]["figure"][f"inflow_june_{stage}"]
    assert (await asked("inflow", "june", flow=flow))[stage] == wrong
    offset = CHECKS_BY_HAND[flow.name]["clock_shift"]["offset_minutes"]
    right = said_of(await report(asked, offset_minutes=offset))
    mistaken = said_of(await report(asked, flow, offset_minutes=offset))
    # What the cancelled order's documents led to counts now: one check says less, none says more.
    quieter = {"routes_reach": "pass"} if trap == "cancelled_after_shipping" else {}
    assert mistaken == right | quieter


# -- what else each check means --------------------------------------------------------


async def test_clocks_are_shifted_by_what_the_caller_says() -> None:
    asked = Asked("tedarik")
    for minutes, shifted in ((180, 2), (60, 0), (90, 2), (-60, 0), (0, 0)):
        found = (await report(asked, offset_minutes=minutes)).of("clock_shift")
        assert found.detail == {"shifted": shifted, "entries": 43, "offset_minutes": minutes}
        assert found.outcome == ("info" if shifted else "pass")


async def test_a_group_is_small_by_the_size_the_caller_gives_and_its_size_is_not_said() -> None:
    asked = Asked("tedarik")
    found = (await report(asked, least=2)).of("small_groups")
    assert found.detail == {"stages": ["approved", "produced", "returned"], "least": 2}
    assert not re.search(r"\b1\b", found.message)
    assert (await report(asked, least=1)).of("small_groups").outcome == "pass"
    earlier = datetime.fromisoformat(asked.world.expected["moments"]["may_start"])
    found = (await report(asked, at=earlier)).of("small_groups")
    assert found.detail["stages"] == ["approved", "stored"]


async def test_a_refund_does_not_hide_what_is_nobodys() -> None:
    # Two receipts of cancelled orders, IN01 of -500 and IN09 of 500: 1000 is nobody's, not 0.
    asked = Asked("tedarik", "UPDATE purchase_order SET state = 'cancel' WHERE name = 'P001'")
    sign = "CASE WHEN id = 1 THEN -500 ELSE 500 END"
    flow = measuring(asked.world.flow, "receipt", sign, on("receipt", "date_done"))
    found = figures_of(await report(asked, flow), "nobodys")
    assert found == {"it": ["1000.00", "4000.00"]}


async def test_a_part_is_nobodys_whichever_way_it_was_divided() -> None:
    asked = Asked("tedarik")
    for by_lines in (True, False):
        found = await report(asked, deliveries(sharing(asked.world.flow, by_lines)))
        assert figures_of(found, "nobodys") == {"it": ["1.00", "7.00"]}  # P009's delivery
    # Thirds do not add up to one in binary: that is no part of anybody's lost.
    thirds = Asked(
        "musteri",
        "INSERT INTO `tabSales Invoice Item` VALUES ('a', 'INV-03', 'SO-05', 1100), "
        "('b', 'INV-03', 'SO-03', 700)",
    )
    found = await report(thirds, billed(thirds.world.flow))
    assert found.of("nobodys", "it").outcome == "pass"


async def test_a_measures_documents_with_no_date_are_counted() -> None:
    change = "UPDATE `tabSales Invoice` SET posting_date = NULL WHERE name = 'INV-02'"
    found = (await report(Asked("musteri", change))).of("undated", "measures.billed")
    assert (found.outcome, found.detail) == ("warn", {"undated": 1, "of": 3})


async def test_a_record_that_names_two_without_lines_is_seen_to_fan() -> None:
    # Receipts tied to orders by a column that is no key of theirs.
    asked = Asked("tedarik", "UPDATE purchase_order SET state = 'done' WHERE id IN (10, 11)")
    link = {"from": "receipt", "to": "order", "match": {"state": "state"}}
    flow = changed(asked.world.flow, links__receipt_of_order=link)
    fans = {"material_of_production": 2, "receipt_of_order": 2}
    assert figures_of(await report(asked, flow), "link_fans") == fans


async def test_a_flow_of_today_is_asked_what_needs_no_moment() -> None:
    flow = load_world("tedarik").flows["work-orders"]
    asked = compiler.compile(flow).queries
    assert {name for name, _ in asked} == {
        "has_objects", "stages_cover", "excluded", "unclaimed", "small_groups",
    }  # fmt: skip
    assert all("at" not in query.takes for query in asked.values())


async def test_what_entered_less_what_left_is_the_change_in_stock() -> None:
    # Not a check: it holds by construction, of any definition. So it is held of the compiler.
    figures = SqlglotFlowCompiler()
    days = [
        "2026-04-01", "2026-04-20 08:00:00", "2026-05-08", "2026-05-20", "2026-05-31 21:00:00",
        "2026-06-01", "2026-06-10 10:00:00", "2026-06-16", "2026-08-01",
    ]  # fmt: skip
    windows = [(start, end) for n, start in enumerate(days) for end in days[n + 1 :]]
    for name in ("tedarik", "musteri"):
        asked = Asked(name)
        compiled = figures.compile(asked.world.flow)
        stock = {day: await ask(asked.database, compiled.query("stock"), at=day) for day in days}
        assert stock[days[0]] == {} and len(stock[days[-1]]) > 4
        for start, end in windows:
            window = {"from": start, "to": end}
            came = await ask(asked.database, compiled.query("inflow"), **window)
            went = await ask(asked.database, compiled.query("outflow"), **window)
            for stage in (one.id for one in asked.world.flow.stages):
                change = stock[end].get(stage, 0) - stock[start].get(stage, 0)
                assert came.get(stage, 0) - went.get(stage, 0) == change, (window, stage)


# -- the text --------------------------------------------------------------------------


@pytest.mark.parametrize("dialect", ["tsql", "oracle"])
@pytest.mark.parametrize(("name", "flow"), FLOWS)
async def test_the_text_for_the_other_engines_asks_the_same_question(name, flow, dialect) -> None:
    # Read by DuckDB, not by the engine: it shows what the statement says, not that it runs there.
    world = load_world(name)
    database = speaking(BindingDuckDb.holding(world), dialect)
    written = changed(world.flows[flow], dialect=dialect)
    assert await check_the_checks(world, written, database) == list(CHECKS_BY_HAND[flow])


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(("world", "name"), FLOWS)
def test_each_dialect_reads_back_one_statement_with_its_values_bound(world, name, dialect) -> None:
    flow = changed(load_world(world).flows[name], dialect=dialect)
    now = datetime(2026, 7, 1)
    for query in compiler.compile(flow).queries.values():
        given = dict.fromkeys(query.moments, now) | dict.fromkeys(query.numbers, 77)
        values = query.bind(given)
        sql, bound = bind_named_params(query.sql, values, ENGINE_OF[dialect])
        (tree,) = sqlglot.parse(sql.replace("%s", "?"), dialect=dialect)
        assert isinstance(tree, exp.Query)
        assert set(bound) == set(values.values())
        assert not re.search(r"\b(20\d\d|77|Open|Lost|Cancelled)\b", query.sql)
        for column in query.columns:
            assert column in query.sql


def test_the_other_day_is_written_as_each_engine_has_it() -> None:
    flow = load_world("tedarik").flow
    said = {}
    for dialect in DIALECTS:
        asked = compiler.compile(changed(flow, dialect=dialect)).queries["clock_shift", None]
        said[dialect] = " ".join(asked.sql.split())
    assert "written + CAST(:minutes AS INT) * INTERVAL '1 MINUTE'" in said["postgres"]
    assert "DATE_ADD(written, INTERVAL (:minutes) MINUTE)" in said["mysql"]
    assert "DATEADD(MINUTE, :minutes, written)" in said["tsql"]
    # A DATE of Oracle's keeps the time of day: the day is what TRUNC leaves.
    assert (
        "TRUNC(written) <> TRUNC(written + NUMTODSINTERVAL(:minutes, 'MINUTE'))" in (said["oracle"])
    )


def test_a_check_is_held_to_the_same_rules_as_the_figures() -> None:
    world = load_world("musteri")
    hostile = counting(world.flow, "order", "LOAD_FILE('/etc/passwd') = 1")
    with pytest.raises(FlowSqlError, match=r"objects.order.counts\[0\]: function LOAD_FILE"):
        compiler.compile(hostile)
    with pytest.raises(FlowSqlError, match="measures.amount.unit: .*aggregate"):
        compiler.compile(changed(world.flow, measures__amount__unit="MAX(currency)"))
    schema = {table: TableFacts(columns) for table, columns in world.columns.items()}
    assert compiler.compile(world.flow, schema).queries
    with pytest.raises(FlowSqlError, match="no column 'nr'"):
        compiler.compile(changed(world.flow, objects__order__key="nr"), schema)
    with pytest.raises(FlowSqlError, match="cannot be told from a value"):
        compiler.compile(changed(world.flow, logs__order_log__table="a :b"))


def test_a_tables_name_is_a_name_in_every_check_and_never_a_value() -> None:
    flow = load_world("tedarik").flows["work-orders"]
    hostile = changed(flow, objects__workorder__table='x"; DROP TABLE users; --')
    for query in compiler.compile(hostile).queries.values():
        assert query.sql.count("DROP TABLE") == query.sql.count('"x""; DROP TABLE users; --"') > 0


def test_a_check_takes_its_own_values_and_no_others() -> None:
    queries = compiler.compile(load_world("musteri").flow).queries
    now = datetime(2026, 7, 1)
    small, shift = queries["small_groups", None], queries["clock_shift", None]
    assert (small.takes, shift.takes) == (("at", "least"), ("minutes",))
    assert small.bind({"at": now, "least": 5})["least"] == 5
    with pytest.raises(FlowSqlError, match="it takes at, least, not at"):
        small.bind({"at": now})
    with pytest.raises(FlowSqlError, match="it takes no moment, not minutes"):
        queries["units", "amount"].bind({"minutes": 1})
