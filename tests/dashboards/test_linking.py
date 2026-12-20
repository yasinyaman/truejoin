"""Where the database does not say what hangs on what, a person is asked before drafting."""

from __future__ import annotations

import dataclasses
import datetime as dt

from tests.dashboards.support import ENGINE_OF, KeysHidden, WorldGateway, load_world
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.db.profiler import SqlTableProfiler
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.application.dashboards import discovery
from truejoin.application.dashboards.discovery import survey
from truejoin.application.dashboards.drafting import draft
from truejoin.application.dashboards.linking import (
    open_columns,
    open_links,
    with_document,
    with_links,
)
from truejoin.domain.dashboards.questions import answered

PATTERN = builtin_patterns()["transactions"]
TODAY = dt.date(2026, 12, 20)


async def unshown():
    """The Odoo world with no key declared and order totals that prove nothing."""
    world = load_world("odoo")
    gateway = WorldGateway(world)
    await gateway.execute_query("UPDATE sale_order SET amount_untaxed = amount_untaxed + 7")
    profiler = KeysHidden(SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote))
    found = await survey(profiler)
    lines = next(c for c in found.candidates if c.table == "sale_order_line")
    return profiler, gateway, found, lines


async def test_whose_lines_they_are_is_asked_and_the_answer_is_the_persons_word() -> None:
    profiler, _, found, lines = await unshown()
    (question,) = await open_links(profiler, found, lines)

    assert question.ask == "Are the rows of sale_order_line lines of a document?"
    assert [c.label for c in question.choices] == [
        "of sale_order, through order_id",
        "no: each row stands by itself",
    ]
    said = with_document(found, lines, question, [0])
    assert said.document == discovery.Link(
        "sale_order_line", "order_id", "sale_order", "id", "human"
    )
    assert said.document_dates == ("date_order",) and said.possible == ()
    alone = with_document(found, lines, question, [1])
    assert alone.document is None and alone.possible == ()
    # Asked once: a table whose document is known has nothing open.
    assert await open_links(profiler, found, said) == []


async def test_what_the_columns_point_at_is_one_list_with_the_named_ones_ticked() -> None:
    profiler, _, found, lines = await unshown()
    (question,) = await open_links(profiler, found, lines)
    lines = with_document(found, lines, question, [0])

    (links,) = await open_columns(profiler, found, lines)  # one question for both tables
    assert links.several
    assert links.ask.startswith("sale_order_line and sale_order declare no foreign key.")
    assert "may be chance" in links.ask
    labels = [c.label for c in links.choices]
    assert not [label for label in labels if label.startswith("order_id of")]  # already said
    assert labels[0] == "product_id of sale_order_line is a product_product"
    assert links.choices[0].effect.endswith("and is named after its key")
    assert {"team_id of sale_order is a crm_team", "company_id of sale_order is a res_company"} <= (
        set(labels)
    )
    # Named after one table's key: ticked. The others on the list are there to be picked.
    assert [labels[i] for i in links.assumed] == [
        "product_id of sale_order_line is a product_product",
        "company_id of sale_order is a res_company",
        "team_id of sale_order is a crm_team",
        # One step on, in the same list: what the tables those point at point at.
        "product_tmpl_id of product_product is a product_template",
        "categ_id of product_template is a product_category",
    ]
    assert not [label for label in labels if " is a sale_order_line" in label]  # not back again


async def test_confirmed_links_are_drafted_as_the_persons_and_nothing_else_is_supposed() -> None:
    profiler, gateway, found, lines = await unshown()
    (question,) = await open_links(profiler, found, lines)
    lines = with_document(found, lines, question, [0])
    (links,) = await open_columns(profiler, found, lines)
    team = next(
        i for i, c in enumerate(links.choices) if c.label == "team_id of sale_order is a crm_team"
    )
    found = with_links(found, links, [team])  # the team, and none of the lines' columns

    # Everything the list was about is settled, the tables one step on included.
    assert found.asked >= {"sale_order_line", "sale_order", "product_product"}
    assert found.profiles["sale_order_line"].references == ()
    (reference,) = found.profiles["sale_order"].references
    assert (reference.column, reference.table, reference.declared, reference.confirmed) == (
        "team_id", "crm_team", False, True,
    )  # fmt: skip
    assert await open_columns(profiler, found, lines) == []  # not asked twice

    made = await draft(
        profiler, found, lines, pattern=PATTERN, dialect="postgres", today=TODAY,
        compiler=SqlglotDatasetCompiler(), source=gateway,
    )  # fmt: skip
    joins = {join.table: join.evidence for join in made.profile.joins}
    assert set(joins) == {"sale_order", "crm_team"}  # no product: the person said none
    assert joins["sale_order"].source == "human"
    assert joins["sale_order"].note == "not declared: said when asked"
    assert joins["crm_team"].source == "human"
    assert joins["crm_team"].note == "not declared: confirmed when asked"
    assert not [note for note in made.notes if "does not declare" in note]


async def test_zero_is_nobodys_key_and_part_of_a_key_of_several_may_point_somewhere() -> None:
    world = load_world("odoo")
    gateway = WorldGateway(world)
    # Lines keyed by the pair, as some schemas do, with 0 where there is no product.
    await gateway.execute_query(
        "CREATE TABLE pair_line (order_id INTEGER, product_id INTEGER, amount NUMERIC(12, 2), "
        "PRIMARY KEY (order_id, product_id))"
    )
    await gateway.execute_query(
        "INSERT INTO pair_line VALUES (1, 1, 10), (1, 2, 20), (2, 0, 30), (3, 3, 40)"
    )
    gateway.world = dataclasses.replace(world, tables=(*world.tables, "pair_line"))
    profiler = KeysHidden(SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote))
    found = await survey(profiler)
    offered = await discovery.offers(
        profiler, found.profiles, frozenset(found.housekeeping), "pair_line"
    )
    assert "sale_order" in [reference.table for reference, _, _ in offered["order_id"]]
    assert "product_product" in [reference.table for reference, _, _ in offered["product_id"]]


async def test_an_amount_that_is_not_kept_is_asked_for_as_what_it_is_made_of() -> None:
    world = load_world("odoo")
    gateway = WorldGateway(world)
    for statement in (
        "CREATE TABLE basket (id INTEGER PRIMARY KEY, placed DATE, town VARCHAR(16))",
        "INSERT INTO basket VALUES (1, DATE '2025-03-01', 'Izmir'), (2, DATE '2025-03-02', 'Bursa'), "
        "(3, DATE '2025-03-05', 'Izmir')",
        # A price, a number of pieces and a discount: no amount, and the basket keeps no total.
        "CREATE TABLE basket_item (basket_id INTEGER, item_no INTEGER, unit_price NUMERIC(12, 2), "
        "pieces INTEGER, discount NUMERIC(4, 2), PRIMARY KEY (basket_id, item_no))",
        "INSERT INTO basket_item VALUES (1, 1, 10.00, 3, 0), (1, 2, 4.50, 2, 0.10), "
        "(2, 1, 20.00, 1, 0), (3, 1, 7.25, 4, 0.50), (3, 2, 10.00, 5, 0)",
    ):
        await gateway.execute_query(statement)
    gateway.world = dataclasses.replace(world, tables=(*world.tables, "basket", "basket_item"))
    profiler = KeysHidden(SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote))
    found = await survey(profiler, limit=20)
    items = next(c for c in found.candidates if c.table == "basket_item")
    (whose,) = await open_links(profiler, found, items)
    of_basket = next(i for i, c in enumerate(whose.choices) if c.label.startswith("of basket,"))
    items = with_document(found, items, whose, [of_basket])
    for question in await open_columns(profiler, found, items):
        found = with_links(found, question, [])  # none

    compiler = SqlglotDatasetCompiler()
    made = await draft(
        profiler, found, items, pattern=PATTERN, dialect="postgres", today=TODAY,
        compiler=compiler, source=gateway,
    )  # fmt: skip
    assert "measure" in made.unsure
    what = next(q for q in made.questions if q.about == "measure")
    assert what.ask == "No column of basket_item is shown to be the amount of a row. What is it?"
    assert [c.label for c in what.choices] == [
        "unit_price",
        "unit_price × pieces",
        "unit_price × pieces, less discount",
    ]

    said = answered(made.profile, what, [2])
    assert said.roles["measure_1"].expr == "f.unit_price * f.pieces * (1 - COALESCE(f.discount, 0))"
    assert said.roles["measure_2"].expr == "f.pieces"
    rows = await gateway.execute_query(
        f"SELECT SUM(measure_1) AS total FROM ({compiler.compile(said).sql}) q"
    )
    # 30 + 8.10 + 20 + 14.50 + 50, by hand.
    assert float(rows[0]["total"]) == 122.60


async def test_values_that_take_away_from_the_total_are_asked_about_once_and_last() -> None:
    from truejoin.domain.dashboards.questions import Choice, Question, afterwards

    profile = load_world("odoo").profile
    kinds = Question(
        about="rows",
        ask="Which values of kind count?",
        choices=tuple(Choice(label=v, value=v) for v in ("sale", "return", "draft")),
        values_of="s.state",
    )
    assert afterwards(kinds, [0]) is None  # one value counts: nothing to take away
    last = afterwards(kinds, [0, 1])
    lines = Question(
        about="rows",
        ask="Which values of display_type count?",
        choices=(Choice(label="a", value="a"), Choice(label="b", value="b")),
        values_of="l.display_type",
    )
    last = afterwards(lines, [0, 1], last)  # one question for both columns
    assert last is not None and last.several and last.assumed == ()
    assert [c.label for c in last.choices] == [
        "state sale", "state return", "display_type a", "display_type b",
    ]  # fmt: skip

    assert answered(profile, last, []) == profile  # none: as it was
    amount = profile.roles["measure_1"].expr
    returns = answered(profile, last, [1])
    assert returns.roles["measure_1"].expr == (
        f"CASE WHEN s.state IN ('return') THEN -({amount}) ELSE {amount} END"
    )
    # The document's own kind: its total changes sign with it, and still checks the lines.
    assert returns.header is not None and returns.header.total.startswith("CASE WHEN s.state IN")
    # A line's kind: the document's total no longer says what its lines come to.
    assert answered(profile, last, [1, 2]).header is None
