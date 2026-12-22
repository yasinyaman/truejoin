"""Finding the fact table by shape, on the two worlds the code may be developed against."""

from __future__ import annotations

import dataclasses

import pytest

from tests.dashboards.support import ENGINE_OF, KeysHidden, WorldGateway, load_world
from truejoin.adapters.outbound.db.profiler import SqlTableProfiler
from truejoin.application.dashboards import discovery
from truejoin.application.dashboards.discovery import (
    Link,
    dates_of,
    housekeeping_columns,
    measures_of,
    survey,
)
from truejoin.domain.dashboards.table_profile import ColumnProfile, TableProfile
from truejoin.ports.table_profiler import TableProfileError


def looking_at(world_name: str) -> tuple[SqlTableProfiler, WorldGateway]:
    gateway = WorldGateway(load_world(world_name))
    return (
        SqlTableProfiler(gateway, ENGINE_OF[gateway.world.dialect], quote=gateway.quote),
        gateway,
    )


async def test_the_odoo_world_offers_the_order_lines_with_their_order() -> None:
    profiler, _ = looking_at("odoo")
    found = await survey(profiler)

    (lines,) = found.candidates  # the order is offered through its lines, not beside them
    assert lines.table == "sale_order_line" and lines.rows == 11
    assert lines.measures == ("price_subtotal", "product_uom_qty")
    assert lines.dates == () and lines.document_dates == ("date_order",)
    assert lines.document == Link("sale_order_line", "order_id", "sale_order", "id", "schema")
    assert lines.reasons == (
        "11 rows",
        "2 amounts",
        "lines of sale_order (8 rows) through order_id (declared)",
        "dated by its document: date_order",
    )
    assert (found.tables_seen, found.tables_with_rows, found.notes) == (8, 8, ())


async def test_the_erpnext_world_has_no_foreign_key_and_the_lines_are_still_found() -> None:
    profiler, gateway = looking_at("erpnext")
    found = await survey(profiler)

    first = found.candidates[0]
    assert first.table == "tabSales Order Item"
    assert first.document == Link("tabSales Order Item", "parent", "tabSales Order", "name", "data")
    assert "through parent (every value found there)" in first.reasons[2]
    assert "tabSales Order" not in [c.table for c in found.candidates]
    # Asked of the source in aggregates: no statement brought a table's rows here.
    assert all(sql.startswith("SELECT COUNT(*) AS n, ") for sql in gateway.speaking.asked)


async def test_money_kept_without_decimals_is_an_amount_and_a_key_kept_so_is_not() -> None:
    gateway = WorldGateway(load_world("odoo"))
    for statement in (
        "CREATE TABLE shop (id NUMERIC(8, 0) PRIMARY KEY, name VARCHAR(20))",
        "INSERT INTO shop VALUES (1, 'a'), (2, 'b'), (3, 'c')",
        "CREATE TABLE bill (id NUMERIC(8, 0) PRIMARY KEY, shop_id NUMERIC(8, 0), issued DATE, "
        "yen NUMERIC(12, 0))",
        "INSERT INTO bill VALUES (1, 1, DATE '2025-03-01', 12000), "
        "(2, 2, DATE '2025-03-02', 800), (3, 3, DATE '2025-03-05', 45500)",
    ):
        await gateway.execute_query(statement)
    gateway.world = dataclasses.replace(
        gateway.world, tables=(*gateway.world.tables, "shop", "bill")
    )
    profiler = SqlTableProfiler(gateway, ENGINE_OF[gateway.world.dialect], quote=gateway.quote)
    found = await survey(profiler, limit=20)
    bill = next(c for c in found.candidates if c.table == "bill")
    assert bill.measures == ("yen",) and bill.dates == ("issued",)
    assert found.profiles["bill"].column("shop_id").kind == "integer"


async def test_lines_belong_to_the_document_they_cover() -> None:
    # Every line names its order; some also name a quotation the order came from.
    # Both are documents and both contain every value: the order is the one covered.
    profiler, gateway = looking_at("erpnext")
    run = gateway.speaking._run
    run(
        "CREATE TABLE `tabQuotation` (`name` VARCHAR(140) PRIMARY KEY, `transaction_date` DATE, `grand_total` DECIMAL(21, 9))"
    )
    run(
        "INSERT INTO `tabQuotation` SELECT CONCAT('Q-', `name`), `transaction_date`, `base_net_total` + 1 "
        "FROM `tabSales Order`"
    )
    run(
        "INSERT INTO `tabQuotation` VALUES ('Q-X1', '2025-01-01', 5), ('Q-X2', '2025-01-02', 6), ('Q-X3', '2025-01-03', 7)"
    )
    run("ALTER TABLE `tabSales Order Item` ADD COLUMN `prevdoc` VARCHAR(140)")
    run("UPDATE `tabSales Order Item` SET `prevdoc` = (SELECT MIN(`name`) FROM `tabQuotation`)")
    gateway.world = type(gateway.world)(
        **{**gateway.world.__dict__, "tables": (*gateway.world.tables, "tabQuotation")}
    )

    found = await survey(profiler)
    lines = next(c for c in found.candidates if c.table == "tabSales Order Item")
    assert lines.document is not None
    assert (lines.document.column, lines.document.to_table) == ("parent", "tabSales Order")
    # The quotation has no lines of its own and is a candidate by itself.
    assert "tabQuotation" in [c.table for c in found.candidates]


async def test_limits_and_what_was_left_out(monkeypatch: pytest.MonkeyPatch) -> None:
    profiler, _ = looking_at("odoo")
    assert (await survey(profiler, limit=0)).candidates == ()

    # Only the two tables with most rows are looked at: the lines (11) and the orders (8).
    monkeypatch.setattr(discovery, "MAX_TABLES_PROFILED", 2)
    some = await survey(profiler)
    assert (some.tables_with_rows, some.tables_seen) == (2, 8)
    assert some.notes == ("6 of 8 tables were not looked at (the 2 with most rows were)",)
    assert [c.table for c in some.candidates] == ["sale_order_line"]

    monkeypatch.setattr(discovery, "MAX_TABLES_PROFILED", 600)
    real = profiler.profile

    async def one_fails(table: str) -> TableProfile:
        if table == "sale_order_line":
            raise TableProfileError("refused")
        return await real(table)

    monkeypatch.setattr(profiler, "profile", one_fails)
    partial = await survey(profiler)
    assert partial.notes == ("1 tables could not be read and were left out",)
    assert [c.table for c in partial.candidates] == ["sale_order"]


async def test_scores_put_more_rows_and_more_amounts_first() -> None:
    profiler, _ = looking_at("erpnext")
    found = await survey(profiler)
    scores = [c.score for c in found.candidates]
    assert scores == sorted(scores, reverse=True)
    assert all(c.measures for c in found.candidates)


# -- the parts -----------------------------------------------------------------------


def table(
    name: str, rows: int, *columns: ColumnProfile, key: tuple[str, ...] = ("id",)
) -> TableProfile:
    return TableProfile(name, rows, rows, False, columns, primary_key=key)


def column(name: str, kind: str, *, nulls: int = 0, distinct: int | None = 5) -> ColumnProfile:
    return ColumnProfile(name, kind, kind, nulls=nulls, distinct=distinct)  # type: ignore[arg-type]


def test_housekeeping_is_what_most_tables_carry() -> None:
    tables = [
        table(
            f"t{i}",
            10,
            column("id", "integer"),
            column("made_at", "datetime"),
            column(f"own{i}", "text"),
        )
        for i in range(8)
    ]
    assert housekeeping_columns(tables) == frozenset({"id", "made_at"})
    assert housekeeping_columns(tables[:7]) == frozenset()  # too few tables to tell


def test_a_measure_varies_and_is_mostly_there() -> None:
    profile = table(
        "t", 10,
        column("id", "number"),                       # the key
        column("amount", "number"),
        column("always_one", "number", distinct=1),   # a constant
        column("rarely", "number", nulls=6),          # mostly empty
        column("count", "integer"),                   # a whole number: a count or a key, not money
        column("stamp", "number"),
        column("label", "text"),
    )  # fmt: skip
    assert measures_of(profile, frozenset({"stamp"})) == ("amount",)


def test_a_business_date_is_nearly_always_there_and_is_not_housekeeping() -> None:
    profile = table(
        "t", 10,
        column("ordered", "date"),
        column("shipped", "datetime", nulls=3),       # empty until it happens
        column("made_at", "datetime"),
        column("same_day", "date", distinct=1),
    )  # fmt: skip
    assert dates_of(profile, frozenset({"made_at"})) == ("ordered",)


# -- a schema that declares no foreign key, with number keys ----------------------


def blind(world_name: str) -> tuple[KeysHidden, WorldGateway]:
    profiler, gateway = looking_at(world_name)
    return KeysHidden(profiler), gateway


async def test_number_keys_nobody_declared_are_believed_when_the_lines_add_up() -> None:
    profiler, _ = blind("odoo")
    found = await survey(profiler)

    (lines,) = found.candidates
    assert lines.document == Link(
        "sale_order_line", "order_id", "sale_order", "id", "reconciliation"
    )
    assert lines.reasons[2] == (
        "lines of sale_order (8 rows) through order_id "
        "(every value found there, and the lines add up to its total)"
    )


async def test_a_number_merely_found_among_the_keys_is_not_a_link() -> None:
    # Every product number of the lines is also an order's number; nothing adds up.
    profiler, gateway = blind("odoo")
    await gateway.execute_query("UPDATE sale_order SET amount_untaxed = amount_untaxed + 7")
    found = await survey(profiler)

    # No link is taken: the order is offered by itself, and the lines with the
    # documents they may belong to, for a person to say.
    assert {c.table: c.document for c in found.candidates} == {
        "sale_order": None,
        "sale_order_line": None,
    }
    lines = next(c for c in found.candidates if c.table == "sale_order_line")
    assert [(link.column, link.to_table, link.evidence) for link in lines.possible] == [
        ("order_id", "sale_order", "data"),
    ]
    assert lines.reasons[-1] == "may be lines of sale_order: nothing shows it, you will be asked"
    assert found.candidates[0].table == "sale_order"  # what is shown comes first


async def test_totals_of_zero_prove_nothing() -> None:
    profiler, gateway = blind("odoo")
    await gateway.execute_query("UPDATE sale_order SET amount_untaxed = 0")
    await gateway.execute_query("UPDATE sale_order_line SET price_subtotal = 0")
    found = await survey(profiler)
    assert all(c.document is None for c in found.candidates)


@pytest.mark.parametrize(
    ("column", "table", "said"),
    [
        ("team_id", "crm_team", True),
        ("product_tmpl_id", "product_template", True),  # letters left out
        ("categ_id", "product_category", True),  # cut short
        ("CustomerID", "Customers", True),
        ("sequence", "ir_sequence", False),  # not named after the key
        ("id", "crm_team", False),
        ("salesman_id", "sale_order", False),  # the table's word is not the column's cut short
        ("warehouse_id", "crm_team", False),
    ],
)
def test_a_column_named_after_a_tables_key(column: str, table: str, said: bool) -> None:
    key = "ID" if column == "CustomerID" else "id"
    assert discovery._named_after(column, key, table) is said


async def test_what_number_columns_point_at_is_supposed_and_marked_so() -> None:
    profiler, _ = blind("odoo")
    found = await survey(profiler)
    housekeeping = frozenset(found.housekeeping)

    lines = await discovery.supposed_references(
        profiler, found.profiles, housekeeping, "sale_order_line"
    )
    # "product" fits the products and their templates; it names the products.
    assert {(r.column, r.table, r.declared) for r in lines} == {
        ("order_id", "sale_order", False),
        ("product_id", "product_product", False),
    }
    orders = await discovery.supposed_references(
        profiler, found.profiles, housekeeping, "sale_order"
    )
    assert {(r.column, r.table) for r in orders} == {
        ("company_id", "res_company"),
        ("team_id", "crm_team"),
    }
