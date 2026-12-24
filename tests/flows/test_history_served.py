"""A flow's history served: each moment what a read of its window gives, and what is refused.

What the one statement says is held in ``adapters/test_history.py``. Who may read is asked of
this route with the others, in ``test_routes.py`` and ``test_masking.py``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from dataclasses import replace
from datetime import datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.support import Served, load_world, moments_of, weekly
from tests.flows.test_places_served import GATHERED, ORDER, certify, placed_site
from tests.flows.test_routes import JUNE, Site
from tests.flows.test_service import Counting
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.application.flows.service import (
    MOST_DAYS_APART,
    MOST_MOMENTS,
    READS_AT_ONCE,
    FlowBusyError,
    FlowMisfitError,
    FlowSourceError,
    FlowWindowError,
)
from truejoin.application.flows.statements import Statements
from truejoin.domain.flows.figures import Given
from truejoin.ports.flow_sql import FlowSqlError

HISTORY, METRICS = "/flows/supply-chain/history", "/flows/supply-chain/metrics"
SUPPLY = load_world("tedarik")
END = moments_of(JUNE)["to"]


def of_figures(served: Served, since: int) -> list[str]:
    return [sql for sql in served.database.asked[since:] if "tj_" in sql]


# -- the figures -----------------------------------------------------------------------


@pytest.mark.parametrize(("name", "count"), [("tedarik", 8), ("musteri", 3)])
@pytest.mark.parametrize("least", [1, 3])
async def test_each_moment_is_what_a_read_of_its_window_gives(
    tmp_path: Path, name, count, least
) -> None:
    served = Served(tmp_path, name, least=least)
    flow = gathered(served.world.flow, PLACES[name])
    await served.flows.certify(flow, name, by="ayse")
    end = moments_of(served.world.expected["moments"])["as_of"]
    held_back = 0
    for by in ("stage", "place"):
        past = await served.flows.history(flow.name, name, end, count=count, by=by)
        assert (past.by, past.least, past.stored.flow.digest) == (by, least, flow.digest)
        assert [(one.start, one.end) for one in past.moments] == weekly(end, count)
        for one in past.moments:
            read = await served.flows.read(flow.name, name, one.start, one.end, by=by)
            figures = read.figures
            assert one.counted == figures.counted
            # In the definition's order, those with nothing in them too.
            assert list(one.stock.items()) == list(figures.stock.items())
            assert list(one.inflow.items()) == list(figures.inflow.items())
            assert list(one.stock) == list(flow.stands_in(by))
            given = [one.counted, *one.stock.values(), *one.inflow.values()]
            assert one.count == len(given)
            held_back += sum(figure.below == least for figure in given)
        assert past.count == count * (1 + 2 * len(flow.stands_in(by)))
    assert (held_back > 0) == (least > 1)


def test_the_answer_has_the_shapes_of_the_figures_of_a_window(tmp_path: Path) -> None:
    site = placed_site(tmp_path, least=3)
    for by in ("stage", "place"):
        said = site.get(HISTORY, by=by, every="30", count="2")
        assert said.status_code == 200, said.text
        past = said.json()
        assert list(past) == ["database", "name", "digest", "by", "every", "least", "moments"]
        assert (past["by"], past["every"]) == (by, 30)
        older, newer = past["moments"]
        assert older["to"] == newer["from"] and newer["to"] == JUNE["to"].replace(" ", "T")
        for moment in (older, newer):
            window = {"from": moment["from"], "to": moment["to"]}
            read = site.get(METRICS, by=by, **window).json()
            assert list(moment) == ["from", "to", "counted", "stock", "inflow"]
            assert json.dumps(moment) == json.dumps({key: read[key] for key in moment})
            assert {key: read[key] for key in ("database", "name", "digest", "least")} == {
                key: past[key] for key in ("database", "name", "digest", "least")
            }
    assert list(newer["stock"]) == ORDER
    assert newer["stock"]["customer"] == {"value": 4}
    assert newer["stock"]["vendor"] == {"value": 3}


def test_a_small_group_is_judged_at_each_moment_by_itself(tmp_path: Path) -> None:
    # expected.yaml: delivered holds 0, 1 and 4 at the three moments; nobody is not a group.
    site = Site(tmp_path, least=3)
    hidden = {"value": None, "below": 3}
    may = SUPPLY.expected["windows"]["may"]
    said = [
        site.get(HISTORY, to=to, count="1").json()["moments"][0]
        for to in (may["from"], may["to"], JUNE["to"])
    ]
    assert [one["stock"]["delivered"] for one in said] == [{"value": 0}, hidden, {"value": 4}]
    assert [one["counted"] for one in said] == [{"value": 3}, {"value": 9}, {"value": 11}]


def test_eight_weeks_up_to_now_when_nothing_is_said(tmp_path: Path) -> None:
    site = Site(tmp_path, least=1)
    object.__setattr__(site.served.flows, "clock", lambda: END)
    said = site.client.get(HISTORY, headers={"X-API-Key": "k-reader"})
    assert said.status_code == 200 and said.json() == site.get(HISTORY).json()
    assert said.json() == site.get(HISTORY, every="7", count="8").json()
    assert len(said.json()["moments"]) == 8


def test_as_many_moments_as_may_be_and_as_far_apart(tmp_path: Path) -> None:
    site = Site(tmp_path, least=1)
    said = site.get(HISTORY, count=str(MOST_MOMENTS), every=str(MOST_DAYS_APART)).json()
    first = END - timedelta(days=MOST_MOMENTS * MOST_DAYS_APART)
    assert len(said["moments"]) == 53 and said["moments"][0]["from"] == first.isoformat()
    assert said["moments"][0]["counted"] == {"value": 0}
    assert set(map(str, said["moments"][0]["stock"].values())) == {"{'value': 0}"}
    assert said["moments"][-1]["counted"] == {"value": 11}


# -- by months -------------------------------------------------------------------------


@pytest.mark.parametrize("by", ["stage", "place"])
async def test_each_month_is_what_a_read_of_its_window_gives(tmp_path: Path, by) -> None:
    served = Served(tmp_path, "musteri", least=1)
    flow = gathered(served.world.flow, PLACES["musteri"])
    await served.flows.certify(flow, "musteri", by="ayse")
    past = await served.flows.history(
        flow.name, "musteri", datetime(2026, 7, 1), every=1, count=3, unit="months", by=by
    )
    firsts = [datetime(2026, month, 1) for month in (4, 5, 6, 7)]
    assert [(one.start, one.end) for one in past.moments] == list(pairwise(firsts))
    for one in past.moments:
        figures = (await served.flows.read(flow.name, "musteri", one.start, one.end, by=by)).figures
        assert (one.counted, one.stock, one.inflow) == (
            figures.counted, figures.stock, figures.inflow,
        )  # fmt: skip


def test_the_route_gives_months_and_the_answer_is_of_the_same_shape(tmp_path: Path) -> None:
    site = Site(tmp_path, least=1)
    said = site.get(HISTORY, unit="months", every="1", count="2")
    assert said.status_code == 200, said.text
    past = said.json()
    assert list(past) == list(site.get(HISTORY).json()) and past["every"] == 1
    assert [(one["from"], one["to"]) for one in past["moments"]] == [
        ("2026-04-30T21:00:00", "2026-05-30T21:00:00"),
        ("2026-05-30T21:00:00", "2026-06-30T21:00:00"),
    ]
    for one in past["moments"]:
        read = site.get(METRICS, **{"from": one["from"], "to": one["to"]}).json()
        assert one == {key: read[key] for key in one}
    # A month apart where nothing is said, as it is a week of days.
    assert site.get(HISTORY, unit="months", count="2").json() == past


def test_days_are_what_they_were_said_or_not(tmp_path: Path) -> None:
    site = Site(tmp_path, least=1)
    for asked in ({}, {"every": "7", "count": "8"}, {"every": "30", "count": "2"}):
        assert site.get(HISTORY, unit="days", **asked).text == site.get(HISTORY, **asked).text


# -- what is refused -------------------------------------------------------------------


def test_what_cannot_be_asked_is_refused_and_leaves_no_event(tmp_path: Path) -> None:
    site = Site(tmp_path)
    asked = len(site.served.database.asked)
    for wrong in (
        {"every": "0"}, {"every": "93"}, {"every": "1.5"}, {"every": "-7"}, {"every": "week"},
        {"count": "0"}, {"count": "54"}, {"count": "2.5"}, {"count": ""}, {"by": "table"},
        {"to": "yesterday"}, {"to": "2026-06-30T21:00:00+03:00"}, {"to": "0001-02-01"},
        {"unit": "weeks"}, {"unit": ""}, {"unit": "months", "every": "0"},
        {"unit": "months", "every": "4"}, {"unit": "months", "to": "0001-02-01"},
    ):  # fmt: skip
        assert site.get(HISTORY, **wrong).status_code == 422, wrong
    assert site.get("/flows/nope/history").status_code == 404
    assert site.get(HISTORY, database="nope").status_code == 404
    assert len(site.served.database.asked) == asked and site.served.events() == []


async def test_the_service_refuses_them_too(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served)
    for wrong in ({"every": 0}, {"every": 93}, {"count": 0}, {"count": 54}):
        with pytest.raises(FlowWindowError, match="1 to 53 moments, 1 to 92 days"):
            await served.flows.history("supply-chain", "tedarik", END, **wrong)
    for wrong in ({"every": 0}, {"every": 4}, {"every": 1, "count": 0}, {"every": 1, "count": 54}):
        with pytest.raises(FlowWindowError, match="1 to 53 moments, .* or 1 to 3 months apart"):
            await served.flows.history("supply-chain", "tedarik", END, unit="months", **wrong)
    with pytest.raises(FlowWindowError, match="days or months"):
        await served.flows.history("supply-chain", "tedarik", END, unit="weeks")


def test_a_flow_of_today_is_refused_with_its_reason(tmp_path: Path) -> None:
    site = Site(tmp_path)
    without = site.get("/flows/work-orders/metrics").json()["without"]
    asked, accounts = len(site.served.database.asked), len(site.served.factory.accounts)
    refused = site.get("/flows/work-orders/history")
    assert refused.status_code == 409
    assert refused.json()["detail"] == f"The flow 'work-orders' has no history: {without}"
    assert "only today's state" in without
    assert len(site.served.database.asked) == asked
    assert len(site.served.factory.accounts) == accounts


def test_a_schema_that_changed_is_told_before_any_figure_is_asked(tmp_path: Path) -> None:
    site = Site(tmp_path)
    site.served.factory.since["purchase_order", "amount_total"] = "VARCHAR"
    asked = len(site.served.database.asked)
    changed_since = site.get(HISTORY)
    assert changed_since.status_code == 409 and "certified again" in changed_since.json()["detail"]
    assert of_figures(site.served, asked) == []


# -- how it is asked -------------------------------------------------------------------


@pytest.mark.parametrize("name", ["tedarik", "musteri"])
async def test_it_is_one_statement_on_every_engine(tmp_path: Path, name) -> None:
    served = Served(tmp_path, name)
    flow = served.world.flow
    await served.flows.certify(flow, name, by="ayse")
    asked = len(served.database.asked)
    await served.flows.history(flow.name, name, END)
    (statement,) = of_figures(served, asked)
    assert statement == SqlglotFlowCompiler().history(flow, 8).query.sql


@pytest.mark.parametrize("kind", ["RuntimeError", "TimeoutError"])
def test_one_that_comes_to_nothing_is_told_and_asked_no_other_way(
    tmp_path: Path, caplog, kind
) -> None:
    site, tried = Site(tmp_path), []
    if kind == "TimeoutError":
        object.__setattr__(site.served.flows, "query_seconds", 1)

    async def fails(statement: str) -> None:
        if "tj_" in statement:
            tried.append(statement)
            if kind == "TimeoutError":
                await asyncio.Event().wait()
            raise RuntimeError(f"{statement}: the row 4711 is broken")

    site.served.factory.before = fails
    with caplog.at_level(logging.WARNING):
        down = site.get(HISTORY)
    assert down.status_code == 502 and len(tried) == 1
    assert down.json()["detail"] == f"The database 'tedarik' did not answer ({kind})"
    for never in ("SELECT", "tj_", "4711"):
        assert never not in caplog.text + down.text
    assert site.served.events() == [] and site.served.factory.open == 0
    assert site.served.flows.slots._value == READS_AT_ONCE


async def test_it_takes_the_place_of_a_read_and_gives_it_back(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served)
    go, asking = asyncio.Event(), 0

    async def hold(statement: str) -> None:
        nonlocal asking
        asking += 1
        await go.wait()

    served.factory.before = hold
    flows = replace(served.flows, wait_seconds=0.05)

    def past() -> Any:
        return flows.history("supply-chain", "tedarik", END)

    running = [asyncio.create_task(past()) for _ in range(READS_AT_ONCE)]
    while asking < READS_AT_ONCE:
        await asyncio.sleep(0.01)
    with pytest.raises(FlowBusyError):
        await flows.read("supply-chain", "tedarik", END - timedelta(days=7), END)
    with pytest.raises(FlowBusyError):
        await past()
    go.set()
    await asyncio.gather(*running)
    assert flows.slots._value == READS_AT_ONCE and served.factory.open == 0


class Past(Counting):
    """The compiler, counting the histories it is asked and from where."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[tuple[str, int, str]] = []

    def history(self, flow, count, by="stage"):
        self.asked.append((flow.digest, count, by))
        self.threads.add(threading.get_ident())
        return super().history(flow, count, by)


async def test_a_statement_is_written_once_for_its_view_and_number_and_off_the_loop(
    tmp_path: Path,
) -> None:
    served, compiler = Served(tmp_path, "tedarik"), Past()
    await certify(served)
    flows = replace(served.flows, compiler=compiler)

    async def ask(count: int, by: Any) -> None:
        await flows.history("supply-chain", "tedarik", END, count=count, by=by)

    await asyncio.gather(ask(8, "stage"), ask(8, "stage"))
    for asked in ((8, "place"), (3, "stage"), (8, "stage"), (8, "place")):
        await ask(*asked)
    digest = GATHERED.digest
    assert compiler.asked == [(digest, 8, "stage"), (digest, 8, "place"), (digest, 3, "stage")]
    assert threading.get_ident() not in compiler.threads


async def test_histories_of_many_lengths_leave_the_other_statements_kept() -> None:
    compiler = Past()
    statements, plain = Statements(compiler, most=2), SUPPLY.flow
    kept = await statements.of(plain)
    for count in (1, 2, 3):
        await statements.history(plain, count)
    assert await statements.of(plain) is kept and len(statements) == 3
    await statements.history(plain, 3, "place")  # it says no place: the one view it has
    await statements.history(plain, 1)  # the oldest had made room
    assert [count for _, count, _ in compiler.asked] == [1, 2, 3, 1]
    statements.keep_only([changed(plain, measures={})])
    assert len(statements) == 0


async def test_a_history_this_version_cannot_write_is_refused(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served)

    class Stricter(SqlglotFlowCompiler):
        def compile(self, flow, schema=None, by="stage"):
            raise FlowSqlError("amount_total: not something a flow may say")

    with pytest.raises(FlowMisfitError, match="this version") as said:
        await replace(served.flows, compiler=Stricter()).history("supply-chain", "tedarik", END)
    assert "amount_total" not in str(said.value)


async def test_a_row_of_no_moment_is_a_source_that_did_not_answer(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik")
    await certify(served)
    served.factory.hands_back = lambda rows: [
        {**row, "moment": 4711} if "moment" in row else row for row in rows
    ]
    with pytest.raises(FlowSourceError) as said:
        await served.flows.history("supply-chain", "tedarik", datetime(2026, 7, 1))
    assert "KeyError" in str(said.value) and "4711" not in str(said.value)


async def test_nothing_in_it_is_given_as_nothing(tmp_path: Path) -> None:
    served = Served(tmp_path, "tedarik", least=5)
    await certify(served)
    past = await served.flows.history("supply-chain", "tedarik", datetime(2020, 1, 1), count=1)
    (one,) = past.moments
    figures = [one.counted, *one.stock.values(), *one.inflow.values()]
    assert {(given.value, given.below) for given in figures} == {(0, None)}
    assert all(isinstance(given, Given) for given in figures)
