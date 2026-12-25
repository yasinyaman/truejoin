"""The menu and the plan it makes: what is offered, what comes ticked, what is drawn."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from tests.dashboards.support import load_world
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.dashboards.profile_files import read_profile, write_profile
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.application.dashboards.drafting import Breakdown
from truejoin.application.dashboards.menu import _compared, _periods, borne_out, menu_for
from truejoin.domain.dashboards.pattern import PatternError
from truejoin.domain.dashboards.plan import Need, Plan, planned
from truejoin.domain.dashboards.profile import Profile

PATTERN = builtin_patterns()["transactions"]
PROFILE = load_world("odoo").profile


class Rows:
    """Answers the menu's own query; ``counts`` by role, else ``values``."""

    def __init__(self, first: Any, last: Any, values: int = 3, **counts: int) -> None:
        self.answer = {"FIRST_DAY": first, "LAST_DAY": last}
        self.answer |= {f"n_dimension_{i}": counts.get(f"d{i}", values) for i in range(1, 5)}

    async def execute_query(self, sql: str, *args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        assert "MIN(" in sql
        return [self.answer]


class Refuses:
    async def execute_query(self, sql: str, *args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        raise RuntimeError("no")


def own_breakdowns() -> list[Breakdown]:
    return [
        Breakdown(r.expr, r.title.get("en"), 3, 1.0, (), "schema")
        for n, r in PROFILE.roles.items()
        if n.startswith("dimension_")
    ]


async def the_menu(source: Any) -> Any:
    return await menu_for(SqlglotDatasetCompiler(), source, PATTERN, PROFILE, own_breakdowns())


YEARS = (dt.date(2022, 1, 1), dt.datetime(2026, 1, 1, 12))


async def test_what_comes_ticked_is_the_patterns_own_dashboard() -> None:
    menu = await the_menu(Rows(*YEARS))
    profile = menu.applied(PATTERN, PROFILE, menu.question.assumed)
    assert profile == PROFILE and profile.plan is None
    assert planned(PATTERN, profile.plan, {}) is PATTERN
    kinds = [menu.lines[i].kind for i in menu.question.assumed]
    assert kinds.count("trend") == 1 and kinds.count("ranking") == len(own_breakdowns())


async def test_what_the_rows_do_not_bear_out_is_not_offered_and_said() -> None:
    few = await the_menu(Rows("2026-01-05 08:00:00", "2026-03-20", d1=1, d2=9))
    assert {line.grain for line in few.lines if line.kind == "trend"} == {"week", "month"}
    notes = " ".join(few.question.notes)
    assert "fewer than 3 periods by quarter, year" in notes and "one value at most" in notes
    assert "Shares are offered for up to 6 values" in notes
    shares = [line for line in few.lines if line.kind == "share"]
    assert {line.metrics for line in shares} <= {("total_1",), ("total_2",), ("total_3",)}
    # Left as it came it is still the usual dashboard, whatever was not offered.
    assert few.applied(PATTERN, PROFILE, few.question.assumed) is PROFILE

    blind = await the_menu(Refuses())
    assert not any(line.kind == "trend" for line in blind.lines)
    assert "the dates could not be read" in blind.question.notes[0]


def test_periods_are_the_calendars() -> None:
    first, last = dt.date(2025, 12, 31), dt.date(2026, 2, 1)
    assert [_periods(first, last, g) for g in ("week", "month", "quarter", "year")] == [5, 3, 2, 2]


async def test_a_plan_is_drawn_kept_and_no_part_of_what_is_certified() -> None:
    menu = await the_menu(Rows(*YEARS, d1=40, d2=4))
    keys = [
        (line.kind, line.metrics[:1], line.breakdown and line.breakdown.expr) for line in menu.lines
    ]
    first, second = (PROFILE.roles[f"dimension_{i}"].expr for i in (1, 2))
    picked = [
        keys.index(k)
        for k in [
            ("total", ("total_1",), None),
            ("ranking", ("total_1",), first),
            ("share", ("total_1",), second),
            ("detail", ("total_1",), second),
        ]
    ]
    profile = menu.applied(PATTERN, PROFILE, picked)
    named = profile.called(" Satış ")
    assert named.plan_name == "Satış" and named.definition == profile.definition
    assert read_profile(write_profile(named)) == named

    titles = {n: r.title for n, r in profile.roles.items()}
    pattern = planned(PATTERN, profile.plan, titles)
    assert pattern.ref == PATTERN.ref and pattern.roles == PATTERN.roles
    # Forty names are a table's, four a pie's; the totals come first.
    assert sorted(c.type for c in pattern.charts.values()) == [
        "big_number",
        "pie",
        "table",
        "table",
    ]
    assert pattern.layout[0] == ("total_total_1",)
    assert not profile.drawn(pattern).dropped


def test_last_month_is_held_against_a_year_before_where_the_rows_reach_it() -> None:
    # Asked on 2026-12-21: last month is November.
    assert _compared((dt.date(2025, 11, 3), dt.date(2026, 11, 28))) == "year"
    assert _compared((dt.date(2025, 11, 20), dt.date(2026, 12, 20))) == "month"
    assert _compared((dt.date(2026, 10, 20), dt.date(2026, 12, 20))) is None
    # The rows stop half way through last month: it is not whole.
    assert _compared((dt.date(2024, 1, 1), dt.date(2026, 11, 15))) is None


async def test_a_comparison_is_offered_kept_and_drawn_or_said_not_to_be() -> None:
    menu = await the_menu(Rows(dt.date(2024, 1, 1), dt.date(2026, 12, 20)))
    lines = [i for i, line in enumerate(menu.lines) if line.kind == "change"]
    labels = [menu.question.choices[i].label for i in lines]
    assert all(", last month against the same month a year before" in label for label in labels)
    # An average by a breakdown is not: what moved it is not a difference in amount.
    assert not any("Average" in x and " by " in x for x in labels)
    whole = next(i for i in lines if menu.lines[i].breakdown is None)
    split = next(i for i in lines if menu.lines[i].breakdown is not None)
    profile = menu.applied(PATTERN, PROFILE, [whole, split])
    assert read_profile(write_profile(profile)) == profile
    titles = {n: r.title for n, r in profile.roles.items()}
    drawn = profile.drawn(planned(PATTERN, profile.plan, titles))
    assert drawn.charts == ("change_total_1_year", "change_total_1_dimension_1_year")
    assert not drawn.dropped

    # On a database whose rows stop earlier the chart goes, and it is said.
    old = Rows(dt.date(2024, 1, 1), dt.date(2026, 6, 1))
    held, dropped = await borne_out(SqlglotDatasetCompiler(), old, profile)
    assert held.plan is None and dropped == drawn.charts
    without = await the_menu(old)
    assert not any(line.kind == "change" for line in without.lines)
    assert any(n.startswith("No month is compared") for n in without.question.notes)


async def test_a_filter_is_no_chart_and_binds_its_breakdown() -> None:
    menu = await the_menu(Rows(*YEARS))
    where = {
        (ln.kind, ln.metrics[:1], ln.breakdown and ln.breakdown.expr): i
        for i, ln in enumerate(menu.lines)
    }
    first = PROFILE.roles["dimension_1"].expr
    total, ranking, narrows = (
        where[key]
        for key in [
            ("total", ("total_1",), None),
            ("ranking", ("total_1",), first),
            ("filter", (), first),
        ]
    )
    assert not menu.question.choices[narrows].chart
    assert menu.problem([narrows]) == "Pick at least one."
    profile = menu.applied(PATTERN, PROFILE, [total, narrows])
    assert profile.plan is not None and [n.kind for n in profile.plan.needs] == ["total"]
    assert [r.expr for n, r in profile.roles.items() if n.startswith("dimension_")] == [first]
    titles = {n: r.title for n, r in profile.roles.items()}
    drawn = profile.drawn(planned(PATTERN, profile.plan, titles))
    assert "dimension_1" in drawn.filters
    # Beside a chart of the same breakdown, and beside what came ticked, it adds nothing.
    assert menu.applied(PATTERN, PROFILE, [ranking, narrows]) == menu.applied(
        PATTERN, PROFILE, [ranking]
    )
    assert menu.applied(PATTERN, PROFILE, [*menu.question.assumed, narrows]) == PROFILE


async def test_a_database_that_does_not_bear_a_line_out_loses_it_and_it_is_said() -> None:
    needs = (
        Need(kind="total", metrics=("total_1",)),
        Need(kind="trend", metrics=("total_1",), grain="year"),
        Need(kind="share", metrics=("total_1",), by="dimension_1"),
    )
    profile: Profile = PROFILE.model_copy(update={"plan": Plan(name="x", needs=needs)})
    compiler = SqlglotDatasetCompiler()
    held, dropped = await borne_out(compiler, Rows(*YEARS), profile)
    assert held.plan == profile.plan and dropped == ()
    held, dropped = await borne_out(compiler, Rows("2026-01-01", "2026-02-01", 7), profile)
    assert held.plan == Plan(name="x", needs=needs[:1])
    assert dropped == ("trend_total_1_year", "share_total_1_dimension_1")
    assert await borne_out(compiler, Refuses(), profile) == (profile, ())


@pytest.mark.parametrize(
    "need",
    [
        {"kind": "trend", "metrics": ["total_1"]},
        {"kind": "total", "metrics": ["total_1"], "by": "dimension_1"},
        {"kind": "share", "metrics": ["total_1", "total_2"], "by": "dimension_1"},
        {"kind": "ranking", "metrics": ["total_1"]},
        {"kind": "change", "metrics": ["total_1"]},
        {"kind": "total", "metrics": ["total_1"], "against": "year"},
    ],
)
def test_a_need_has_the_shape_of_its_kind(need: dict[str, Any]) -> None:
    with pytest.raises((PatternError, ValueError)):
        Need.model_validate(need)


def test_a_plan_names_what_the_pattern_has_and_a_plain_name() -> None:
    wrong = Plan(needs=(Need(kind="total", metrics=("profit",)),))
    with pytest.raises(PatternError, match="profit"):
        planned(PATTERN, wrong, {})
    with pytest.raises(ValueError, match="'#'"):
        PROFILE.called("x#trial")
    assert PROFILE.called("") == PROFILE
