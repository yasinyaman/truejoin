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


async def test_what_the_columns_point_at_is_listed_with_the_named_ones_ticked() -> None:
    profiler, _, found, lines = await unshown()
    (question,) = await open_links(profiler, found, lines)
    lines = with_document(found, lines, question, [0])

    of_lines, of_orders = await open_columns(profiler, found, lines)
    assert of_lines.several and of_lines.table == "sale_order_line"
    assert "declares no foreign key" in of_lines.ask and "may be chance" in of_lines.ask
    labels = [c.label for c in of_lines.choices]
    assert "order_id is a sale_order" not in labels  # already said
    assert labels[0] == "product_id is a product_product"
    assert of_lines.choices[0].effect.endswith("and is named after its key")
    # Named after one table's key: ticked. The others on the list are there to be picked.
    assert of_lines.assumed == (0,)
    assert {c.label for c in of_orders.choices} >= {
        "team_id is a crm_team",
        "company_id is a res_company",
    }


async def test_confirmed_links_are_drafted_as_the_persons_and_nothing_else_is_supposed() -> None:
    profiler, gateway, found, lines = await unshown()
    (question,) = await open_links(profiler, found, lines)
    lines = with_document(found, lines, question, [0])
    of_lines, of_orders = await open_columns(profiler, found, lines)
    team = next(i for i, c in enumerate(of_orders.choices) if c.label == "team_id is a crm_team")
    found = with_links(found, of_lines, [])  # none of the lines' columns
    found = with_links(found, of_orders, [team])

    assert found.asked == {"sale_order_line", "sale_order"}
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
