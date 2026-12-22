from __future__ import annotations

import pytest

from tests.dashboards.support import load_world
from truejoin.application.dashboards.drafting import (
    Breakdown,
    offered_breakdowns,
    with_breakdowns,
)


def _join(alias: str, table: str, on: str) -> dict[str, object]:
    return {"alias": alias, "table": table, "match": {"id": on}, "evidence": {"source": "schema"}}


def test_twins_are_offered_once_and_the_list_is_bounded() -> None:
    found = [
        Breakdown("t1.code", "Product", 40, 1.0, (), "schema"),
        Breakdown("t1.name", "Product", 40, 0.9, (), "schema", same_as="t1.code"),
        *(Breakdown(f"t{i}.x", f"B{i}", 5, 0.5, (), "schema") for i in range(2, 20)),
    ]
    offered = offered_breakdowns(found, limit=5)
    assert [b.expr for b in offered] == ["t1.code", "t2.x", "t3.x", "t4.x", "t5.x"]


def test_picked_breakdowns_replace_the_four_and_idle_joins_go() -> None:
    profile = load_world("odoo").profile
    before = {join.alias for join in profile.joins}
    group = Breakdown(
        "g2.name", "Group", 3, 1.0,
        (_join("g1", "product_product", "l.product_id"),
         _join("g2", "product_category", "g1.categ_id")),
        "schema",
    )  # fmt: skip
    many = Breakdown(
        "g3.name", "Customer", 400, 1.0, (_join("g3", "res_partner", "s.partner_id"),), "schema"
    )
    changed = with_breakdowns(profile, [many, group])
    dims = {n: r.expr for n, r in changed.roles.items() if n.startswith("dimension_")}
    # Few values first: the pattern draws the first two as bars.
    assert dims == {"dimension_1": "g2.name", "dimension_2": "g3.name"}
    # The order stays (the header and the date read it); what only the old
    # breakdowns read (product, template, category, team) goes.
    assert before == {"s", "p", "t", "c", "tm"}
    assert {join.alias for join in changed.joins} == {"s", "g1", "g2", "g3"}
    with pytest.raises(ValueError, match="at most 4"):
        with_breakdowns(profile, [many] * 5)
    clash = Breakdown("s.x", "X", 2, 1.0, (_join("g1", "res_partner", "l.x"),), "schema")
    with pytest.raises(ValueError, match="names two tables"):
        with_breakdowns(profile, [group, clash])


def test_a_join_only_the_currency_is_read_from_stays() -> None:
    from truejoin.domain.dashboards.profile import Profile

    data = load_world("odoo").profile.model_dump(mode="json", exclude_none=True)
    data["joins"].append(_join("cur", "res_currency", "s.currency_id"))
    data["roles"]["measure_1"]["unit"] = "cur.name"
    changed = with_breakdowns(Profile.model_validate(data), [])
    assert {join.alias for join in changed.joins} == {"s", "cur"}


async def test_a_row_is_named_by_the_column_people_read_not_its_code() -> None:
    from truejoin.application.dashboards.drafting import _readable
    from truejoin.domain.dashboards.table_profile import ColumnProfile, TableProfile, ValueCount

    def text(name: str) -> ColumnProfile:
        return ColumnProfile(name, "text", "varchar", nulls=0, distinct=100)

    table = TableProfile(
        "product", 100, 100, False,
        (ColumnProfile("id", "integer", "integer", 0, 100), text("code"), text("name")),
        primary_key=("id",),
    )  # fmt: skip
    said = {
        "code": ("P0001", "P0002", "P0003"),
        "name": ("Mineral water 1 l", "Feta cheese 500 g", "Rice"),
    }

    class Values:
        async def values(self, table: str, column: str, limit: int = 12) -> tuple[ValueCount, ...]:
            return tuple(ValueCount(v, 1) for v in said[column])

    chosen = await _readable(Values(), table, table.column("code"))  # type: ignore[arg-type]
    assert chosen.name == "name"
