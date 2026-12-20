"""The checks, run on the two worlds: the right profile passes, each trap is caught."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

import pytest

from tests.dashboards.support import DuckDbSpeaking, World, load_world
from truejoin.adapters.outbound.dashboards.profile_files import read_profile, write_profile
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.application.dashboards.checker import ProfileChecker
from truejoin.domain.dashboards.checks import CheckReport, CheckResult, share, within_tolerance
from truejoin.domain.dashboards.profile import Profile
from truejoin.ports.dataset_sql import DatasetSqlError

pytestmark = pytest.mark.asyncio


def changed(profile: Profile, **parts: Any) -> Profile:
    """``profile`` with some of its parts replaced, read again as a file would be."""
    data = profile.model_dump(mode="json", exclude={"certification"}, exclude_none=True)
    for path, value in parts.items():
        target = data
        *way, last = path.split("__")
        for step in way:
            target = target[int(step) if step.isdigit() else step]
        if value is None:
            del target[int(last) if last.isdigit() else last]
        else:
            target[last] = value
    return Profile.model_validate(data)


async def report(world: World, profile: Profile | None = None) -> CheckReport:
    database = DuckDbSpeaking.holding(world)
    return await ProfileChecker(SqlglotDatasetCompiler()).check(profile or world.profile, database)


@pytest.fixture(scope="module")
def odoo() -> World:
    return load_world("odoo")


@pytest.fixture(scope="module")
def erpnext() -> World:
    return load_world("erpnext")


# -- the right profile ------------------------------------------------------


@pytest.mark.parametrize("name", ["odoo", "erpnext"])
async def test_the_hand_written_profile_has_nothing_to_stop_it(name: str) -> None:
    world = load_world(name)
    found = await report(world)

    assert found.stops == ()
    assert found.of("has_rows").detail == {"rows": world.expected["referee"]["rows"]}
    assert found.of("grain_unique").outcome == "pass"
    assert found.of("header_matches_lines").outcome == "pass"
    assert Decimal(found.of("header_matches_lines").detail["lines"]) == Decimal(
        world.expected["referee"]["measure_1"]
    )


async def test_what_the_status_condition_leaves_out_is_shown(odoo: World) -> None:
    # The trap "no_state_filter": 24076 with every order, 6000 with the confirmed ones.
    state = (await report(odoo)).of("excluded_share", "filters[0]")

    assert state.outcome == "info"
    assert state.detail["condition"] == "s.state = 'sale'"
    assert Decimal(state.detail["amount_out"]) == Decimal("24076") - Decimal("6000")
    assert Decimal(state.detail["share_of_amount"]) == Decimal("0.7508")


async def test_a_team_without_a_name_is_a_warning(odoo: World) -> None:
    team = (await report(odoo)).of("label_nulls", "dimension_2")

    assert team.outcome == "warn"
    assert team.detail == {"without_label": 1, "rows": 6, "share": "0.1667"}


async def test_the_dates_are_reported(odoo: World) -> None:
    dates = (await report(odoo)).of("date_range")

    assert dates.outcome == "info"
    assert dates.detail["without_date"] == 0
    assert dates.detail["first"] <= dates.detail["last"]


# -- the traps ---------------------------------------------------------------


async def test_odoo_amount_not_converted_is_stopped(odoo: World) -> None:
    naive = changed(odoo.profile, roles__measure_1__expr="l.price_subtotal")
    found = (await report(odoo, naive)).of("header_matches_lines")

    assert found.outcome == "stop"
    assert Decimal(found.detail["lines"]) == Decimal(
        odoo.expected["traps"]["no_conversion"]["gives"]
    )
    assert Decimal(found.detail["header"]) == Decimal("6000")


async def test_odoo_rate_the_wrong_way_round_is_stopped(odoo: World) -> None:
    wrong = changed(odoo.profile, roles__measure_1__expr="l.price_subtotal * s.currency_rate")
    found = (await report(odoo, wrong)).of("header_matches_lines")

    assert found.outcome == "stop"
    assert Decimal(found.detail["lines"]) == Decimal("2002.50")


async def test_erpnext_rate_the_wrong_way_round_is_stopped(erpnext: World) -> None:
    wrong = changed(erpnext.profile, roles__measure_1__expr="i.net_amount / s.conversion_rate")
    found = (await report(erpnext, wrong)).of("header_matches_lines")

    assert found.outcome == "stop"
    assert Decimal(found.detail["lines"]) == Decimal("1752.50")


async def test_erpnext_amount_not_converted_is_stopped(erpnext: World) -> None:
    naive = changed(erpnext.profile, roles__measure_1__expr="i.net_amount")
    found = (await report(erpnext, naive)).of("header_matches_lines")

    assert found.outcome == "stop"
    assert Decimal(found.detail["lines"]) == Decimal("1850.00")


async def test_a_join_that_repeats_rows_is_stopped(odoo: World) -> None:
    joins = odoo.profile.model_dump(mode="json")["joins"]
    joins.append({"alias": "r", "table": "sale_order_tag_rel", "match": {"order_id": "s.id"}})
    found = await report(odoo, changed(odoo.profile, joins=joins))

    grain = found.of("grain_unique")
    assert grain.outcome == "stop"
    assert grain.detail["rows"] > grain.detail["distinct"] == 6
    assert "r" in grain.detail["unproven_joins"]
    # The repeated lines also no longer add up to their orders.
    assert found.of("header_matches_lines").outcome == "stop"


async def test_two_currencies_in_one_measure_are_stopped(odoo: World) -> None:
    joins = odoo.profile.model_dump(mode="json")["joins"]
    joins.append({"alias": "co", "table": "res_company", "match": {"id": "s.company_id"}})
    with_unit = changed(odoo.profile, joins=joins, roles__measure_1__unit="co.currency")
    found = await report(odoo, with_unit)

    mixed = found.of("unit_mixed", "measure_1")
    assert mixed.outcome == "stop"
    assert mixed.detail == {"units": 2}
    assert [r.name for r in found.blocking()] == ["unit_mixed"]
    assert found.blocking(frozenset({"unit_mixed"})) == ()


async def test_one_unit_passes(erpnext: World) -> None:
    with_unit = changed(erpnext.profile, roles__measure_1__unit="s.company")
    assert (await report(erpnext, with_unit)).of("unit_mixed", "measure_1").outcome == "pass"


async def test_a_name_read_in_one_language_only_is_seen(odoo: World) -> None:
    one = changed(odoo.profile, roles__dimension_3__expr="t.name->>'tr_TR'")
    product = (await report(odoo, one)).of("label_nulls", "dimension_3")

    assert product.outcome == "warn"
    assert product.detail["without_label"] == 1


async def test_a_profile_that_selects_nothing_is_stopped(odoo: World) -> None:
    filters = [{"expr": "s.state = 'no such state'"}]
    found = await report(odoo, changed(odoo.profile, filters=filters))

    assert [r.name for r in found.stops] == ["has_rows"]


async def test_the_other_document_kinds_are_what_the_parent_condition_leaves_out(
    erpnext: World,
) -> None:
    kind = (await report(erpnext)).of("excluded_share", "filters[1]")
    assert kind.detail["rows_out"] > 0


# -- how the questions are asked ----------------------------------------------


class Recording:
    def __init__(self, inner: DuckDbSpeaking) -> None:
        self._inner = inner
        self.asked: list[str] = []

    async def execute_query(self, query: str, params: Any = None) -> list[dict[str, Any]]:
        self.asked.append(query)
        rows = await self._inner.execute_query(query, params)
        assert len(rows) == 1, "a check brings one row back, never the data"
        return rows


async def test_three_questions_each_answered_in_one_row(odoo: World) -> None:
    source = Recording(DuckDbSpeaking.holding(odoo))
    await ProfileChecker(SqlglotDatasetCompiler()).check(odoo.profile, source)

    assert len(source.asked) == 3
    assert all(sql.lstrip().upper().startswith("SELECT") for sql in source.asked)
    assert all(";" not in sql for sql in source.asked)


async def test_a_question_that_takes_too_long_is_given_up(odoo: World) -> None:
    class Slow:
        async def execute_query(self, query: str, params: Any = None) -> list[dict[str, Any]]:
            await asyncio.sleep(5)
            return []

    checker = ProfileChecker(SqlglotDatasetCompiler(), timeout_seconds=0.05)
    with pytest.raises(asyncio.TimeoutError):
        await checker.check(odoo.profile, Slow())


@pytest.mark.parametrize(
    "hostile",
    [
        "(SELECT MAX(amount_untaxed) FROM sale_order)",
        "pg_read_file('/etc/passwd')",
        "s.amount_untaxed; DROP TABLE sale_order",
    ],
)
async def test_the_header_and_the_unit_are_held_to_the_same_rule(odoo: World, hostile: str) -> None:
    with pytest.raises(DatasetSqlError):
        await report(odoo, changed(odoo.profile, header__total=hostile))
    with pytest.raises(DatasetSqlError):
        await report(odoo, changed(odoo.profile, roles__measure_1__unit=hostile))


# -- the model ----------------------------------------------------------------


async def test_header_and_unit_are_part_of_what_is_certified(odoo: World) -> None:
    profile = odoo.profile
    assert changed(profile, header__total="s.amount_total").definition != profile.definition
    assert changed(profile, roles__measure_1__unit="s.currency").definition != profile.definition
    assert changed(profile, header=None).definition != profile.definition


async def test_header_must_be_on_a_joined_table(odoo: World) -> None:
    with pytest.raises(ValueError, match="header"):
        changed(odoo.profile, header__alias="nobody")
    with pytest.raises(ValueError, match="header"):
        changed(odoo.profile, header__total=" ")


async def test_header_and_unit_survive_the_file(odoo: World) -> None:
    profile = changed(odoo.profile, roles__measure_1__unit="s.currency")
    again = read_profile(write_profile(profile))
    assert again.header == profile.header
    assert again.roles["measure_1"].unit == "s.currency"
    assert again.definition == profile.definition


async def test_extra_columns_cannot_take_a_role_name(odoo: World) -> None:
    compiler = SqlglotDatasetCompiler()
    with pytest.raises(DatasetSqlError, match="extra"):
        compiler.compile(odoo.profile, extra={"row_id": "l.id"})
    with pytest.raises(DatasetSqlError, match="extra"):
        compiler.compile(odoo.profile, extra={'x" FROM t --': "l.id"})
    assert "WHERE" not in compiler.compile(odoo.profile, filtered=False).sql


async def test_tolerance_and_share() -> None:
    assert within_tolerance(Decimal("6000.00"), Decimal("6000.004"))
    assert within_tolerance(Decimal("1000"), Decimal("1004"))
    assert not within_tolerance(Decimal("1000"), Decimal("1006"))
    assert within_tolerance(Decimal("0"), Decimal("0"))
    assert not within_tolerance(Decimal("5"), Decimal("0"))
    assert share(Decimal(1), Decimal(0)) is None
    with pytest.raises(KeyError):
        CheckReport((CheckResult("a", "pass", ""),)).of("b")
