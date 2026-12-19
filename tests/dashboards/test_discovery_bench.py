"""The yardstick discovery will be measured with, tested before there is any discovery."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from bench.discovery.score import Proposal, Thresholds, report, score, verdict
from bench.discovery.worlds import DuckDbSpeaking, check_world, load_world_from
from tests.dashboards.support import load_world
from tests.dashboards.test_checker import changed
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns

ROOT = Path(__file__).parents[2]
HELDOUT = ROOT / "bench" / "discovery" / "heldout"
PATTERN = builtin_patterns()["transactions"]


async def scored(world_name: str = "odoo", **proposal):
    world = load_world(world_name)
    proposal.setdefault("candidates", (world.profile.fact.table,))
    proposal.setdefault("profile", world.profile)
    return await score(
        world_name, PATTERN, world.profile, Proposal(**proposal), DuckDbSpeaking.holding(world)
    )


# -- the thresholds are the ones written down -----------------------------------------


def test_the_thresholds_are_as_written_on_2026_12_19() -> None:
    assert Thresholds.written() == Thresholds(
        fact_in_top=5,
        join_recall_min=0.90,
        role_accuracy_min=0.80,
        wrong_but_sure_max=0,
        questions_max=3,
        approvals_min=1,
    )


# -- the scorer ------------------------------------------------------------------------


@pytest.mark.parametrize("world", ["odoo", "erpnext"])
async def test_the_hand_written_profile_scores_full_marks_against_itself(world: str) -> None:
    one = await scored(world)

    assert one.fact_rank == 1 and one.wrong == frozenset()
    assert one.joins_found == one.joins_expected
    assert one.roles_right == one.roles_expected == 6 and one.roles_missed == ()
    assert verdict([one]) == []


async def test_roles_are_compared_by_value_not_by_text() -> None:
    # Another spelling, other aliases, other role numbers: the same reading.
    world = load_world("odoo")
    data = world.profile.model_dump(mode="json", exclude_none=True)
    roles = data["roles"]
    roles["measure_1"]["expr"] = (
        "(l.price_subtotal) / (CASE WHEN s.currency_rate = 0 THEN 1 ELSE s.currency_rate END)"
    )
    roles["dimension_1"], roles["dimension_3"] = roles["dimension_3"], roles["dimension_1"]
    same = type(world.profile).model_validate(data)

    one = await scored(profile=same)
    assert one.roles_right == 6 and one.wrong == frozenset()


async def test_a_rate_the_wrong_way_round_is_a_wrong_measure() -> None:
    world = load_world("odoo")
    wrong = changed(world.profile, roles__measure_1__expr="l.price_subtotal * s.currency_rate")

    unflagged = await scored(profile=wrong)
    assert unflagged.wrong == frozenset({"measure"}) == unflagged.wrong_but_sure
    assert unflagged.roles_missed == ("measure_1",)
    assert verdict([unflagged]) == ["odoo: wrong and not flagged: measure"]

    flagged = await scored(profile=wrong, unsure=frozenset({"measure"}), questions=1)
    assert flagged.wrong == frozenset({"measure"}) and flagged.wrong_but_sure == frozenset()
    assert verdict([flagged]) == []  # 5 of 6 roles is above the bar, and it said it was unsure


async def test_a_missing_condition_is_wrong_rows() -> None:
    world = load_world("odoo")
    loose = changed(world.profile, filters=[{"expr": "l.display_type IS NULL"}])
    one = await scored(profile=loose)

    assert "rows" in one.wrong
    # Lines 7, 8 and 9: a draft's, a cancelled order's and a sent quotation's.
    assert one.notes == ("rows: 3 too many, 0 missing",)
    assert one.roles_right == 6  # on the rows both read, every role agrees


async def test_another_date_column_is_a_wrong_date() -> None:
    world = load_world("erpnext")
    other = changed(world.profile, roles__date__expr="CAST('2025-01-01' AS DATE)")
    one = await scored("erpnext", profile=other)
    assert one.wrong == frozenset({"date"}) and "date" in one.roles_missed


async def test_another_fact_table_is_wrong_throughout() -> None:
    world = load_world("odoo")
    data = world.profile.model_dump(mode="json", exclude_none=True)
    data.update(
        fact={"alias": "s", "table": "sale_order"},
        joins=[],
        filters=[],
        header=None,
        roles={
            "row_id": {"expr": "s.id"},
            "date": {"expr": "CAST(s.date_order AS DATE)"},
            "measure_1": {"expr": "s.amount_untaxed"},
        },
    )
    data.pop("header")
    headers = type(world.profile).model_validate(data)

    one = await scored(profile=headers, candidates=("sale_order", "sale_order_line"))
    assert one.fact_rank == 2
    assert one.wrong == frozenset({"fact", "rows", "measure", "date"})
    assert one.roles_right == 0 and one.joins_found == 0
    assert one.notes == ("fact is sale_order, expected sale_order_line",)


async def test_joins_are_compared_by_the_columns_they_equate() -> None:
    world = load_world("odoo")
    fewer = changed(
        world.profile,
        joins=[j for j in world.profile.model_dump(mode="json")["joins"] if j["alias"] != "tm"],
        roles__dimension_2=None,
    )
    one = await scored(profile=fewer)
    assert (one.joins_found, one.joins_expected) == (4, 5)
    assert one.roles_missed == ("dimension_2",)


# -- the verdict -----------------------------------------------------------------------


async def test_every_threshold_can_fail_and_says_so() -> None:
    good = await scored()
    assert verdict([good]) == []

    late = await scored(candidates=("a", "b", "c", "d", "e", "sale_order_line"))
    absent = await scored(candidates=("a",))
    chatty = await scored(questions=4)
    unapproved = await scored(approvals=0)
    assert verdict([late]) == ["odoo: the fact table is candidate 6 (first 5)"]
    assert verdict([absent]) == ["odoo: the fact table is not a candidate (first 5)"]
    assert verdict([chatty]) == ["odoo: 4 questions (at most 3)"]
    assert verdict([unapproved]) == ["odoo: published with no approval"]

    world = load_world("odoo")
    joins = world.profile.model_dump(mode="json")["joins"]
    bare = changed(
        world.profile,
        joins=joins[:1],
        roles__dimension_1=None,
        roles__dimension_2=None,
        roles__dimension_3=None,
    )
    thin = await scored(profile=bare)
    assert verdict([thin]) == [
        "joins: 20% found (at least 90%)",
        "roles: 50% right (at least 80%)",
    ]
    # Shares are over every schema together: a full one beside it is not enough.
    assert verdict([thin, good]) == [
        "joins: 60% found (at least 90%)",
        "roles: 75% right (at least 80%)",
    ]
    assert "odoo" in report([thin, good]) and "1/5" in report([thin])


# -- discovery may not know a product by name --------------------------------------------

#: Words that would mean the code recognises a product instead of reading a schema.
PRODUCT_WORDS = (
    "odoo", "erpnext", "frappe", "dolibarr", "northwind", "tiger",
    "sale_order", "sales order", "tabsales", "docstatus", "parenttype", "price_subtotal",
    "currency_rate", "conversion_rate", "amount_untaxed", "base_net", "display_type",
    "llx_", "commande", "fk_statut", "fk_soc", "total_ht", "multicurrency",
    "order_details", "lg_0", "logicalref", "trcode", "stline", "linenet", "clcard",
)  # fmt: skip
DISCOVERY_CODE = (
    "truejoin/domain/dashboards",
    "truejoin/application/dashboards",
    "truejoin/adapters/outbound/dashboards",
    "truejoin/adapters/outbound/superset",
    "truejoin/adapters/outbound/sqlglot_dataset.py",
    "truejoin/adapters/inbound/cli/dashboards.py",
    "truejoin/ports/dashboard_host.py",
    "truejoin/ports/dataset_sql.py",
)


def test_no_product_is_known_by_name() -> None:
    found = []
    for place in DISCOVERY_CODE:
        path = ROOT / place
        files = [path] if path.is_file() else sorted(path.rglob("*"))
        for file in files:
            if file.suffix not in (".py", ".yaml"):
                continue
            text = file.read_text(encoding="utf-8").lower()
            found += [f"{file.relative_to(ROOT)}: {word}" for word in PRODUCT_WORDS if word in text]
    assert found == []


# -- the held-out worlds ---------------------------------------------------------------------


@pytest.mark.parametrize("name", ["northwind", "dolibarr", "logo"])
async def test_a_held_out_world_is_what_its_answer_sheet_says(name: str) -> None:
    # This checks the answer sheet against its own data. It is not discovery, and
    # discovery is not run on these worlds before Phase 4.
    world = load_world_from(HELDOUT / name)
    await check_world(world, DuckDbSpeaking.holding(world))
    assert len(world.expected["traps"]) >= 4


def test_the_held_out_worlds_are_read_from_nowhere_else() -> None:
    allowed = {
        Path("tests/dashboards/test_discovery_bench.py"),
        Path("bench/discovery/heldout_run.py"),  # Phase 4's runner, when it exists
    }
    names = re.compile(r"heldout|northwind|dolibarr|LG_001", re.IGNORECASE)
    offenders = []
    for folder in ("truejoin", "tests/dashboards", "bench/discovery"):
        for file in sorted((ROOT / folder).rglob("*.py")):
            relative = file.relative_to(ROOT)
            if relative in allowed:
                continue
            if names.search(file.read_text(encoding="utf-8")):
                offenders.append(str(relative))
    assert offenders == []
