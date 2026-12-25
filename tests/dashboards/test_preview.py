"""The preview: what the dashboard will show, with the source's own figures."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal
from typing import Any

import pytest
import sqlglot

from tests.dashboards.support import DuckDbSpeaking, World, load_world
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.dashboards.profile_files import read_profile, write_profile
from truejoin.adapters.outbound.sqlglot_dataset import SqlglotDatasetCompiler
from truejoin.adapters.outbound.superset.bundle import SupersetWriter
from truejoin.application.dashboards import preview as module
from truejoin.application.dashboards.preview import _PERIOD, Preview, preview
from truejoin.application.dashboards.service import Dashboards
from truejoin.domain.dashboards.checks import CheckReport, CheckResult
from truejoin.domain.dashboards.plan import Need, Plan

pytestmark = pytest.mark.asyncio

IN_LIRA = CheckReport((CheckResult("unit_mixed", "pass", "", {"unit": "TRY"}, "measure_1"),))
NEEDS = (
    Need(kind="total", metrics=("total_1",)),
    Need(kind="total", metrics=("documents",)),
    Need(kind="total", metrics=("per_document",)),
    *(
        Need(kind="trend", metrics=("total_1",), grain=g)
        for g in ("week", "month", "quarter", "year")
    ),
    Need(kind="ranking", metrics=("total_1",), by="dimension_1"),
    Need(kind="share", metrics=("total_1",), by="dimension_1"),
    Need(kind="detail", metrics=("total_1", "documents"), by="dimension_2"),
)


async def shown(world: World, source: Any, **changes: Any) -> Preview:
    dashboards = Dashboards(
        compiler=SqlglotDatasetCompiler(),
        writer=SupersetWriter(),
        patterns=builtin_patterns(),
        read_profile=read_profile,
        write_profile=write_profile,
    )
    profile = world.profile.model_copy(update={"plan": Plan(needs=NEEDS), **changes})
    return await preview(dashboards, source, profile, IN_LIRA, "en")


@pytest.mark.parametrize("name", ["odoo", "erpnext"])
async def test_every_chart_has_the_figures_of_the_rows(name: str) -> None:
    world = load_world(name)
    database = DuckDbSpeaking.holding(world)
    found = await shown(world, database)
    charts = {c.name: c for row in found.rows for c in row}
    assert set(charts) == {need.chart_name for need in NEEDS}

    # Worked out here from the rows themselves, not by the same SQL.
    sql = SqlglotDatasetCompiler().compile(world.profile).sql
    rows = [
        {k.lower(): v for k, v in r.items()}
        for r in await database.execute_query(f"SELECT * FROM ({sql}) q")
    ]
    amount = sum(Decimal(str(r["measure_1"])) for r in rows)
    documents = len({r["document_id"] for r in rows})

    def one(chart: str) -> Decimal:
        ((of, (value,)),) = charts[chart].points
        assert of is None
        return Decimal(str(value))

    assert one("total_total_1") == amount and one("total_documents") == documents
    assert float(one("total_per_document")) == pytest.approx(float(amount / documents))
    assert [f.currency for f in charts["total_total_1"].figures] == ["TRY"]
    assert [f.currency for f in charts["total_documents"].figures] == [""]

    for grain, start in {
        "week": lambda d: d - dt.timedelta(days=d.weekday()),
        "month": lambda d: d.replace(day=1),
        "quarter": lambda d: d.replace(month=(d.month - 1) // 3 * 3 + 1, day=1),
        "year": lambda d: d.replace(month=1, day=1),
    }.items():
        wanted: dict[str, Decimal] = defaultdict(Decimal)
        for r in rows:
            day = dt.date.fromisoformat(str(r["date"])[:10])
            wanted[start(day).isoformat()] += Decimal(str(r["measure_1"]))
        points = charts[f"trend_total_1_{grain}"].points
        assert {str(of)[:10]: Decimal(str(v)) for of, (v,) in points} == wanted
        assert [str(of) for of, _ in points] == sorted(str(of) for of, _ in points)

    split: dict[Any, Decimal] = defaultdict(Decimal)
    for r in rows:
        split[r["dimension_1"]] += Decimal(str(r["measure_1"]))
    ranked = charts["ranking_total_1_dimension_1"]
    assert {of: Decimal(str(v)) for of, (v,) in ranked.points} == split and not ranked.more
    values = [v for _, (v,) in ranked.points]
    assert values == sorted(values, reverse=True)
    assert charts["share_total_1_dimension_1"].points == ranked.points
    assert len(charts["detail_all_dimension_2"].points[0][1]) == 2


async def test_a_long_breakdown_is_cut_and_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "PREVIEW_ROWS", 1)
    world = load_world("odoo")
    found = await shown(world, DuckDbSpeaking.holding(world))
    charts = {c.name: c for row in found.rows for c in row}
    ranked = charts["ranking_total_1_dimension_1"]
    assert len(ranked.points) == 1 and ranked.more
    assert not charts["share_total_1_dimension_1"].more  # a share shows every part


async def test_a_chart_the_source_does_not_answer_holds_nobody_up() -> None:
    world = load_world("odoo")
    database = DuckDbSpeaking.holding(world)

    class Refusing:
        async def execute_query(self, sql: str) -> Any:
            if "DATE_TRUNC('week'" in sql:
                raise RuntimeError("canceling statement due to statement timeout")
            return await database.execute_query(sql)

    found = await shown(world, Refusing())
    unread = [c.name for row in found.rows for c in row if not c.read]
    assert unread == ["trend_total_1_week"]


@pytest.mark.parametrize("dialect", sorted(_PERIOD))
async def test_a_period_is_an_expression_of_its_dialect(dialect: str) -> None:
    for text in _PERIOD[dialect].values():
        sqlglot.parse_one(f"SELECT {text.format('d')} FROM t", read=dialect)
        assert ":" not in text and "%" not in text  # what a driver would take for a parameter


async def test_a_comparison_shows_both_months_and_what_moved_most_first() -> None:
    """The answers of a source, by what is asked: the months themselves are the bundle's test."""
    asked: list[str] = []

    class Answers:
        async def execute_query(self, sql: str) -> Any:
            asked.append(sql)
            of = {} if "GROUP BY" not in sql else {"TJ_BY": "Ankara"}
            return [{**of, **{f"TJ_M{i}": n for i, n in enumerate((5, 5, 3, 2, 9, 9, 9, 9))}}]

    needs = (
        Need(kind="change", metrics=("total_1",), against="month"),
        Need(kind="change", metrics=("total_1",), by="dimension_1", against="month"),
    )
    found = await shown(load_world("odoo"), Answers(), plan=Plan(needs=needs))
    (card,), (table,) = found.rows
    assert card.type == table.type == "change"
    assert card.points[0][0] is None and len(card.points[0][1]) == 3
    assert [f.title.partition(", ")[2] for f in card.figures] == [
        "last month", "the month before", "difference",
    ]  # fmt: skip
    assert [f.currency for f in card.figures] == ["TRY"] * 3
    assert table.points == (("Ankara", (5, 5, 3)),)
    assert "ORDER BY COALESCE(ABS(" in asked[-1]
