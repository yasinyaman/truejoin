"""What a person wrote goes to a model with names only, and comes back as ticks and open parts."""

from __future__ import annotations

import json

import pytest

from tests.dashboards.test_choosing import Canned
from truejoin.application.dashboards import matching
from truejoin.application.dashboards.matching import MatchError, match, prompt_for, told_of
from truejoin.domain.dashboards.questions import Choice, Question, Unanswered
from truejoin.domain.dashboards.table_profile import ColumnProfile, TableProfile

MENU = Question(
    about="menu",
    ask="What should the dashboard answer?",
    choices=(
        Choice(label="Amount, in total", group="Totals"),
        Choice(label="Amount per month", group="Over time"),
        Choice(label="Amount by City", group="By City: c.name (81 values)", of="c.name"),
    ),
    several=True,
    told="The dashboard reads these tables:\n- sale: id, amount",
)


def said(*parts: dict) -> str:
    return json.dumps({"parts": list(parts)})


async def test_each_wish_is_ticked_or_open_with_a_reason() -> None:
    model = Canned(
        said(
            {"part": "aylık ciro", "lines": [2, 99, True, "1"], "why": "calculation"},
            {"part": "aktif  müşteri", "lines": [], "define": "Kim aktif sayılır?"},
            {"part": "kâr", "lines": [], "why": "not_in_database", "define": "x"},
            {"part": "tahmin", "lines": [0], "why": "because"},
        )
    )
    found = await match(model, MENU, "aylık ciro, aktif müşteri, kâr, tahmin")
    assert found.picked == (1,)  # off the menu, or not a number: dropped
    assert found.unanswered == (
        Unanswered("aktif müşteri", define="Kim aktif sayılır?"),
        Unanswered("kâr", why="not_in_database"),
        Unanswered("tahmin", why="calculation"),
    )
    asked = model.asked[0]
    assert "3. Amount by City" in asked["prompt"] and asked["temperature"] == 0.0
    assert asked["prompt"].endswith("The request:\naylık ciro, aktif müşteri, kâr, tahmin")


@pytest.mark.parametrize("answer", ["", "sorry", "{}", '{"parts": []}', '{"parts": [1]}', "{oops}"])
async def test_an_answer_that_cannot_be_read_ticks_nothing(answer: str) -> None:
    with pytest.raises(MatchError, match="could not be read"):
        await match(Canned(answer), MENU, "ciro")


async def test_a_model_that_fails_is_named_by_its_kind_alone(monkeypatch) -> None:
    class Broken(Canned):
        async def generate(self, *args, **kwargs) -> str:
            raise RuntimeError("401 at http://10.0.0.7 with key sk-secret")

    with pytest.raises(MatchError) as failed:
        await match(Broken(), MENU, "ciro")
    assert str(failed.value) == "The model did not answer (RuntimeError)."

    class Slow(Canned):
        async def generate(self, *args, **kwargs) -> str:
            import asyncio

            await asyncio.sleep(5)
            return ""

    monkeypatch.setattr(matching, "MATCH_SECONDS", 0.01)
    with pytest.raises(MatchError, match="TimeoutError"):
        await match(Slow(), MENU, "ciro")
    model = Canned(said({"part": "ciro", "lines": [1]}), refuse_json=True)
    assert (await match(model, MENU, "ciro")).picked == (0,)  # asked again without JSON mode


def test_no_value_read_from_a_row_is_told() -> None:
    from tests.dashboards.support import load_world

    profile = load_world("odoo").profile
    assert any("'" in f.expr for f in profile.filters)
    tables = {
        name: TableProfile(
            table=name, rows_estimate=1, rows_read=1, sampled=False, primary_key=("id",),
            columns=(ColumnProfile(name="state", kind="text", db_type="text"),),
        )
        for name in (profile.fact.table, "stock_move")
    }  # fmt: skip
    told = told_of(tables, profile, ())
    assert "'" not in told and "state" in told and "Other tables: stock_move" in told
    assert matching._without_values("a.t1 IN ('O''Neil', 'x') AND b = 12.5") == (
        "a.t1 IN (?, ?) AND b = ?"
    )
    assert "Shares are offered" not in prompt_for(MENU, "x")
