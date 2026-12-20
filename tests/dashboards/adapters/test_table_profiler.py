"""The table profiler on the two worlds: figures counted by hand from data.sql."""

from __future__ import annotations

import asyncio
import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from tests.dashboards.support import ENGINE_OF, WorldGateway, load_world
from truejoin.adapters.outbound.db.profiler import SqlTableProfiler
from truejoin.domain.dashboards.table_profile import ColumnProfile, TableProfile, kind_of
from truejoin.ports.table_profiler import TableProfileError


def profiler(world_name: str = "odoo", **options: Any) -> tuple[SqlTableProfiler, WorldGateway]:
    gateway = WorldGateway(load_world(world_name))
    made = SqlTableProfiler(
        gateway, ENGINE_OF[gateway.world.dialect], quote=gateway.quote, **options
    )
    return made, gateway


async def test_the_order_lines_of_the_odoo_world() -> None:
    made, _ = profiler()
    lines = await made.profile("sale_order_line")

    assert (lines.rows_read, lines.sampled, lines.rows_estimate, lines.rows) == (11, False, 11, 11)
    assert lines.primary_key == ("id",) and lines.notes == ()
    assert [c.name for c in lines.columns] == [
        "id", "order_id", "product_id", "display_type", "price_subtotal", "product_uom_qty",
    ]  # fmt: skip
    kinds = {c.name: c.kind for c in lines.columns}
    assert kinds == {
        "id": "integer", "order_id": "integer", "product_id": "integer",
        "display_type": "text", "price_subtotal": "number", "product_uom_qty": "number",
    }  # fmt: skip

    key = lines.column("id")
    assert (key.nulls, key.distinct, key.minimum, key.maximum) == (0, 11, 1, 11)
    assert key.distinct_share(11) == 1.0 and key.filled_share(11) == 1.0
    # Eight orders have lines; two lines (a section and a note) have no product.
    assert lines.column("order_id").distinct == 8
    product = lines.column("product_id")
    assert (product.nulls, product.distinct) == (2, 4)
    kind = lines.column("display_type")
    assert (kind.nulls, kind.distinct, kind.minimum, kind.maximum) == (9, 2, None, None)
    assert kind.filled_share(11) == pytest.approx(2 / 11)
    amount = lines.column("price_subtotal")
    assert (amount.minimum, amount.maximum) == (Decimal("0.00"), Decimal("9999.00"))


async def test_dates_json_and_an_outline_that_reads_no_row() -> None:
    made, gateway = profiler()
    orders = await made.profile("sale_order")
    placed = orders.column("date_order")
    assert placed.kind == "datetime" and placed.distinct == 8
    assert placed.minimum == dt.datetime(2025, 1, 15, 10, 0)
    assert placed.maximum == dt.datetime(2026, 12, 1, 8, 0)
    assert orders.column("state").distinct == 4  # sale, draft, cancel, sent
    assert orders.column("team_id").nulls == 1

    # JSON is counted as filled or empty and no further.
    teams = await made.profile("crm_team")
    name = teams.column("name")
    assert (name.kind, name.nulls, name.distinct) == ("json", 0, None)

    gateway.speaking.asked.clear()
    outline = await made.outline("sale_order")
    assert outline.rows_read == 0 and outline.rows_estimate == 8
    assert [c.name for c in outline.columns] == [c.name for c in orders.columns]
    assert gateway.speaking.asked == []  # the catalog was asked, the rows were not


async def test_one_statement_per_table_and_one_row_back() -> None:
    made, gateway = profiler("erpnext")
    await made.profile("tabSales Order Item")

    (asked,) = gateway.speaking.asked
    assert asked.startswith("SELECT COUNT(*) AS n, ")
    assert "FROM (SELECT * FROM `tabSales Order Item` LIMIT 100000) q" in asked


async def test_a_wide_table_is_asked_in_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("truejoin.adapters.outbound.db.profiler.COLUMNS_PER_QUERY", 4)
    made, gateway = profiler()
    orders = await made.profile("sale_order")  # nine columns

    assert len(gateway.speaking.asked) == 3
    assert orders.column("amount_untaxed").maximum == Decimal("9999.00")
    assert all(c.nulls is not None for c in orders.columns)


async def test_a_big_table_is_read_in_part_and_says_so() -> None:
    made, _ = profiler(max_rows=5)
    lines = await made.profile("sale_order_line")

    assert (lines.rows_read, lines.sampled) == (5, True)
    assert lines.rows == 11  # the planner's estimate, not the five rows read
    assert lines.notes == ("figures are from the first 5 rows",)


async def test_without_an_estimate_the_rows_read_are_the_figure() -> None:
    made, gateway = profiler()
    gateway.analysed = False
    assert await made.tables() == dict.fromkeys(gateway.world.tables)
    lines = await made.profile("sale_order_line")
    assert lines.rows_estimate is None and lines.rows == 11


async def test_tables_come_with_the_planners_estimates() -> None:
    made, _ = profiler()
    found = await made.tables()
    assert found["sale_order_line"] == 11 and found["sale_order"] == 8 and len(found) == 8


async def test_the_values_of_a_status_column() -> None:
    made, _ = profiler()
    states = await made.values("sale_order", "state")

    assert [(v.value, v.rows) for v in states][0] == ("sale", 5)
    assert {v.value: v.rows for v in states} == {"sale": 5, "draft": 1, "cancel": 1, "sent": 1}
    assert len(await made.values("sale_order", "state", limit=2)) == 2


async def test_a_personal_column_is_counted_and_never_quoted() -> None:
    made, gateway = profiler()
    gateway.speaking._run("ALTER TABLE res_company ADD COLUMN email VARCHAR(64)")
    gateway.speaking._run("ALTER TABLE res_company ADD COLUMN phone_number INTEGER")
    gateway.speaking._run("UPDATE res_company SET email = 'a@example.com', phone_number = 5551234")
    gateway.speaking.asked.clear()

    company = await made.profile("res_company")
    email, phone = company.column("email"), company.column("phone_number")
    assert email.personal and email.distinct == 1 and email.nulls == 0
    assert phone.personal and (phone.minimum, phone.maximum) == (None, None)
    assert "MIN(" not in gateway.speaking.asked[0].split('"phone_number"')[-1]
    with pytest.raises(TableProfileError, match="looks personal"):
        await made.values("res_company", "email")
    assert not company.column("name").personal


async def test_a_table_that_is_not_there_or_cannot_be_named() -> None:
    made, gateway = profiler()
    with pytest.raises(TableProfileError, match="no table 'nope'"):
        await made.profile("nope")

    strict = SqlTableProfiler(gateway, "postgresql")  # the dialect's own strict quoting
    gateway.world.tables  # noqa: B018
    with pytest.raises(TableProfileError, match="no table"):
        await strict.profile('x"; DROP TABLE sale_order; --')
    assert (await made.profile("sale_order")).rows_read == 8


async def test_a_database_that_refuses_or_stalls_is_an_error_without_its_text() -> None:
    made, gateway = profiler(timeout_seconds=0.05)

    async def stall(query: str, params: Any = None) -> list[dict[str, Any]]:
        await asyncio.sleep(1)
        return []

    gateway.execute_query = stall  # type: ignore[method-assign]
    with pytest.raises(TableProfileError, match="no answer within 0.05 s"):
        await made.profile("sale_order")

    async def refuse(query: str, params: Any = None) -> list[dict[str, Any]]:
        raise RuntimeError(f"permission denied; statement was: {query}")

    gateway.execute_query = refuse  # type: ignore[method-assign]
    with pytest.raises(TableProfileError) as refused:
        await made.profile("sale_order")
    assert str(refused.value) == "the database refused (RuntimeError)"


def test_kinds_across_the_engines() -> None:
    for db_type, kind in {
        "integer": "integer", "bigint": "integer", "tinyint": "integer", "INT": "integer",
        "numeric": "number", "decimal(21,9)": "number", "double precision": "number",
        "float": "number", "money": "number", "real": "number",
        "date": "date", "timestamp without time zone": "datetime", "datetime2": "datetime",
        "DATETIME": "datetime", "character varying": "text", "nvarchar": "text",
        "longtext": "text", "uuid": "text", "boolean": "boolean", "bit": "boolean",
        "jsonb": "json", "JSON": "json", "bytea": "other", "USER-DEFINED": "other",
        "ARRAY": "other", "": "other",
    }.items():  # fmt: skip
        assert kind_of(db_type) == kind, db_type
    assert kind_of("NUMBER", 0) == "integer" and kind_of("NUMBER", 2) == "number"
    assert kind_of("NUMBER") == "number"
    # Nothing after the point: an integer whatever it is called.
    for whole in ("NUMBER(8)", "number(10, 0)", "DECIMAL(8,0)", "numeric(12)", "dec(5,0)"):
        assert kind_of(whole) == "integer", whole
    for fraction in ("NUMBER(8,2)", "DECIMAL(18,3)", "numeric(12, 4)", "decimal"):
        assert kind_of(fraction) == "number", fraction


def test_shares_of_an_unread_or_empty_column() -> None:
    unread = ColumnProfile("x", "json", "json", nulls=0)
    assert unread.distinct_share(10) is None and unread.filled_share(0) is None
    assert ColumnProfile("x", "text", "text", nulls=4, distinct=3).distinct_share(4) is None
    empty = TableProfile("t", None, 0, False, ())
    assert empty.rows == 0
    with pytest.raises(KeyError):
        empty.column("x")


async def test_lines_are_added_up_against_their_documents_in_one_statement() -> None:
    made, gateway = profiler()
    found = await made.lines_add_up(
        "sale_order_line", "order_id", ["price_subtotal", "product_uom_qty"],
        "sale_order", "id", ["amount_untaxed", "currency_rate"],
    )  # fmt: skip

    assert found.documents == 8
    # Every order's lines come to its untaxed amount; nothing else agrees throughout.
    assert found.agreeing[("price_subtotal", "amount_untaxed")] == 8
    assert found.agreeing[("product_uom_qty", "amount_untaxed")] < 8
    assert found.agreeing[("price_subtotal", "currency_rate")] == 0
    assert found.sums == {
        "price_subtotal": Decimal("20176.00"),
        "product_uom_qty": Decimal("25.00"),
    }
    assert len(gateway.speaking.asked) == 1
    # No order's total is zero, so every agreement says something.
    assert found.telling[("price_subtotal", "amount_untaxed")] == (8, 8)


async def test_nothing_equal_to_nothing_is_not_counted_as_telling() -> None:
    made, gateway = profiler()
    await gateway.execute_query("UPDATE sale_order SET amount_untaxed = 0 WHERE id > 3")
    await gateway.execute_query("UPDATE sale_order_line SET price_subtotal = 0 WHERE order_id > 3")
    found = await made.lines_add_up(
        "sale_order_line", "order_id", ["price_subtotal"], "sale_order", "id", ["amount_untaxed"]
    )
    assert found.agreeing[("price_subtotal", "amount_untaxed")] == 8
    assert found.telling[("price_subtotal", "amount_untaxed")] == (3, 3)


async def test_many_pairs_are_asked_in_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("truejoin.adapters.outbound.db.profiler.PAIRS_PER_QUERY", 1)
    made, gateway = profiler()
    found = await made.lines_add_up(
        "sale_order_line", "order_id", ["price_subtotal", "product_uom_qty"],
        "sale_order", "id", ["amount_untaxed"],
    )  # fmt: skip
    assert len(gateway.speaking.asked) == 2 and len(found.agreeing) == 2
    assert found.sums["price_subtotal"] == Decimal("20176.00")


async def test_the_languages_a_name_is_kept_in() -> None:
    made, _ = profiler()
    assert set(await made.json_keys("crm_team", "name")) == {"en_US", "tr_TR"}
    # Every product has an English name; one has no Turkish one.
    assert (await made.json_keys("product_template", "name"))[0] == "en_US"
    assert await made.json_keys("sale_order", "name") == ()  # not JSON: no keys, no error
    with pytest.raises(TableProfileError, match="looks personal"):
        await made.json_keys("res_company", "email")


async def test_lines_of_one_kind_alone() -> None:
    made, _ = profiler("erpnext")
    where = (
        "tabSales Order Item", "parent", "net_amount", "tabSales Order", "name", "net_total",
    )  # fmt: skip
    by_kind = await made.lines_add_up_by(*where, "parenttype")
    orders, agreeing = by_kind["Sales Order"]
    assert orders == agreeing and orders >= 3  # the lines that are an order's own add up
    everything = await made.lines_add_up(
        where[0], where[1], [where[2]], where[3], where[4], [where[5]]
    )
    assert everything.agreeing[("net_amount", "net_total")] < everything.documents
    only = await made.lines_add_up(
        where[0], where[1], [where[2]], where[3], where[4], [where[5]],
        only=("parenttype", "Sales Order"),
    )  # fmt: skip
    assert only.agreeing[("net_amount", "net_total")] == only.documents


async def test_two_totals_a_rate_apart() -> None:
    made, _ = profiler("erpnext")
    found = await made.totals_related(
        "tabSales Order", "net_total", "base_net_total", ["conversion_rate"]
    )
    differing, times, divided = found["conversion_rate"]
    # Where the two differ at all, the company's total is the order's times the rate.
    assert differing >= 1 and times == differing and divided == 0


async def test_a_rate_is_one_for_some_currency() -> None:
    made, _ = profiler()
    by_currency = await made.ranges_by("sale_order", "currency", ["currency_rate"])
    assert by_currency["TRY"][1]["currency_rate"] == (Decimal("1.000000"), Decimal("1.000000"))
    assert by_currency["EUR"][1]["currency_rate"][0] == Decimal("0.025000")
    assert by_currency["TRY"][0] == 6


async def test_rows_marked_as_something_else_carry_no_amount() -> None:
    made, _ = profiler()
    rows, came_to = await made.amounts_where_filled(
        "sale_order_line", "display_type", ["price_subtotal", "product_uom_qty"]
    )
    assert rows == 2 and came_to == {
        "price_subtotal": Decimal("0.00"),
        "product_uom_qty": Decimal("0.00"),
    }


async def test_a_quantity_times_a_price() -> None:
    made, gateway = profiler()
    gateway.speaking._run("ALTER TABLE sale_order_line ADD COLUMN price_unit NUMERIC(12, 2)")
    gateway.speaking._run(
        "UPDATE sale_order_line SET price_unit = price_subtotal / NULLIF(product_uom_qty, 0)"
    )
    rows, found = await made.products_match(
        "sale_order_line", ["product_uom_qty", "price_unit"], ["price_subtotal"]
    )
    assert rows == 11
    assert (
        found[("product_uom_qty", "price_unit", "price_subtotal")] == 9
    )  # the two headings have none
