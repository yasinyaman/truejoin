"""``shared: equal`` where a record names the next ones itself, or names them in part.

A payment that carries an order's reference leads to every order of that reference, and no
table of lines stands between them. Held to ``docs/plans/flows/spike/equal-match/hand.yaml``,
worked out by hand before any way of dividing was tried, and to the cases below it did not
have, each with its working beside it. The integration tests put the same rows to a real
PostgreSQL.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.flows.adapters.test_flow_rules import reading, ruled, statements_of
from tests.flows.adapters.test_same_day import Rows
from tests.flows.adapters.test_sqlglot_flow import DIALECTS
from tests.flows.support import ask, money
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.flows.checker import FlowChecker
from truejoin.domain.dashboards.checks import CheckReport
from truejoin.domain.flows.flow import Flow

HAND_FILE = (
    Path(__file__).parents[3] / "docs" / "plans" / "flows" / "spike" / "equal-match" / "hand.yaml"
)
STAGES = ("opened", "sent")
AT = "2026-04-01"


def _as_meant(value: Any) -> Any:
    """YAML 1.1 reads the bare key ``no`` as False."""
    if isinstance(value, dict):
        return {("no" if key is False else key): _as_meant(item) for key, item in value.items()}
    return [_as_meant(item) for item in value] if isinstance(value, list) else value


HAND: dict[str, Any] = _as_meant(yaml.safe_load(HAND_FILE.read_text(encoding="utf-8")))

# -- the tables, and the flows over them -----------------------------------------------

Row = Mapping[str, Any]
#: The columns of each table a case may have, as PostgreSQL makes them.
COLUMNS = {
    "ord": "id INTEGER, ref INTEGER, no INTEGER, k VARCHAR(5), live INTEGER, "
    "opened_at TIMESTAMP, sent_at TIMESTAMP",
    "inv": "id INTEGER, no INTEGER",
    "pay": "id INTEGER, amount NUMERIC(12, 2), on_day TIMESTAMP, ref INTEGER, other INTEGER, "
    "inv_no INTEGER",
    "lines": "inv INTEGER, pay INTEGER, ord INTEGER, no INTEGER, k VARCHAR(5)",
}


def _written(value: Any) -> str:
    return "NULL" if value is None else f"'{value}'" if isinstance(value, str) else str(value)


def _order(row: Row) -> Row:
    reached = STAGES[: STAGES.index(row["stage"]) + 1]
    moments = {f"{stage}_at": "2026-03-01 09:00" for stage in reached}
    return {"live": 1, **{k: v for k, v in row.items() if k != "stage"}, **moments}


def rows_of(case: Mapping[str, Any]) -> Rows:
    tables: dict[str, list[Row]] = {
        "ord": [_order(row) for row in case["orders"]],
        "inv": case.get("invoices", []),
        "pay": [{"on_day": "2026-03-03", **row} for row in case["payments"]],
        "lines": case.get("lines", []),
    }
    statements = []
    for table, rows in tables.items():
        statements.append(f"CREATE TABLE {table} ({COLUMNS[table]})")
        for row in rows:
            values = ", ".join(map(_written, row.values()))
            statements.append(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({values})")
    return Rows(tuple(statements), tuple(tables))


def through(near: Mapping[str, str], far: Mapping[str, str]) -> dict[str, Any]:
    return {"through": {"table": "lines", "from": near, "to": far}}


def paying(
    links: Mapping[str, Mapping[str, Any]], via: Sequence[Sequence[str]], **objects: Any
) -> Flow:
    """Payments over the stages of orders, by ``links`` along the routes ``via``."""
    return Flow.model_validate(
        {
            "format": "truejoin-flow/0",
            "name": "paid",
            "dialect": "postgres",
            "follows": "ord",
            "objects": {
                "ord": {"table": "ord", "key": "id", "counts": [{"expr": "live = 1"}]},
                "pay": {"table": "pay", "key": "id", "via": via},
                **objects,
            },
            "links": {name: {"from": "pay", "to": "ord", **link} for name, link in links.items()},
            "stages": [
                {"id": stage, "object": "ord", "kind": "milestones", "at": f"{stage}_at"}
                for stage in STAGES
            ],
            "measures": {
                "paid": {
                    "object": "pay",
                    "expr": "amount",
                    "at": [{"object": "pay", "column": "on_day"}],
                }
            },
        }
    )


BY_REF = paying({"by_ref": {"match": {"ref": "ref"}}}, [["by_ref"]])
FLOWS = {
    "match_fans": BY_REF,
    "two_steps": paying(
        {
            "of_number": {"to": "inv", "match": {"inv_no": "no"}},
            "bills": {"from": "inv", **through({"inv": "id"}, {"ord": "id"})},
        },
        [["of_number", "bills"]],
        inv={"table": "inv", "key": "id", "via": [["bills"]]},
    ),
    "half_empty_key": paying(
        {"by_line": through({"pay": "id"}, {"no": "no", "k": "k"})}, [["by_line"]]
    ),
}
CASES = [(kind, name) for kind, cases in HAND.items() for name in cases]


# -- what a flow says of them ----------------------------------------------------------


@dataclass(frozen=True)
class Given:
    """The amount of each stage, what is nobody's, and all there is."""

    stages: dict[str, Decimal | None]
    nobodys: Decimal | None
    whole: Decimal | None


async def given_by(database: Any, flow: Flow) -> Given:
    amount = await ask(database, SqlglotFlowCompiler().compile(flow).query("amount", "paid"), at=AT)
    check = SqlglotFlowCheckCompiler().compile(flow).queries["nobodys", "paid"]
    (row,) = await database.execute_query(check.sql, check.bind())
    nobodys, whole = map(money, row.values())
    return Given({stage: amount.get(stage, money(0)) for stage in STAGES}, nobodys, whole)


def equally(opened: float, sent: float, nobody: float) -> Given:
    """What was worked out by hand; the parts and what is nobody's are all there is."""
    stages = {"opened": money(opened), "sent": money(sent)}
    return Given(stages, money(nobody), money(opened + sent + nobody))


async def is_as_by_hand(database: Any, kind: str, name: str, dialect: str) -> None:
    case, flow = HAND[kind][name], FLOWS[kind]
    given = await given_by(database, ruled(flow, dialect, shared="equal"))
    assert given == equally(**case["equal"])
    assert given.whole == money(case["table"])
    if "by_line" in case:
        given = await given_by(database, ruled(flow, dialect, shared="by_line"))
        assert given.stages == {stage: money(v) for stage, v in case["by_line"].items()}


async def checked(case: Mapping[str, Any], flow: Flow, **rules: Any) -> CheckReport:
    return await FlowChecker(SqlglotFlowCheckCompiler()).check(
        ruled(flow, **rules), reading(rows_of(case), "postgres"),
        at=datetime(2026, 4, 1), offset_minutes=0,
    )  # fmt: skip


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(("kind", "name"), CASES)
async def test_a_document_is_divided_among_the_records_it_leads_to(kind, name, dialect) -> None:
    database = reading(rows_of(HAND[kind][name]), dialect)
    await is_as_by_hand(database, kind, name, dialect)


# -- two routes, one of them such a match ----------------------------------------------

TWO_ROUTES = paying(
    {"by_ref": {"match": {"ref": "ref"}}, "by_line": through({"pay": "id"}, {"ord": "id"})},
    [["by_ref"], ["by_line"]],
)
_ORDERS = [
    {"id": 1, "ref": 4, "stage": "opened"},
    {"id": 2, "ref": 4, "stage": "opened"},
    {"id": 3, "ref": 4, "stage": "sent"},
    {"id": 7, "stage": "opened"},
]
_LINE = [{"pay": 1, "ord": 7}]


def _pays(ref: int | None, lines: Sequence[Row]) -> dict[str, Any]:
    return {
        "orders": _ORDERS,
        "payments": [{"id": 1, "amount": 600, "ref": ref}],
        "lines": lines,
    }


#: A payment of 600 that may carry a reference and may have a line to order 7. It is halved
#: between the ways it leaves by, and each half is divided along its own way. A way is left by
#: when the payment names something there, as a line does that names an order nobody has: the
#: name of nothing keeps its half from the other way, under ``by_line`` too.
ROUTES = {
    # 300 by the reference: 100 to each of 1, 2 (opened) and 3 (sent). 300 to 7 (opened).
    "both_lead_somewhere": (_pays(4, _LINE), equally(opened=500, sent=100, nobody=0)),
    # The reference is no order's: its 300 is nobody's. 300 to 7.
    "the_reference_is_no_orders": (_pays(9, _LINE), equally(opened=300, sent=0, nobody=300)),
    # No reference, so one way only: 600 to 7.
    "no_reference": (_pays(None, _LINE), equally(opened=600, sent=0, nobody=0)),
    # No line, so one way only: 200 to each of three.
    "no_line": (_pays(4, []), equally(opened=400, sent=200, nobody=0)),
}


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("name", ROUTES)
async def test_a_document_of_two_ways_is_halved_and_each_half_divided(name, dialect) -> None:
    case, by_hand = ROUTES[name]
    database = reading(rows_of(case), dialect)
    assert await given_by(database, ruled(TWO_ROUTES, dialect, shared="equal")) == by_hand


async def test_by_which_ways_a_document_leaves_is_no_matter_of_how_it_is_shared() -> None:
    # Of three payments one has no reference and leaves by no route, and one has a reference no
    # order carries: it leaves, and leads to what is not there.
    case = HAND["match_fans"]["a_reference_no_order_carries"]
    for shared in ("by_line", "equal"):
        said = (await checked(case, BY_REF, shared=shared)).of("routes_reach", "pay")
        assert said.detail == {"documents": 3, "no_route": 1, "not_counting": 1}


# -- what a match names ----------------------------------------------------------------


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_two_columns_that_name_one_have_both_to_hold(dialect) -> None:
    case = {
        "orders": [
            {"id": 1, "ref": 4, "stage": "opened"},
            {"id": 2, "ref": 4, "stage": "sent"},
            {"id": 3, "ref": 5, "stage": "sent"},
        ],
        "payments": [
            {"id": 1, "amount": 100, "ref": 4, "other": 4},  # 50 to each of the two
            {"id": 2, "amount": 70, "ref": 4, "other": 5},  # no order is both: nobody's
        ],
    }
    flow = paying({"twice": {"match": {"ref": "ref", "other": "ref"}}}, [["twice"]])
    database = reading(rows_of(case), dialect)
    given = await given_by(database, ruled(flow, dialect, shared="equal"))
    assert given == equally(opened=50, sent=50, nobody=70)


@pytest.mark.parametrize("dialect", DIALECTS)
def test_a_record_named_by_its_key_is_one_and_its_statements_are_as_they_were(dialect) -> None:
    flow = paying({"of": {"match": {"ref": "id"}}}, [["of"]])
    equal = statements_of(ruled(flow, dialect, shared="equal"))
    assert equal == statements_of(ruled(flow, dialect, shared="by_line"))


# -- what the checks say ---------------------------------------------------------------


@pytest.mark.parametrize("name", ["three_orders_of_one_reference", "one_of_them_does_not_count"])
async def test_a_match_that_fans_is_a_warning_only_where_nothing_divides_it(name) -> None:
    case = HAND["match_fans"][name]
    said = (await checked(case, BY_REF, shared="by_line")).of("link_fans", "by_ref")
    assert (said.outcome, said.detail["most"]) == ("warn", 3)
    assert "no share says" in said.message
    said = (await checked(case, BY_REF, shared="equal")).of("link_fans", "by_ref")
    assert (said.outcome, said.detail["most"]) == ("info", 3)
    assert "no share says" not in said.message


async def test_records_no_document_names_are_not_seen_to_fan() -> None:
    # Two orders of one reference, and the one payment is of another.
    case = {
        "orders": [
            {"id": 1, "ref": 4, "stage": "opened"},
            {"id": 2, "ref": 4, "stage": "opened"},
            {"id": 3, "ref": 5, "stage": "opened"},
        ],
        "payments": [{"id": 1, "amount": 50, "ref": 5}],
    }
    for shared in ("by_line", "equal"):
        said = (await checked(case, BY_REF, shared=shared)).of("link_fans", "by_ref")
        assert (said.outcome, said.detail["most"]) == ("pass", 1)
