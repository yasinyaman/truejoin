"""Every figure of a read in one statement: the same figures as the statements apart.

Two ways to hold it. Its rows are compared with those of the statements apart, as the driver
hands them over (``whole_as_apart``); and what was worked out by hand is asked for again with
the one statement answering (``AtOnce``). In the four dialects, read by DuckDB: which engines
are asked so is another matter (``READS_WHOLE``), and the integration tests hold it there.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

import pytest
import sqlglot
from sqlglot import exp

from bench.discovery.worlds import ENGINE_OF
from tests.flows.adapters import test_equal_on_match as on_match
from tests.flows.adapters.test_flow_decisions import deliveries
from tests.flows.adapters.test_flow_rules import (
    ALONE,
    LATE,
    PAID,
    TOGETHER,
    WAYS,
    goes_the_way,
    is_late,
    paid,
    reading,
    ruled,
    sent,
    takes_the_days,
)
from tests.flows.adapters.test_places import HAND as PLACED
from tests.flows.adapters.test_places import (
    HOURS,
    PLACES,
    gathered,
    hours_by_hand,
    orders_rows,
    places_by_hand,
)
from tests.flows.adapters.test_same_day import (
    CASES,
    PATHS,
    Told,
    alone,
    follows_the_paths,
    records,
)
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, FLOWS, changed
from tests.flows.adapters.test_step_names import SUPPLY, renamed
from tests.flows.domain.test_rules import OTHERWISE
from tests.flows.support import EVER, AtOnce, FlowWorld, check_flow, load_world, whole_as_apart
from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.sqlglot_flow import READS_WHOLE, STEPS, SqlglotFlowCompiler
from truejoin.domain.flows.flow import Flow
from truejoin.ports.flow_sql import CompiledFlow, FlowSqlError, WholeRead

#: What the stages of the flow of today's states are gathered into here.
SHOP = {"shop": ["waiting", "running"]}


def compiled(flow: Flow, **by: Any) -> CompiledFlow:
    return SqlglotFlowCompiler().compile(flow, **by)


def whole_of(flow: Flow, **by: Any) -> WholeRead:
    whole = compiled(flow, **by).whole
    assert whole is not None
    return whole


def steps_of(whole: WholeRead, dialect: str) -> dict[str, str]:
    """The steps of a whole read, and the text of each."""
    names = [*whole.query.moments, *whole.query.values]
    sql, _ = bind_named_params(whole.query.sql, dict.fromkeys(names, 0), ENGINE_OF[dialect])
    tree = sqlglot.parse_one(sql.replace("%s", "?"), dialect=dialect)
    return {step.alias: step.this.sql(dialect=dialect) for step in tree.find_all(exp.CTE)}


def reads_in(world: FlowWorld) -> list[dict[str, str]]:
    """Every moment and every window of ``expected.yaml``, two and two."""
    moments, windows = world.expected["moments"], world.expected["windows"]
    pairs = [("may_start", EVER), ("june_start", windows["may"]), ("as_of", windows["june"])]
    assert {name for name, _ in pairs} == moments.keys() and len(windows) == 2
    return [{"at": moments[name], **window} for name, window in pairs]


# -- the same rows as the statements apart ---------------------------------------------


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("by", ["stage", "place"])
@pytest.mark.parametrize(("name", "flow"), FLOWS)
async def test_every_row_is_that_of_the_statements_apart(name, flow, by, dialect) -> None:
    world = load_world(name)
    places = SHOP if flow == "work-orders" else PLACES[name]
    asked = compiled(gathered(world.flows[flow], places, dialect=dialect), by=by)
    database = reading(world, dialect)
    for moments in reads_in(world):
        assert await whole_as_apart(database, asked, **moments) > 2


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(("setting", "value", "name", "row"), [case[:4] for case in ALONE])
async def test_each_rule_set_otherwise_gives_the_rows_of_the_statements_apart(
    setting, value, name, row, dialect
) -> None:
    world = load_world(name)
    database = reading(world, dialect, *([row] if row else []))
    asked = compiled(ruled(world.flow, dialect, **{setting: value}))
    for moments in reads_in(world):
        assert await whole_as_apart(database, asked, **moments)


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("by", ["stage", "place"])
@pytest.mark.parametrize("name", PLACES)
async def test_every_rule_set_otherwise_at_once_does_so_too(name, by, dialect) -> None:
    world = load_world(name)
    asked = compiled(gathered(world.flow, PLACES[name], dialect=dialect, rules=OTHERWISE), by=by)
    database = reading(world, dialect)
    for moments in reads_in(world):
        assert await whole_as_apart(database, asked, **moments)


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("shared", ["by_line", "equal"])
@pytest.mark.parametrize("name", TOGETHER["shared"])
async def test_an_amount_divided_twice_is_the_same_number(name, shared, dialect) -> None:
    database = reading(paid(TOGETHER["shared"][name]), dialect)
    asked = compiled(ruled(PAID, dialect, shared=shared))
    assert await whole_as_apart(database, asked, at="2027-01-01", **EVER)


def of_every_number(dialect: str) -> Flow:
    """The supply flow with a measure in whole numbers, one with a fraction kept exactly and
    one divided, whose part is kept to some digits."""
    flow = deliveries(SUPPLY)
    measures = flow.model_dump(by_alias=True)["measures"]
    order = {"object": "order"}
    counted = {"whole": {**order, "expr": "id"}, "exact": {**order, "expr": "amount_total"}}
    return changed(flow, dialect=dialect, measures={**counted, **measures})


def with_many_digits() -> FlowWorld:
    """The supply world, its orders worth more digits than a DOUBLE keeps."""
    world = load_world("tedarik")
    wider = [
        re.sub(r'("?amount_total"?) \w+\(12, 2\)', r"\1 DECIMAL(24, 2)", one)
        for one in world.statements
    ]
    assert wider != list(world.statements)
    more = "UPDATE purchase_order SET amount_total = 12345678901234567890.57 + id"
    return replace(world, statements=(*wider, more))


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_measures_of_every_kind_of_number_each_keep_their_own(dialect) -> None:
    world = with_many_digits()
    database = reading(world, dialect)
    asked = compiled(of_every_number(dialect))
    assert asked.whole is not None
    said = [
        columns["amount"]
        for (figure, _), columns in asked.whole.figures.items()
        if figure == "amount"
    ]
    assert said == ["amount_1", "amount_2", "amount_3"]
    for moments in reads_in(world):
        assert await whole_as_apart(database, asked, **moments)


# -- what was worked out by hand, with the one statement answering ---------------------


@pytest.mark.parametrize(("name", "flow"), FLOWS)
async def test_the_worlds_figures_by_hand_come_out_of_it(name, flow, monkeypatch) -> None:
    world = load_world(name)
    database = AtOnce(reading(world, world.dialect), monkeypatch)
    held = await check_flow(world, world.flows[flow], database)
    assert len(held) == {"work-orders": 2, "supply-chain": 22, "lead-to-payment": 27}[flow]
    assert database.handed >= 2


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_the_places_by_hand_come_out_of_it(dialect, monkeypatch) -> None:
    database = AtOnce(reading(orders_rows(PLACED["orders"]), dialect), monkeypatch)
    await places_by_hand(database, dialect)
    assert database.handed == 6


@pytest.mark.parametrize("dialect", DIALECTS)
async def test_the_days_between_places_come_out_of_it(dialect, monkeypatch) -> None:
    database = AtOnce(reading(orders_rows(HOURS), dialect), monkeypatch)
    await hours_by_hand(database, dialect)
    assert database.handed == 6


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("name", CASES)
async def test_the_same_day_cases_come_out_of_it(name, dialect, monkeypatch) -> None:
    database = AtOnce(reading(records(CASES), dialect), monkeypatch)
    await follows_the_paths(Told(database, changed(alone(name), dialect=dialect)), [PATHS[name]])
    assert database.handed == 3


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(("name", "entry", "backdated"), WAYS)
async def test_the_ways_by_the_rules_come_out_of_it(
    name, entry, backdated, dialect, monkeypatch
) -> None:
    database = AtOnce(reading(sent(TOGETHER["ways"][name]), dialect), monkeypatch)
    await goes_the_way(database, name, entry, backdated, dialect)
    assert database.handed == 4


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(("name", "due_day", "grace"), LATE)
async def test_what_is_late_by_the_rules_comes_out_of_it(
    name, due_day, grace, dialect, monkeypatch
) -> None:
    database = AtOnce(reading(sent(TOGETHER["late"][name]), dialect), monkeypatch)
    await is_late(database, name, due_day, grace, dialect)
    assert database.handed == 1


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("days", ["elapsed", "calendar"])
@pytest.mark.parametrize("name", TOGETHER["calendar"])
async def test_the_days_by_the_rules_come_out_of_it(name, days, dialect, monkeypatch) -> None:
    database = AtOnce(reading(sent(TOGETHER["calendar"][name]), dialect), monkeypatch)
    await takes_the_days(database, name, days, dialect)
    assert database.handed == 1


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(("kind", "name"), on_match.CASES)
async def test_what_is_divided_equally_comes_out_of_it(kind, name, dialect, monkeypatch) -> None:
    rows = on_match.rows_of(on_match.HAND[kind][name])
    database = AtOnce(reading(rows, dialect), monkeypatch)
    await on_match.is_as_by_hand(database, kind, name, dialect)
    assert database.handed


# -- how it is written -----------------------------------------------------------------


def test_one_engine_is_asked_so_and_the_statement_is_written_for_each() -> None:
    assert sorted(READS_WHOLE) == ["postgres"]
    for dialect in DIALECTS:
        said = compiled(changed(SUPPLY, dialect=dialect))
        assert said.whole is not None and said.reads_whole == (dialect == "postgres")


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("by", ["stage", "place"])
@pytest.mark.parametrize("name", PLACES)
def test_each_step_is_in_it_once(name, by, dialect) -> None:
    asked = compiled(gathered(load_world(name).flow, PLACES[name], dialect=dialect), by=by)
    assert asked.whole is not None
    steps = steps_of(asked.whole, dialect)
    assert len(set(steps.values())) == len(steps)
    apart = set(re.findall(r"\btj_\w+", " ".join(q.sql for q in asked.queries.values())))
    # The customer world has two measures of documents. By place, how late an entry is is
    # read from the stages' own visits; the stages' entries are a step of that view already.
    second = {"tj_documents_2", "tj_dates_2", "tj_totals_2"} if name == "musteri" else set()
    second |= {"tj_visits_2"} if by == "place" else set()
    assert steps.keys() == apart | second


def test_a_second_step_of_a_name_is_read_by_what_follows_it() -> None:
    steps = steps_of(whole_of(load_world("musteri").flow), "mysql")
    assert "FROM tj_documents_2" in steps["tj_dates_2"]
    assert (
        "FROM tj_documents_2" in steps["tj_totals_2"] and "JOIN tj_dates_2" in steps["tj_totals_2"]
    )
    assert "_2" not in steps["tj_dates"] + steps["tj_totals"]


@pytest.mark.parametrize("name", ["tj_documents_2", "TJ_Visits_3", "tj_totals_12", "tj_dates_²"])
def test_a_table_called_as_a_second_step_is_refused(name) -> None:
    with pytest.raises(FlowSqlError, match=f"'{name}' has the name of a step"):
        compiled(renamed(SUPPLY, "stock_move", name))


@pytest.mark.parametrize("name", ["tj_documents_", "tj_documents_b", "tj_2", "documents_2"])
def test_a_table_called_nearly_so_is_read(name) -> None:
    said = compiled(renamed(SUPPLY, "stock_move", name))
    assert said.whole is not None and f'"{name}"' in said.whole.query.sql


@pytest.mark.parametrize("dialect", DIALECTS)
def test_a_flow_of_today_is_read_in_one_as_well_with_no_step_and_no_moment(dialect) -> None:
    flow = changed(load_world("tedarik").flows["work-orders"], dialect=dialect)
    whole = whole_of(flow)
    assert whole.query.takes == () and steps_of(whole, dialect) == {}
    assert whole.query.columns == ("figure", "of_which", "objects", "stage")
    assert list(whole.figures) == [("counted", None), ("stock", None)]


def test_a_row_says_its_figure_and_holds_its_own_columns_alone() -> None:
    whole = whole_of(SUPPLY)
    assert whole.query.columns == (
        "figure", "of_which", "objects", "stage", "from_stage", "to_stage", "amount_1", "days",
        "late_share", "judged", "undated",
    )  # fmt: skip
    empty = dict.fromkeys(whole.query.columns)
    rows = [
        {
            **empty,
            "figure": "amount",
            "of_which": "amount",
            "stage": "a",
            "amount_1": 7,
            "objects": 2,
        },
        {**empty, "figure": "stock", "stage": "a", "objects": 3},
    ]
    said = whole.apart(rows)
    assert said["amount", "amount"] == [{"stage": "a", "amount": 7, "objects": 2}]
    assert said["stock", None] == [{"stage": "a", "objects": 3}]
    assert said["counted", None] == [] and said.keys() == whole.figures.keys()
    with pytest.raises(KeyError):
        whole.apart([{**empty, "figure": "somebody's"}])


def test_what_the_definition_compares_with_is_bound_and_not_written() -> None:
    flow = load_world("musteri").flow
    stages = [stage.model_dump() for stage in flow.stages]
    stages[1]["becomes"] = "x' OR 'a'='a\\"
    query = whole_of(changed(flow, stages=stages)).query
    assert "OR 'a'" not in query.sql and query.values["becomes_open"] == "x' OR 'a'='a\\"
    assert query.values.keys() == {"becomes_open", "becomes_lost", "becomes_cancelled"}
    assert query.moments == ("at", "from", "to")


def test_many_stages_and_measures_are_still_one_statement() -> None:
    stages = [
        {"id": f"s{n}", "object": "rec", "kind": "milestones", "at": f"at_{n}"} for n in range(40)
    ]
    flow = Flow.model_validate(
        {
            "format": "truejoin-flow/0", "name": "long", "dialect": "postgres", "follows": "rec",
            "objects": {"rec": {"table": "rec", "key": "id"}},
            "stages": stages,
            "measures": {f"m{n}": {"object": "rec", "expr": f"c_{n}"} for n in range(20)},
            "late": [
                {"stage": f"s{n}", "after": [{"object": "rec", "column": f"at_{n - 1}"}]}
                for n in range(1, 40)
            ],
        }
    )  # fmt: skip
    whole = whole_of(flow)
    assert len(whole.figures) == 6 + 20 + 39
    steps = steps_of(whole, "postgres")
    assert "tj_documents_20" in steps and "tj_limits_39" in steps and "tj_visits_2" not in steps
    assert {re.sub(r"_[0-9]+$", "", step) for step in steps} <= STEPS
