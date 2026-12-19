"""Finding the fact table by shape, on the two worlds the code may be developed against."""

from __future__ import annotations

from typing import Any

import pytest

from tests.dashboards.support import ENGINE_OF, WorldGateway, load_world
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


async def test_a_number_key_with_no_foreign_key_is_not_guessed() -> None:
    # A number is "found" in any table long enough, so without a declared key
    # the lines are not tied to a document: the document itself is offered.
    profiler, gateway = looking_at("odoo")

    async def nothing_declared(table: str) -> dict[str, Any]:
        schema = await WorldGateway.get_table_schema(gateway, table)
        return {**schema, "foreign_keys": []}

    gateway.get_table_schema = nothing_declared  # type: ignore[method-assign]
    found = await survey(profiler)
    assert [c.table for c in found.candidates] == ["sale_order"]
    assert found.candidates[0].document is None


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
