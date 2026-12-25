"""Drafting a profile for a fact table, on the two worlds the code may be developed against."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from bench.discovery.run import discover_and_score
from bench.discovery.score import verdict
from tests.dashboards.support import ENGINE_OF, KeysHidden, WorldGateway, load_world
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.db.profiler import SqlTableProfiler
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.application.dashboards.discovery import survey
from truejoin.application.dashboards.drafting import (
    Breakdown,
    Draft,
    DraftError,
    _titled,
    _told_apart,
    draft,
)
from truejoin.application.dashboards.reconciliation import headline_of as _headline
from truejoin.domain.dashboards.questions import answered, follows, sql_literal
from truejoin.domain.dashboards.table_profile import Reference

PATTERN = builtin_patterns()["transactions"]
TODAY = dt.date(2026, 12, 19)


async def drafted(world_name: str, *, weigh: bool = True, table: str | None = None, **options: Any):
    world = load_world(world_name)
    gateway = options.pop("gateway", None) or WorldGateway(world)
    profiler: Any = SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote)
    if options.pop("keys_hidden", False):
        profiler = KeysHidden(profiler)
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
    assert profile.roles["measure_1"].unit == "d.currency"
    # Section and note lines are marked as such and carry no amount: found in the data.
    assert [f.expr for f in profile.filters] == ["f.display_type IS NULL"]
    assert profile.filters[0].evidence.source == "data"
    # Which states count and how a foreign amount is converted are a person's to say.
    assert made.unsure == frozenset({"rows", "measure"}) and profile.status == "draft"


async def test_the_odoo_world_questions_and_their_answers() -> None:
    made, _ = await drafted("odoo")
    states, currency = made.questions

    assert (states.about, states.ask, states.values_of) == (
        "rows", "Which values of state count?", "d.state",
    )  # fmt: skip
    assert (states.choices[0].label, states.choices[0].effect) == ("sale", "5 of 8 rows")
    assert {c.label for c in states.choices} == {"sale", "cancel", "draft", "sent"}
    assert states.assumed == (0, 1, 2, 3)  # unanswered, every state counts
    assert currency.about == "measure" and "currency_rate is 1 for some of them" in currency.ask
    assert [c.label for c in currency.choices] == [
        "leave it as it is", "divide by currency_rate", "multiply by currency_rate",
    ]  # fmt: skip

    sale = [i for i, c in enumerate(states.choices) if c.label == "sale"]
    profile = answered(made.profile, states, sale)
    assert profile.filters[-1].expr == "d.state = 'sale'"
    assert profile.filters[-1].evidence.source == "human"
    profile = answered(profile, currency, [1])
    assert profile.roles["measure_1"].expr == (
        "f.price_subtotal / COALESCE(NULLIF(d.currency_rate, 0), 1)"
    )
    assert profile.header.total == "d.amount_untaxed / COALESCE(NULLIF(d.currency_rate, 0), 1)"
    assert profile.roles["measure_1"].evidence.source == "human"
    # Two states become one condition; all of them, none.
    two = answered(made.profile, states, [0, 1])
    assert two.filters[-1].expr.startswith("d.state IN ('sale', ")
    assert answered(made.profile, states, [0, 1, 2, 3]).filters == made.profile.filters
    with pytest.raises(ValueError, match="pick one"):
        answered(made.profile, states, [])
    with pytest.raises(ValueError, match="one answer"):
        answered(made.profile, currency, [0, 1])


async def test_the_answered_draft_passes_its_own_checks() -> None:
    from truejoin.application.dashboards.checker import ProfileChecker

    made, gateway = await drafted("odoo")
    states, currency = made.questions
    sale = [i for i, c in enumerate(states.choices) if c.label == "sale"]
    profile = answered(answered(made.profile, states, sale), currency, [1])
    report = await ProfileChecker(SqlglotDatasetCompiler()).check(profile, gateway)

    assert report.stops == ()
    # A limit, on purpose in view: once converted, the amount carries no unit, so the
    # world's last trap (a second company that keeps its books in dollars) is not seen.
    # Discovery knows the order's currency, not which currency each company converts to.
    assert profile.roles["measure_1"].unit is None
    with pytest.raises(KeyError):
        report.of("unit_mixed")
    assert report.of("header_matches_lines").outcome == "pass"
    assert report.of("grain_unique").outcome == "pass"
    # Which way the rate goes cannot be read off the documents: multiplied instead,
    # lines and totals are both wrong alike and still agree. That is why it is asked.
    wrong = answered(answered(made.profile, states, sale), currency, [2])
    again = await ProfileChecker(SqlglotDatasetCompiler()).check(wrong, gateway)
    assert again.of("header_matches_lines").outcome == "pass"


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
    # Rows of another kind of parent sit in the same table: all lines together do not
    # add up to their orders, the lines of one kind do. That kind is the condition.
    assert [f.expr for f in profile.filters] == ["f.parenttype = 'Sales Order'"]
    assert profile.filters[0].evidence.source == "reconciliation"
    assert profile.header is not None and profile.roles["measure_1"].unit == "d.currency"
    which, currency = made.questions
    # Nothing is declared here, so which columns say whether a row counts is asked:
    # the document's, the one documents share first, then the lines' own. The kind
    # of line the sums already settled is not asked again.
    assert which.ask == "Which of these columns say whether a row counts?"
    assert which.several and which.assumed == ()
    assert [c.label for c in which.choices] == [
        "docstatus of tabSales Order",
        "status of tabSales Order",
        "item_name of tabSales Order Item",
        "item_group of tabSales Order Item",
    ]
    assert which.choices[0].effect == "values: 1, 0, 2"
    # Ticking changes nothing by itself, and none may be ticked: every row counts.
    assert answered(made.profile, which, [0]) == made.profile
    assert answered(made.profile, which, []) == made.profile and follows(which, []) == []
    (states,) = follows(which, [0])
    assert [q.values_of for q in follows(which, [0, 2])] == ["d.docstatus", "f.item_name"]
    assert states.values_of == "d.docstatus" and [c.value for c in states.choices][0] == 1
    # The same amount is kept in the order's currency and in the company's, and the
    # rate between them was found; which of the two is the company's is asked.
    assert "are the same amount in two currencies" in currency.ask
    assert "conversion_rate" in currency.ask
    assert {c.label for c in currency.choices} == {"net_amount", "base_net_amount"}
    counted = answered(made.profile, states, [0])
    assert counted.filters[-1].expr == "d.docstatus = 1"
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
    assert (odoo.fact_rank, odoo.joins_found, odoo.joins_expected) == (1, 1, 1)
    assert odoo.breakdowns_chosen == odoo.breakdowns_expected == 3
    # Two questions each, answered by someone who knows: nothing is left wrong.
    for one in scores:
        assert one.wrong == frozenset() and one.roles_missed == ()
    # One question more where no key is declared: which column is the state.
    assert (odoo.questions, erpnext.questions) == (2, 3)
    assert verdict(scores) == []


async def test_unanswered_the_draft_is_wrong_where_it_said_it_was_unsure() -> None:
    world = load_world("odoo")
    gateway = WorldGateway(world)
    profiler = SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote)
    one, _ = await discover_and_score(
        "odoo", PATTERN, world.profile, profiler, gateway, today=TODAY, answer=False
    )
    assert one.wrong == frozenset({"rows", "measure"}) and one.wrong_but_sure == frozenset()
    assert one.notes == ("rows: 3 too many, 0 missing",)  # the draft, the quotation, the cancelled
    assert one.questions == 0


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


def test_values_are_written_back_as_literals_or_not_at_all() -> None:
    assert sql_literal("O'Brien") == "'O''Brien'"
    assert sql_literal(3) == "3" and sql_literal(Decimal("1.50")) == "1.50"
    assert sql_literal(True) == "TRUE"
    for refused in ("a\\b", "nul\x00", None, b"x", ["x"]):
        with pytest.raises(ValueError):
            sql_literal(refused)


async def test_without_declared_keys_the_breakdowns_are_still_found_and_said_to_be_supposed() -> (
    None
):
    seen, _ = await drafted("odoo")
    made, _ = await drafted("odoo", keys_hidden=True)

    def reads(d: Draft) -> set[str]:
        return {role.expr.split(".", 1)[1] for role in d.profile.roles.values()}

    # The same columns, through joins numbered differently and ranked a little lower.
    assert reads(made) == reads(seen)
    assert sorted(j.table for j in made.profile.joins) == sorted(
        j.table for j in seen.profile.joins
    )
    order, *others = made.profile.joins
    assert order.evidence is not None and order.evidence.source == "reconciliation"
    for join in others:
        assert join.evidence is not None and join.evidence.source == "data"
        assert join.evidence.note == "not declared: named after that key, every value found"
    (note,) = [n for n in made.notes if "does not declare" in n]
    assert note.startswith("Team, Product, Category, Company: ")
    # The same questions: a column that points somewhere is not offered as a state.
    assert [q.ask for q in seen.questions][0] == "Which values of state count?"
    which = made.questions[0]
    assert which.ask == "Which of these columns say whether a row counts?"
    assert which.choices[0].label == "state of sale_order"
    assert which.choices[0].then is not None
    assert which.choices[0].then.ask == "Which values of state count?"


async def test_keys_hidden_the_odoo_world_scores_as_with_them() -> None:
    world = load_world("odoo")
    gateway = WorldGateway(world)
    profiler = KeysHidden(SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote))
    score, _ = await discover_and_score(
        "odoo, keys hidden", PATTERN, world.profile, profiler, gateway, today=TODAY
    )
    assert (score.joins_found, score.roles_right) == (score.joins_expected, score.roles_expected)
    assert not score.wrong and not score.wrong_but_sure


async def test_a_quantity_the_document_totals_is_still_the_quantity() -> None:
    # An order that keeps its number of pieces makes the quantity "add up" like an
    # amount. It is still what, times the price, gives the amount, and it is
    # preferred to a column that merely equals it on most lines.
    gateway = WorldGateway(load_world("odoo"))
    for statement in (
        "ALTER TABLE sale_order ADD COLUMN pieces NUMERIC(12, 2)",
        "UPDATE sale_order SET pieces = (SELECT SUM(product_uom_qty) FROM sale_order_line l "
        "WHERE l.order_id = sale_order.id)",
        "ALTER TABLE sale_order_line ADD COLUMN delivered NUMERIC(12, 2)",
        "ALTER TABLE sale_order_line ADD COLUMN price NUMERIC(12, 2)",
        "UPDATE sale_order_line SET delivered = CASE WHEN id % 4 = 0 THEN 0 ELSE product_uom_qty END, "
        "price = price_subtotal / NULLIF(product_uom_qty, 0)",
    ):
        await gateway.execute_query(statement)

    made, _ = await drafted("odoo", gateway=gateway)
    assert made.profile.roles["measure_1"].expr == "f.price_subtotal"
    assert made.profile.roles["measure_2"].expr == "f.product_uom_qty"


async def test_a_code_and_its_name_are_one_breakdown_and_a_coincidence_is_not() -> None:
    gateway = WorldGateway(load_world("odoo"))
    for statement in (
        "ALTER TABLE sale_order ADD COLUMN region VARCHAR(16)",
        "ALTER TABLE sale_order ADD COLUMN region_code VARCHAR(4)",
        "ALTER TABLE sale_order ADD COLUMN channel VARCHAR(8)",
        # Two regions, and a code for each: the same orders together.
        "UPDATE sale_order SET region = CASE WHEN id <= 4 THEN 'Marmara' ELSE 'Ege' END, "
        "region_code = CASE WHEN id <= 4 THEN 'MR' ELSE 'EG' END, "
        # Two channels with as many orders each, but other orders.
        "channel = CASE WHEN id % 2 = 0 THEN 'web' ELSE 'shop' END",
    ):
        await gateway.execute_query(statement)

    made, _ = await drafted("odoo", gateway=gateway)
    by_expr = {b.expr: b for b in made.breakdowns}
    region, code = by_expr["d.region"], by_expr["d.region_code"]
    assert {region.same_as, code.same_as} == {None, "d.region" if code.same_as else "d.region_code"}
    assert by_expr["d.channel"].same_as is None
    chosen = {role.expr for name, role in made.profile.roles.items() if name.startswith("dim")}
    assert len(chosen & {"d.region", "d.region_code"}) <= 1  # never both
    twin = code if code.same_as else region
    assert twin.expr not in chosen and twin.expr in made.alternatives["dimensions"]


async def test_a_breakdown_three_tables_away_is_found() -> None:
    # A variant that names itself is not looked through to its model: the model's
    # category is then three steps from the line.
    gateway = WorldGateway(load_world("odoo"))
    await gateway.execute_query("ALTER TABLE product_product ADD COLUMN name VARCHAR(32)")
    await gateway.execute_query("UPDATE product_product SET name = 'V-' || CAST(id AS VARCHAR)")

    made, _ = await drafted("odoo", gateway=gateway)
    far = [
        b
        for b in made.breakdowns
        if [j["table"] for j in b.joins]
        == ["product_product", "product_template", "product_category"]
    ]
    assert [b.expr.split(".", 1)[1] for b in far] == ["complete_name"]


def test_two_breakdowns_of_one_title_are_told_apart_by_the_way_to_each() -> None:
    def link(alias: str, table: str, by: str) -> dict[str, Any]:
        return {"alias": alias, "table": table, "match": {"id": by}}

    def region(alias: str, *joins: dict[str, Any], **more: Any) -> Breakdown:
        return Breakdown(f"{alias}.ad", "Bölge", 5, 1.0, joins, "schema", **more)

    def titles(*found: Breakdown) -> list[str]:
        named = {"il": "İl"}
        return [b.title for b in _told_apart(found, {"f": "kalem", "d": "siparis"}, named)]

    city = region("t2", link("t1", "il", "d.il_id"), link("t2", "bolge", "t1.bolge_id"))
    rep = region("t4", link("t3", "personel", "d.p_id"), link("t4", "bolge", "t3.bolge_id"))
    assert titles(city) == ["Bölge"]
    assert titles(city, rep) == ["Bölge (İl)", "Bölge (Personel)"]
    # Its own column needs no more said; a twin is not offered, and takes no name.
    assert titles(city, region("f")) == ["Bölge (İl)", "Bölge"]
    assert titles(city, region("t9", same_as="t2.ad")) == ["Bölge", "Bölge"]
    # Both from one table: by the column that leads there.
    sold = region("t5", link("t5", "bolge", 'd."satis_bolge"'))
    sent = region("t6", link("t6", "bolge", 'd."sevk_bolge"'))
    assert titles(sold, sent) == ["Bölge (Satis bolge)", "Bölge (Sevk bolge)"]


async def test_tables_are_called_as_the_catalog_does_or_in_plain_words() -> None:
    plain = (await drafted("odoo"))[0].profile
    assert plain.fact.title.get("tr") == "Sale order line"
    assert plain.roles["document_id"].title.get("tr") == "Sale order"
    names = {"sale_order_line": "Sipariş kalemi", "sale_order": "Sipariş"}
    named = (await drafted("odoo", names=names))[0].profile
    assert named.fact.title.get("tr") == "Sipariş kalemi"
    assert named.roles["document_id"].title.get("tr") == "Sipariş"
    assert named.definition == plain.definition  # a name is no part of what is certified


async def test_a_column_a_condition_fixes_is_not_a_breakdown() -> None:
    made, _ = await drafted("erpnext")
    assert [f.expr for f in made.profile.filters] == ["f.parenttype = 'Sales Order'"]
    assert "f.parenttype" not in {b.expr for b in made.breakdowns}


@pytest.mark.parametrize(
    ("column", "table", "key", "title"),
    [
        ("partner_id", "res_partner", "id", "Partner"),  # not "Res partner"
        ("categ_id", "product_category", "id", "Category"),  # the table spells it out
        ("product_tmpl_id", "product_template", "id", "Product template"),
        ("salesman_id", "res_users", "id", "Salesman"),  # the column says what the user is
        ("CustomerID", "Customers", "ID", "Customers"),
        ("fk_soc", "llx_societe", "rowid", "Llx societe"),  # not named after the key: the table
    ],
)
def test_a_breakdown_is_called_after_the_column_that_leads_to_it(
    column: str, table: str, key: str, title: str
) -> None:
    assert _titled(Reference(column, table, key)) == title


async def test_what_else_a_joined_table_says_in_words_is_offered_after_its_label() -> None:
    made, _ = await drafted("odoo")

    by_title = {b.title: b for b in made.breakdowns}
    company, currency = by_title["Company"], by_title["Company currency"]
    assert currency.expr.endswith(".currency") and currency.joins == company.joins[:1]
    assert currency.score < company.score  # the label first
    # Each company here has a currency of its own: the same rows together, so it is
    # listed beside the company and not chosen with it.
    assert currency.same_as == company.expr
