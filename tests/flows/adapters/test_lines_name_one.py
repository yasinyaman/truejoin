"""Lines that name a record by what two records share, and the check that stops for it.

An order is named by its number and two orders carry it: each is given the whole part of the
line, and more is shown than there is. The figures are left as they are; the check says so.
The cases are of ``docs/plans/flows/spike/line-names-several``: ``THRESHOLDS.md``, and
``hand.yaml`` for which end is asked and which records are counted.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.flows.adapters.test_equal_on_match import FLOWS as ON_MATCH
from tests.flows.adapters.test_equal_on_match import given_by, paying, rows_of, through
from tests.flows.adapters.test_flow_rules import reading, ruled
from tests.flows.adapters.test_same_day import Rows
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from tests.flows.support import money
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.flows.checker import FlowChecker
from truejoin.domain.dashboards.checks import CheckReport, CheckResult
from truejoin.domain.flows.flow import Flow

CHECK = "lines_name_one"
SHARED = ("by_line", "equal")

HAND: dict[str, Any] = yaml.safe_load(
    (
        Path(__file__).parents[3]
        / "docs" / "plans" / "flows" / "spike" / "line-names-several" / "hand.yaml"
    ).read_text(encoding="utf-8")
)  # fmt: skip

#: The lines name an order by its number, or the payment by its reference.
BY_NO = paying({"tie": through({"pay": "id"}, {"no": "no"})}, [["tie"]])
BY_PAYMENT = paying({"tie": through({"no": "ref"}, {"ord": "id"})}, [["tie"]])
#: The same link as the last, walked the other way: it is the payment that is followed, and an
#: order's worth (its ``ref``) that is given to it.
TO_PAYMENT = changed(
    BY_PAYMENT,
    follows="pay",
    objects={
        "pay": {"table": "pay", "key": "id"},
        "ord": {"table": "ord", "key": "id", "via": [["tie"]]},
    },
    stages=[{"id": "opened", "object": "pay", "kind": "milestones", "at": "on_day"}],
    measures={
        "paid": {"object": "ord", "expr": "ref", "at": [{"object": "ord", "column": "opened_at"}]}
    },
)
HAND_FLOWS = {"left_from": BY_PAYMENT, "arrived_at_from": TO_PAYMENT, "counting": BY_NO}
CASES = [(kind, name) for kind in HAND_FLOWS for name in HAND[kind]]

Numbers = Sequence[int | None]


def orders_numbered(numbers: Numbers, lines: Numbers) -> Rows:
    """Orders 1, 2, 3 with these numbers, and lines of one payment that name these."""
    return rows_of(
        {
            "orders": [{"id": n, "no": no, "stage": "opened"} for n, no in enumerate(numbers, 1)],
            "payments": [{"id": 1, "amount": 900}],
            "lines": [{"pay": 1, "no": no} for no in lines],
        }
    )


def payments_numbered(numbers: Numbers, lines: Numbers) -> Rows:
    """The same at the other end: payments with these references, and lines that name them."""
    return rows_of(
        {
            "orders": [{"id": 1, "ref": 900, "stage": "opened"}],
            "payments": [{"id": n, "ref": no} for n, no in enumerate(numbers, 1)],
            "lines": [{"no": no, "ord": 1} for no in lines],
        }
    )


#: Each end of the link, arrived at.
ENDS = {"to": (BY_NO, orders_numbered, "ord"), "from": (TO_PAYMENT, payments_numbered, "pay")}


async def asked(rows: Rows, flow: Flow, dialect: str = "postgres", **rules: Any) -> CheckReport:
    return await FlowChecker(SqlglotFlowCheckCompiler()).check(
        ruled(flow, dialect, **rules), reading(rows, dialect),
        at=datetime(2026, 4, 1), offset_minutes=0,
    )  # fmt: skip


def said(report: CheckReport) -> list[CheckResult]:
    return [result for result in report.results if result.name == CHECK]


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("shared", SHARED)
@pytest.mark.parametrize("lines", [[7], [7, 8]], ids=["line 7", "lines 7 and 8"])
@pytest.mark.parametrize("end", ENDS)
async def test_a_line_that_names_two_records_stops_the_flow(end, lines, shared, dialect) -> None:
    flow, rows, named = ENDS[end]
    report = await asked(rows([7, 7, 8], lines), flow, dialect, shared=shared)
    assert [(stop.name, stop.subject, stop.detail) for stop in report.stops] == [
        (CHECK, "tie", {"object": named, "most": 2})
    ]
    assert f"2 records of {named}" in report.stops[0].message


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(
    ("numbers", "lines"),
    [([7, 8, 9], [7, 8]), ([7, 9, 9], [7]), ([7, None, None], [7, None]), ([7, 8, 9], [])],
    ids=["apart", "a shared one no line names", "empty ones", "no line at all"],
)
@pytest.mark.parametrize("end", ENDS)
async def test_lines_that_name_one_record_each_pass(end, numbers, lines, dialect) -> None:
    flow, rows, _ = ENDS[end]
    (result,) = said(await asked(rows(numbers, lines), flow, dialect))
    assert result.outcome == "pass"


async def test_the_columns_that_name_a_record_are_taken_together() -> None:
    # Two orders of number 7, told apart by k. The last shares both with the first.
    flow = ON_MATCH["half_empty_key"]
    case: dict[str, Any] = {
        "orders": [
            {"id": 1, "no": 7, "k": "a", "stage": "opened"},
            {"id": 2, "no": 7, "k": "b", "stage": "opened"},
        ],
        "payments": [{"id": 1, "amount": 900}],
        "lines": [{"pay": 1, "no": 7, "k": "a"}],
    }
    assert [r.outcome for r in said(await asked(rows_of(case), flow))] == ["pass"]
    # Two that share both, and the line has only the number of them.
    case["orders"].append({"id": 4, "no": 7, "k": "b", "stage": "opened"})
    assert [r.outcome for r in said(await asked(rows_of(case), flow))] == ["pass"]
    case["orders"].append({"id": 3, "no": 7, "k": "a", "stage": "opened"})
    assert [r.outcome for r in said(await asked(rows_of(case), flow))] == ["stop"]


# -- which end is asked, and which records are counted, by hand.yaml --------------------


def shape(case: Mapping[str, Any]) -> list[tuple[str, str, int]]:
    return [] if case["check"] is None else [tuple(case["check"])]


async def as_by_hand(database: Any, kind: str, name: str, flow: Flow) -> None:
    """What is given of the documents, and what the check says of it."""
    case = HAND[kind][name]
    given = await given_by(database, flow)
    assert given.stages == {stage: money(v) for stage, v in case["given"].items()}
    assert given.whole == money(case["there_is"])
    report = await FlowChecker(SqlglotFlowCheckCompiler()).check(
        flow, database, at=datetime(2026, 4, 1), offset_minutes=0
    )
    assert [(r.outcome, r.detail["object"], r.detail["most"]) for r in said(report)] == shape(case)


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("shared", SHARED)
@pytest.mark.parametrize(("kind", "name"), CASES)
async def test_it_stops_what_is_given_more_than_once_and_nothing_else(
    kind, name, shared, dialect
) -> None:
    database = reading(rows_of(HAND[kind][name]), dialect)
    await as_by_hand(database, kind, name, ruled(HAND_FLOWS[kind], dialect, shared=shared))


async def test_a_link_walked_both_ways_is_asked_at_both_ends() -> None:
    # A payment reaches its orders by its invoices, and an invoice by its payments.
    flow = paying(
        {
            "tie": {"to": "inv", **through({"no": "ref"}, {"inv": "no"})},
            "of_invoice": {"from": "inv", "match": {"id": "ref"}},
            "of_payment": {"match": {"other": "id"}},
        },
        [["tie", "of_invoice"], ["of_payment"]],
        inv={"table": "inv", "key": "id", "via": [["tie", "of_payment"], ["of_invoice"]]},
    )
    rows = rows_of(
        {
            "orders": [{"id": 1, "stage": "opened"}],
            "payments": [{"id": n, "amount": 900, "ref": 5, "other": 1} for n in (1, 2)],
            "invoices": [{"id": n, "no": 11} for n in (1, 2)],
            "lines": [{"no": 5, "inv": 11}],
        }
    )
    found = {
        r.detail["object"]: [r.outcome, r.detail["most"]] for r in said(await asked(rows, flow))
    }
    assert found == HAND["both_ways"]


def test_what_is_named_by_its_key_or_is_not_arrived_at_is_not_asked() -> None:
    by_key = paying({"tie": through({"pay": "id"}, {"ord": "id"})}, [["tie"]])
    # A link no route walks is in no figure.
    unwalked = paying(
        {
            "tie": through({"pay": "id"}, {"ord": "id"}),
            "spare": through({"pay": "id"}, {"no": "no"}),
        },
        [["tie"]],
    )
    by_match = ON_MATCH["match_fans"]
    # BY_PAYMENT leaves from the end its lines name by a number, whoever shares it.
    for flow in (by_key, unwalked, by_match, BY_PAYMENT):
        queries = SqlglotFlowCheckCompiler().compile(flow).queries
        assert CHECK not in {check for check, _ in queries}
    assert (CHECK, None) in SqlglotFlowCheckCompiler().compile(BY_NO).queries
