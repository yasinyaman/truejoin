"""The checker: what a source that fails is told as, and what stops a certification."""

from __future__ import annotations

import asyncio
from datetime import datetime
from decimal import Decimal
from typing import Any

import pytest

from tests.flows.adapters.test_sqlglot_flow import Asked, changed
from tests.flows.support import load_world, said_of
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.flows.checker import FlowChecker
from truejoin.domain.flows import checks
from truejoin.domain.flows.checks import CHECKS, CheckReport
from truejoin.domain.flows.flow import Flow
from truejoin.ports.flow_sql import FlowSqlError

NOW = datetime(2026, 6, 30, 21)
compiler = SqlglotFlowCheckCompiler()


class Failing:
    """A gateway that answers some questions otherwise: with an error, or with these rows."""

    def __init__(self, database: Any, sql: set[str], instead: Any) -> None:
        self._database, self._sql, self._instead = database, sql, instead
        self.asked: list[str] = []

    async def execute_query(self, query: str, params: Any = None) -> list[dict[str, Any]]:
        self.asked.append(query)
        if query not in self._sql:
            return await self._database.execute_query(query, params)
        if isinstance(self._instead, Exception):
            raise self._instead
        if self._instead == "slow":
            await asyncio.sleep(5)
        return self._instead


async def checked(flow: Flow, source: Any, timeout: float = 60.0) -> CheckReport:
    checker = FlowChecker(compiler, timeout_seconds=timeout)
    return await checker.check(flow, source, at=NOW, offset_minutes=180)


def numbered() -> tuple[Asked, Flow]:
    """The customer world, its invoice lines naming an order by a number beside its key.

    As it is written there is nothing to ask ``lines_name_one`` of, and here there is.
    """
    asked = Asked(
        "musteri",
        "ALTER TABLE `tabSales Order` ADD COLUMN nr VARCHAR(140)",
        "UPDATE `tabSales Order` SET nr = name",
    )
    named = {"sales_order": "nr"}
    return asked, changed(asked.world.flow, links__invoice_of_order__through__to=named)


def questions(flow: Flow, check: str) -> set[str]:
    return {
        query.sql for (name, _), query in compiler.compile(flow).queries.items() if name == check
    }


@pytest.mark.parametrize("check", CHECKS)
async def test_a_question_that_fails_is_reported_as_failed_and_is_no_pass(check) -> None:
    asked, flow = numbered()
    right = await checked(flow, asked.database)
    error = RuntimeError("relation \"tabLead\" holds 'Akin'")
    source = Failing(asked.database, questions(flow, check), error)
    found = await checked(flow, source)

    failed = [result for result in found.results if result.name == check]
    assert failed and all(r.outcome == "stop" for r in failed)
    assert all(r.detail == {"failed": "RuntimeError"} for r in failed)
    assert not any("Akin" in r.message for r in failed)  # an error may hold a value of theirs
    # It stops the certification, accepted by name or not, and stops no other check.
    assert checks.blocking(found) == checks.blocking(found, frozenset(CHECKS)) == tuple(failed)
    assert said_of(found) == said_of(right) | {check: "stop"}
    assert len(source.asked) == len(compiler.compile(flow).queries)


async def test_a_question_that_takes_too_long_is_reported_as_failed() -> None:
    asked = Asked("musteri")
    source = Failing(asked.database, questions(asked.world.flow, "units"), "slow")
    found = await checked(asked.world.flow, source, timeout=0.3)
    assert found.of("units").detail == {"failed": "TimeoutError"}
    assert found.of("has_objects").outcome == "pass"


@pytest.mark.parametrize("check", sorted(set(CHECKS) - {"order_holds", "small_groups"}))
@pytest.mark.parametrize("answer", [[], [{"name": "another"}]], ids=["no row", "another's row"])
async def test_an_answer_that_does_not_say_is_no_pass(check, answer) -> None:
    # The two left out answer with a row for each stage there is something to say of.
    asked, flow = numbered()
    source = Failing(asked.database, questions(flow, check), answer)
    found = await checked(flow, source)
    failed = [r for r in found.results if r.name == check]
    assert failed and all(r.outcome == "stop" for r in failed)


async def test_being_cancelled_is_not_a_failed_check() -> None:
    asked = Asked("musteri")
    source = Failing(asked.database, questions(asked.world.flow, "has_objects"), "slow")
    task = asyncio.create_task(checked(asked.world.flow, source))
    await asyncio.sleep(0.3)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_a_stop_blocks_until_it_is_accepted_by_name() -> None:
    change = "UPDATE purchase_order SET currency = 'USD' WHERE name = 'P010'"
    asked = Asked("tedarik", change)
    found = await checked(asked.world.flow, asked.database)
    assert [r.name for r in found.stops] == ["units"]
    assert checks.blocking(found) == found.stops
    assert checks.blocking(found, frozenset({"has_objects"})) == found.stops
    assert checks.blocking(found, frozenset({"units"})) == ()


async def test_a_check_that_was_not_made_blocks_until_it_is_asked_again_and_answers() -> None:
    asked = Asked("tedarik")
    flow, accepted = asked.world.flow, frozenset({"units"})
    down = Failing(asked.database, questions(flow, "units"), ConnectionError())
    assert [r.name for r in checks.blocking(await checked(flow, down), accepted)] == ["units"]
    # Nobody has to accept what passes once it is asked.
    assert checks.blocking(await checked(flow, asked.database)) == ()


def test_accepting_what_a_check_found_does_not_accept_what_it_could_not_ask() -> None:
    found = checks.units("amount", 2)
    not_asked = checks.failed("units", "billed", "TimeoutError")
    assert checks.blocking(CheckReport((found, not_asked))) == (found, not_asked)
    assert checks.blocking(CheckReport((found, not_asked)), frozenset({"units"})) == (not_asked,)


async def test_a_definition_that_cannot_be_written_is_refused_before_anything_is_asked() -> None:
    asked = Asked("tedarik")
    hostile = changed(asked.world.flow, objects__order__counts=[{"expr": "pg_sleep(9) = 1"}])
    source = Failing(asked.database, set(), [])
    with pytest.raises(FlowSqlError):
        await checked(hostile, source)
    assert source.asked == []


async def test_names_come_back_in_any_case_and_numbers_as_decimals() -> None:
    class Shouting:
        def __init__(self, database: Any) -> None:
            self._database = database

        async def execute_query(self, query: str, params: Any = None) -> list[dict[str, Any]]:
            return [
                {k.upper(): Decimal(v) if isinstance(v, int) else v for k, v in row.items()}
                for row in await self._database.execute_query(query, params)
            ]

    asked = Asked("musteri")
    flow = asked.world.flow
    assert await checked(flow, Shouting(asked.database)) == await checked(flow, asked.database)


# -- the grading -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("part", "said"), [(0, "pass"), (1, "info"), (19, "info"), (20, "warn"), (49, "warn")]
)
def test_a_fifth_is_worth_a_look(part, said) -> None:
    assert checks.order_holds("a", 100, part).outcome == said
    assert checks.undated("late.a", part, 100).outcome == said
    assert checks.clock_shift(part, 100, 60).outcome == said
    assert checks.nobodys("m", Decimal(part), Decimal(100)).outcome == said


def test_half_of_a_stages_dates_going_backwards_is_a_stop() -> None:
    assert checks.order_holds("a", 100, 50).outcome == "stop"
    assert checks.order_holds("a", 0, 0).outcome == "pass"
    assert checks.undated("late.a", 100, 100).outcome == "warn"


def test_several_at_once_is_said_before_none() -> None:
    assert checks.stages_cover(3, 1).outcome == "stop"
    assert checks.stages_cover(3, 0).outcome == "warn"


def test_a_line_that_names_more_than_one_record_is_a_stop() -> None:
    assert [checks.lines_name_one("a", "b", most).outcome for most in (0, 1, 2)] == [
        "pass", "pass", "stop",
    ]  # fmt: skip


def test_no_route_is_said_before_what_does_not_count() -> None:
    assert checks.routes_reach("a", 9, 1, 3).outcome == "warn"
    assert checks.routes_reach("a", 9, 0, 3).outcome == "info"


def test_what_a_condition_leaves_out_is_always_shown_and_an_unclaimed_row_when_there_is_one():
    assert checks.excluded("a", 0, "x = 1", 0, 9).outcome == "info"
    assert checks.excluded("a", 0, "x = 1", 9, 9).outcome == "info"
    assert checks.unclaimed("t", 0, 9).outcome == "pass"
    assert checks.unclaimed("t", 9, 9).outcome == "info"


def test_a_measures_route_is_told_from_the_others() -> None:
    walked = checks.walked(load_world("musteri").flow)
    # Every line of the customer world has a share, and an opportunity names its one lead
    # itself: told by what the route is, and whether it matters is told by whether it fans.
    assert walked["invoice_of_order", "invoice"] is False
    assert walked["opportunity_of_lead", "opportunity"] is True
    assert walked["payment_of_invoice", "payment"] is False
    supply = checks.walked(load_world("tedarik").flow)
    assert set(supply) == {
        ("receipt_of_order", "receipt"), ("move_of_receipt", "move"),
        ("material_of_production", "production"), ("delivery_of_production", "delivery"),
        ("delivery_of_order", "delivery"), ("return_of_delivery", "return"),
    }  # fmt: skip
    assert not any(supply.values())  # its one measure is of the order itself
