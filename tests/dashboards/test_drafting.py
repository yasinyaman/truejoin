"""Drafting a profile for a fact table, on the two worlds the code may be developed against."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from bench.discovery.run import discover_and_score
from bench.discovery.score import verdict
from tests.dashboards.support import ENGINE_OF, WorldGateway, load_world
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.db.profiler import SqlTableProfiler
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.application.dashboards.discovery import survey
from truejoin.application.dashboards.drafting import Draft, DraftError, _headline, draft

PATTERN = builtin_patterns()["transactions"]
TODAY = dt.date(2026, 12, 19)


async def drafted(world_name: str, *, weigh: bool = True, table: str | None = None, **options: Any):
    world = load_world(world_name)
    gateway = options.pop("gateway", None) or WorldGateway(world)
    profiler = SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote)
    found = await survey(profiler)
    candidate = next(c for c in found.candidates if c.table == (table or world.profile.fact.table))
    made = await draft(
        profiler, found, candidate, pattern=PATTERN, dialect=world.dialect, today=TODAY,
        languages=("tr", "en"),
        compiler=SqlglotDatasetCompiler() if weigh else None,
        source=gateway if weigh else None,
        **options,
    )  # fmt: skip
    return made, gateway


def exprs(made: Draft) -> dict[str, str]:
    return {name: role.expr for name, role in made.profile.roles.items()}


async def test_the_odoo_world_draft() -> None:
    made, _ = await drafted("odoo")
    profile = made.profile

    assert (profile.fact.table, profile.dialect, profile.pattern) == (
        "sale_order_line", "postgres", "transactions@0.1.0",
    )  # fmt: skip
    order = profile.joins[0]
    assert (order.alias, order.table, order.match, order.type) == (
        "d", "sale_order", {"id": "f.order_id"}, "inner",
    )  # fmt: skip
    assert order.evidence.source == "schema"
    found = exprs(made)
    assert found["row_id"] == "f.id" and found["document_id"] == "d.id"
    assert found["date"] == "CAST(d.date_order AS DATE)"
    # The line amount the order's own total is made of, found by adding the lines up.
    assert found["measure_1"] == "f.price_subtotal"
    assert profile.header is not None and profile.header.total == "d.amount_untaxed"
    assert profile.roles["measure_1"].evidence.source == "reconciliation"
    assert found["measure_2"] == "f.product_uom_qty"
    # Which rows count is not looked into here, and an amount per document may be
    # in a currency of its own: neither is vouched for.
    assert made.unsure == frozenset({"rows", "measure"})
    assert profile.filters == [] and profile.status == "draft"


async def test_breakdowns_are_names_of_things_pointed_at_through_their_joins() -> None:
    made, _ = await drafted("odoo")
    tables = {join.alias: join.table for join in made.profile.joins}
    named = {
        tables[role.expr.split(".")[0].removeprefix("COALESCE(")]: role.expr
        for name, role in made.profile.roles.items()
        if name.startswith("dimension_")
    }
    # The team's and the product's names are kept per language; Turkish first, then English.
    assert named["crm_team"].startswith("COALESCE(") and "->>'tr_TR'" in named["crm_team"]
    assert "->>'en_US'" in named["crm_team"]
    # A product variant has no name of its own: it is its template's, one join further.
    assert "product_template" in named and "product_product" in tables.values()
    assert "product_category" in named
    assert all(v >= 2 for v in (b.values for b in made.breakdowns))
    # What is in the profile is among what was found; the rest can be swapped in.
    assert {r.expr for n, r in made.profile.roles.items() if n.startswith("dimension_")} <= {
        b.expr for b in made.breakdowns
    }


async def test_the_erpnext_world_draft_has_no_join_but_the_order() -> None:
    made, _ = await drafted("erpnext")
    profile = made.profile

    (order,) = profile.joins
    assert (order.table, order.match, order.evidence.source) == (
        "tabSales Order", {"name": "f.parent"}, "data",
    )  # fmt: skip
    found = exprs(made)
    assert found["row_id"] == "f.name" and found["date"] == "d.transaction_date"
    # Rows of another kind of parent sit in the same table, so nothing adds up yet.
    assert "no line amount adds up to a total of its document" in made.notes
    assert profile.header is None and "measure" in made.unsure
    assert {found[f"dimension_{i}"] for i in (1, 2, 3, 4) if f"dimension_{i}" in found} >= {
        "f.item_group", "d.territory",
    }  # fmt: skip


async def test_both_worlds_scored_end_to_end() -> None:
    scores = []
    for name in ("odoo", "erpnext"):
        world = load_world(name)
        gateway = WorldGateway(world)
        profiler = SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote)
        one, _ = await discover_and_score(
            name, PATTERN, world.profile, profiler, gateway, today=TODAY
        )
        scores.append(one)

    odoo, erpnext = scores
    assert (odoo.fact_rank, odoo.joins_found, odoo.joins_expected) == (1, 5, 5)
    # The amount is the right column in the wrong currency for one order: wrong, and flagged.
    assert odoo.roles_missed == ("measure_1",) and odoo.wrong == frozenset({"measure", "rows"})
    assert odoo.wrong_but_sure == frozenset() == erpnext.wrong_but_sure
    assert erpnext.roles_missed == () and erpnext.wrong == frozenset({"rows"})
    assert odoo.notes == ("rows: 5 too many, 0 missing",)  # no condition is proposed yet
    assert verdict(scores) == []


async def test_without_the_data_breakdowns_are_ranked_by_the_catalog_alone() -> None:
    weighed, gateway = await drafted("odoo")
    asked_weighing = len(gateway.speaking.asked)
    plain, other = await drafted("odoo", weigh=False)

    assert len(other.speaking.asked) < asked_weighing
    assert {b.expr for b in plain.breakdowns} >= {b.expr for b in weighed.breakdowns}
    # Weighing asks one aggregate per breakdown and brings one row back.
    extra = [sql for sql in gateway.speaking.asked if "nlogn" in sql]
    assert len(extra) == len(plain.breakdowns) and all("GROUP BY" in sql for sql in extra)


async def test_a_date_in_the_future_is_a_plan_and_a_choice_of_dates_is_flagged() -> None:
    world = load_world("odoo")
    gateway = WorldGateway(world)
    run = gateway.speaking._run
    run("ALTER TABLE sale_order ADD COLUMN commitment_date TIMESTAMP")
    run("UPDATE sale_order SET commitment_date = date_order + INTERVAL '900 days'")
    planned, _ = await drafted("odoo", gateway=gateway)
    assert exprs(planned)["date"] == "CAST(d.date_order AS DATE)" and "date" not in planned.unsure
    assert planned.notes == ("dates that run into the future were taken for plans, not events",)

    run("ALTER TABLE sale_order ADD COLUMN validity_date DATE")
    run("UPDATE sale_order SET validity_date = CAST(date_order AS DATE) + 5")
    choice, _ = await drafted("odoo", gateway=gateway)
    assert "date" in choice.unsure
    assert choice.alternatives["date"] == ("d.validity_date",)
    assert exprs(choice)["date"] == "CAST(d.date_order AS DATE)"  # the earlier of the two


async def test_a_table_without_a_key_cannot_be_drafted() -> None:
    world = load_world("odoo")
    gateway = WorldGateway(world)

    async def keyless(table: str) -> dict[str, Any]:
        schema = await WorldGateway.get_table_schema(gateway, table)
        return {**schema, "primary_key": None} if table == "sale_order_line" else schema

    gateway.get_table_schema = keyless  # type: ignore[method-assign]
    with pytest.raises(DraftError, match="no primary key"):
        await drafted("odoo", gateway=gateway)


async def test_a_key_of_two_columns_is_put_together() -> None:
    world = load_world("odoo")
    gateway = WorldGateway(world)

    async def two(table: str) -> dict[str, Any]:
        schema = await WorldGateway.get_table_schema(gateway, table)
        if table == "sale_order_line":
            return {**schema, "primary_key": ["order_id", "id"]}
        return schema

    gateway.get_table_schema = two  # type: ignore[method-assign]
    made, _ = await drafted("odoo", gateway=gateway)
    assert exprs(made)["row_id"] == (
        "CONCAT(CAST(f.order_id AS VARCHAR), '-', CAST(f.id AS VARCHAR))"
    )
    SqlglotDatasetCompiler().compile(made.profile)  # and it is an expression a profile may hold


def test_net_tax_and_gross_are_told_apart_by_what_adds_up() -> None:
    sums = {"net": Decimal(1000), "tax": Decimal(200), "gross": Decimal(1200)}
    assert _headline(["gross", "tax", "net"], sums) == ("net", True, ["gross", "tax"])
    # Two amounts that come to the same are one answer; different sums are a choice.
    same = {"a": Decimal(500), "b": Decimal("500.004")}
    assert _headline(["a", "b"], same) == ("a", True, ["b"])
    apart = {"amount": Decimal(900), "quantity": Decimal(40)}
    assert _headline(["quantity", "amount"], apart) == ("amount", False, ["quantity"])
