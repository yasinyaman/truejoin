"""A read by one statement: the answer it had by a statement a figure, and that one again
where the one statement comes to nothing.

What the statement says is held in ``adapters/test_whole_read.py``; here it is the service and
the route over it, made to read each way.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.support import EVER, Served, check_served, load_world, moments_of
from tests.flows.test_masking import L_MONEY, Installation, get
from tests.flows.test_routes import JUNE, Site
from truejoin.adapters.outbound import sqlglot_flow
from truejoin.domain.flows.flow import Flow

METRICS = "/flows/supply-chain/metrics"
SUPPLY = load_world("tedarik").flow
#: How many figures the supply flow has: each a statement where they are asked apart.
FIGURES = 8
SAID = "did not give a whole read in one statement"


def is_whole(statement: str) -> bool:
    return "AS `figure`" in statement or 'AS "figure"' in statement


def figures_asked(served: Served, since: int = 0) -> list[bool]:
    """Of each statement of figures asked since: whether it was the one of a whole read."""
    return [is_whole(sql) for sql in served.database.asked[since:] if "tj_" in sql]


@pytest.fixture
def read_by(monkeypatch: pytest.MonkeyPatch) -> Callable[[Served, bool], None]:
    """Make every engine be asked for a whole read, or none, whatever was compiled before."""

    def way(served: Served, whole: bool) -> None:
        every = frozenset({"postgres", "mysql", "tsql", "oracle"})
        monkeypatch.setattr(sqlglot_flow, "READS_WHOLE", every if whole else frozenset())
        served.flows.statements.keep_only([])

    return way


# -- the same answer -------------------------------------------------------------------


@pytest.mark.parametrize("name", PLACES)
@pytest.mark.parametrize("least", [1, 3])
def test_the_answer_is_the_same_either_way(tmp_path: Path, read_by, name, least) -> None:
    site = Site(tmp_path, name, least=least)
    world = load_world(name)
    flows: list[Flow] = [gathered(world.flow, PLACES[name]), *world.flows.values()]
    asyncio.run(site.served.flows.certify(flows[0], name, by="ayse"))
    answers: list[list[Any]] = []
    for whole in (True, False):
        read_by(site.served, whole)
        asked = len(site.served.database.asked)
        said = [
            site.get(f"/flows/{flow.name}/metrics", by=by, **window)
            for flow in flows[1:]
            for by in ("stage", "place")
            for window in (EVER, *world.expected["windows"].values())
        ]
        assert {one.status_code for one in said} == {200}
        assert set(figures_asked(site.served, asked)) == {whole}
        answers.append([one.text for one in said])
    assert answers[0] == answers[1]
    # And what is told of a read is, but for its moment and its number.
    events = [
        {k: v for k, v in event.items() if k not in ("at", "timestamp", "ts", "request_id")}
        for event in site.served.events()
    ]
    half = len(events) // 2
    assert half == len(answers[0]) and events[:half] == events[half:]


@pytest.mark.parametrize("whole", [True, False])
@pytest.mark.parametrize(("name", "held"), [("tedarik", 24), ("musteri", 27)])
async def test_every_figure_by_hand_comes_out_of_the_service_either_way(
    tmp_path: Path, read_by, name, held, whole
) -> None:
    served = Served(tmp_path, name, least=1)
    read_by(served, whole)
    assert len(await check_served(served.world, served.flows, name)) == held


def test_a_read_is_one_statement_on_postgresql_and_one_a_figure_elsewhere(tmp_path: Path) -> None:
    site = Site(tmp_path, "tedarik", "musteri")
    asked = len(site.served.database.asked)
    assert site.get(METRICS, database="tedarik").status_code == 200
    assert figures_asked(site.served, asked) == [True]
    other = site.served.factory.databases["musteri"]
    asked = len(other.asked)
    answer = site.get("/flows/lead-to-payment/metrics", database="musteri")
    assert answer.status_code == 200
    apart = [is_whole(sql) for sql in other.asked[asked:] if "tj_" in sql]
    assert apart == [False] * 11


# -- when it comes to nothing ----------------------------------------------------------


async def broken(statement: str) -> None:
    if is_whole(statement):
        raise RuntimeError(f"{statement}: the row 4711 is broken")


async def silent(statement: str) -> None:
    if is_whole(statement):
        await asyncio.Event().wait()


def without_counted(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for row in rows if row.get("figure") != "counted"]


def of_nobody(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**row, "figure": "4711"} if "figure" in row else row for row in rows]


FAILS = {
    "RuntimeError": ("before", broken),
    "TimeoutError": ("before", silent),
    "ValueError": ("hands_back", without_counted),
    "KeyError": ("hands_back", of_nobody),
}


@pytest.mark.parametrize("kind", FAILS)
def test_the_figures_are_asked_one_by_one_and_that_is_recorded(
    tmp_path: Path, read_by, caplog, kind
) -> None:
    site = Site(tmp_path, least=3)
    read_by(site.served, False)
    apart = site.get(METRICS)
    read_by(site.served, True)
    if kind == "TimeoutError":
        object.__setattr__(site.served.flows, "query_seconds", 2)
    where, fails = FAILS[kind]
    setattr(site.served.factory, where, fails)
    asked = len(site.served.database.asked)
    with caplog.at_level(logging.WARNING):
        said = site.get(METRICS)
    assert said.status_code == 200 and said.text == apart.text
    # The one statement once, where it got as far as the source, and then each figure once.
    ways = figures_asked(site.served, asked)
    assert ways == [True] * (where == "hands_back") + [False] * FIGURES
    (told,) = [record.getMessage() for record in caplog.records if SAID in record.getMessage()]
    assert "tedarik" in told and f"({kind})" in told
    assert not [never for never in ("SELECT", "tj_", "4711", "purchase_order") if never in told]
    trail = json.dumps(site.served.events())
    assert not [never for never in ("SELECT", "tj_", "4711", kind, SAID) if never in trail]
    # The read is the one event it was, and says nothing of the way.
    one, other = site.served.events()
    assert one.keys() == other.keys() and one["row_count"] == other["row_count"]
    assert site.served.factory.open == 0


def test_a_source_that_answers_neither_is_told_as_it_was(tmp_path: Path, read_by, caplog) -> None:
    site = Site(tmp_path)

    async def down(statement: str) -> None:
        raise ConnectionError(f"{statement}: the row 4711")

    site.served.factory.before = down
    told = []
    for whole in (False, True):
        read_by(site.served, whole)
        told.append(site.get(METRICS))
    assert [one.status_code for one in told] == [502, 502]
    assert told[0].text == told[1].text and "(ConnectionError)" in told[0].text
    assert "4711" not in caplog.text and "SELECT" not in caplog.text


async def test_it_is_one_read_whichever_way_it_goes(tmp_path: Path) -> None:
    # The two places are held while a read falls back, and given back after.
    served = Served(tmp_path, "tedarik")
    await served.flows.certify(SUPPLY, "tedarik", by="ayse")
    june, seen = moments_of(JUNE), []

    async def looked_at(statement: str) -> None:
        seen.append(served.flows.slots._value)
        await broken(statement)

    served.factory.before = looked_at
    await served.flows.read("supply-chain", "tedarik", june["from"], june["to"])
    assert seen == [1] * (1 + FIGURES) and served.flows.slots._value == 2


async def test_a_caller_who_goes_away_is_not_read_for_again(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    await served.flows.certify(SUPPLY, "tedarik", by="ayse")
    june, reached, seen = moments_of(JUNE), asyncio.Event(), []

    async def held(statement: str) -> None:
        seen.append(is_whole(statement))
        reached.set()
        await asyncio.Event().wait()

    served.factory.before = held
    reading = asyncio.create_task(
        served.flows.read("supply-chain", "tedarik", june["from"], june["to"])
    )
    await reached.wait()
    reading.cancel()
    with pytest.raises(asyncio.CancelledError):
        await reading
    assert seen == [True] and served.factory.open == 0 and served.flows.slots._value == 2


async def test_the_one_statement_is_written_once_and_kept(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    flow = gathered(SUPPLY, PLACES["tedarik"])
    fine = await served.flows.statements.of(flow)
    placed = await served.flows.statements.of(flow, "place")
    assert (await served.flows.statements.of(flow)).whole is fine.whole is not None
    assert (await served.flows.statements.of(flow, "place")).whole is placed.whole != fine.whole


# -- who may read ----------------------------------------------------------------------


@pytest.mark.parametrize("whole", [True, False])
def test_row_rules_and_masks_refuse_either_way_and_ask_nothing(
    tmp_path: Path, read_by, whole
) -> None:
    site = Site(tmp_path / "ruled")
    read_by(site.served, whole)
    asked = len(site.served.database.asked)
    refused = site.get(METRICS, key="k-ruled")
    assert refused.status_code == 403 and "row rules" in refused.json()["detail"]
    assert len(site.served.database.asked) == asked

    here = Installation(tmp_path / "masked", L_MONEY)
    read_by(here.served, whole)
    with here.running() as client:
        asked = len(here.served.database.asked)
        assert get(client, "okur", "/supply-chain/metrics").status_code == 403
        assert len(here.served.database.asked) == asked
        assert get(client, "finans", "/supply-chain/metrics").status_code == 200
    assert figures_asked(here.served, asked) == ([True] if whole else [False] * FIGURES)
