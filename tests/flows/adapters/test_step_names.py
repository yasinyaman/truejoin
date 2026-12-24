"""A table called as one of the statements' own steps is refused, wherever a flow names it.

A step stands in front of a table of its name in every step after it, so what was meant to
read the table read the step: another figure and no error, where the columns it asked for
were there. The names are taken from the statements, never from a list written here.
"""

from __future__ import annotations

import asyncio
from functools import cache
from pathlib import Path
from typing import Any

import duckdb
import pytest
import sqlglot
from click.testing import CliRunner
from sqlglot import exp

from bench.discovery.worlds import ENGINE_OF
from tests.flows.adapters.test_flow_rules import reading, ruled
from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.adapters.test_same_day import RECORDS, Rows
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, FLOWS, changed
from tests.flows.domain.test_rules import OTHERWISE
from tests.flows.support import Served, ask, load_world
from tests.flows.test_routes import Site
from truejoin.adapters.inbound.cli import flows as cli
from truejoin.adapters.outbound import sqlglot_flow
from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.flows.flow_files import write_flow
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.domain.flows.flow import Flow
from truejoin.ports.flow_sql import FlowQuery, FlowSqlError

COMPILERS = {"figures": SqlglotFlowCompiler(), "checks": SqlglotFlowCheckCompiler()}
SUPPLY, CUSTOMER = load_world("tedarik").flow, load_world("musteri").flow

#: Every way a definition names a table: the flow, and the table of it that is renamed.
WAYS = {
    "the followed object's": (SUPPLY, "purchase_order"),
    "another object's": (SUPPLY, "mrp_production"),
    "a link's through": (CUSTOMER, "tabSales Order Item"),
    "a log's": (CUSTOMER, "tabVersion"),
    "the one of today's states": (load_world("tedarik").flows["work-orders"], "mrp_workorder"),
}


def renamed(flow: Flow, old: str, new: str) -> Flow:
    """``flow`` with the table ``old`` called ``new``, wherever it names it."""

    def told(node: Any) -> Any:
        if isinstance(node, dict):
            return {
                key: new if key == "table" and value == old else told(value)
                for key, value in node.items()
            }
        return [told(one) for one in node] if isinstance(node, list) else node

    return Flow.model_validate(told(flow.model_dump(by_alias=True)))


def steps_in(query: FlowQuery, dialect: str) -> set[str]:
    """What the steps of a finished statement are called, read from its text."""
    names = [*query.moments, *query.values, *query.numbers]
    sql, _ = bind_named_params(query.sql, dict.fromkeys(names, 0), ENGINE_OF[dialect])
    tree = sqlglot.parse_one(sql.replace("%s", "?"), dialect=dialect)
    return {step.alias for step in tree.find_all(exp.CTE)}


@cache
def written() -> frozenset[str]:
    """Every step in the statements of the worlds and a trial flow, in the four dialects, with
    the rules at their default and with each set otherwise."""
    flows = [load_world(world).flows[name] for world, name in FLOWS]
    by_stage = frozenset(
        step
        for flow in [*flows, RECORDS]
        for dialect in DIALECTS
        for rules in ({}, OTHERWISE)
        for compiler in COMPILERS.values()
        for query in compiler.compile(ruled(flow, dialect, **rules)).queries.values()
        for step in steps_in(query, dialect)
    )
    # And read by place: the worlds' flows with their stages in places.
    placed = [gathered(load_world(world).flow, places) for world, places in PLACES.items()]
    by_place = frozenset(
        step
        for flow in placed
        for dialect in DIALECTS
        for query in SqlglotFlowCompiler()
        .compile(ruled(flow, dialect), by="place")
        .queries.values()
        for step in steps_in(query, dialect)
    )
    return by_stage | by_place


def test_the_names_refused_are_those_of_the_statements_and_no_others() -> None:
    assert written() == sqlglot_flow.STEPS


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("compiler", COMPILERS)
@pytest.mark.parametrize("way", WAYS)
def test_a_table_called_as_a_step_is_refused(way, compiler, dialect) -> None:
    flow, table = WAYS[way]
    passed = []
    for step in sorted(written()):
        try:
            COMPILERS[compiler].compile(changed(renamed(flow, table, step), dialect=dialect))
        except FlowSqlError as refused:
            assert f"'{step}'" in str(refused) and "step" in str(refused)
            assert "SELECT" not in str(refused)
        else:
            passed.append(step)
    assert passed == []


@pytest.mark.parametrize("name", ["VISITS", "Visits", "STİLL_İN", "stıll_ın", "vísits", "visits "])
@pytest.mark.parametrize("compiler", COMPILERS)
def test_it_is_the_same_name_however_an_engine_may_compare_it(name, compiler) -> None:
    # Letter case everywhere; accents, the Turkish i and a space at the end by the collation.
    with pytest.raises(FlowSqlError, match="step"):
        COMPILERS[compiler].compile(renamed(SUPPLY, "stock_move", name))


# -- why, and what is not refused ------------------------------------------------------


def clinic(table: str) -> tuple[Flow, Rows]:
    """Two objects of one table, of which one reached ``b``: each is worth 1."""
    flow = {
        "format": "truejoin-flow/0", "name": "t", "dialect": "postgres", "follows": "rec",
        "objects": {"rec": {"table": table, "key": "id"}},
        "stages": [
            {"id": stage, "object": "rec", "kind": "milestones", "at": f"{stage}_at"}
            for stage in "ab"
        ],
        "measures": {"n": {"object": "rec", "expr": "1"}},
    }  # fmt: skip
    rows = (
        f'CREATE TABLE "{table}" (id INTEGER, a_at TIMESTAMP, b_at TIMESTAMP)',
        f"INSERT INTO \"{table}\" VALUES (1, '2026-03-01 10:00', '2026-03-05 10:00')",
        f"INSERT INTO \"{table}\" VALUES (2, '2026-03-02 10:00', NULL)",
    )
    return Flow.model_validate(flow), Rows(rows, (table,))


@pytest.mark.parametrize("table", ["clinic", "clinic_visits", "sales.visits", "visits", "dated"])
async def test_an_amount_is_right_or_refused(table) -> None:
    # "visits" gave 2 in b, and "dated" 2 in each: of two objects, three and four.
    flow, rows = clinic(table)
    try:
        amount = COMPILERS["figures"].compile(flow).queries["amount", "n"]
    except FlowSqlError:
        assert table in ("visits", "dated")
        return
    assert await ask(reading(rows, "postgres"), amount, at="2026-04-01") == {"a": 1, "b": 1}


def test_a_step_hides_no_table_of_a_qualified_name() -> None:
    database = duckdb.connect()
    database.execute("CREATE SCHEMA sales")
    database.execute("CREATE TABLE sales.visits AS SELECT 7 AS n")
    hidden = "WITH visits AS (SELECT 1 AS n) SELECT n FROM {}"
    assert database.execute(hidden.format("sales.visits")).fetchall() == [(7,)]
    # As a flow writes it, it is one name with a point in it, which is no step's either.
    with pytest.raises(duckdb.CatalogException):
        database.execute(hidden.format('"sales.visits"'))


# -- how it reaches who asked ----------------------------------------------------------


def holding(served: Served, table: str) -> Flow:
    """A flow over the supply world, its productions read from a table called ``table``."""
    served.change(f"CREATE TABLE {table} AS SELECT * FROM mrp_production")
    columns = served.factory.worlds["tedarik"].columns
    columns[table] = columns["mrp_production"]
    return changed(renamed(SUPPLY, "mrp_production", table), name="renamed")


@pytest.mark.parametrize("command", [["check"], ["certify", "--by", "ayse"]])
def test_the_commands_say_which_table_and_keep_nothing(tmp_path: Path, command) -> None:
    served = Served(tmp_path, "tedarik")
    file = tmp_path / "flow.yaml"
    file.write_text(write_flow(holding(served, "moves")), encoding="utf-8")
    factory = {"container_factory": lambda _: served.container}
    said = CliRunner().invoke(cli.flow, [*command, "-d", "tedarik", "-f", str(file)], obj=factory)
    assert said.exit_code == 1
    assert "the table 'moves'" in said.output and "Traceback" not in said.output
    assert served.flows.kept() == []


def test_a_flow_certified_before_is_refused_when_it_is_read(tmp_path: Path, monkeypatch) -> None:
    site = Site(tmp_path)
    served = site.served
    flow = holding(served, "moves")
    with monkeypatch.context() as before:
        before.setattr(sqlglot_flow, "_refuse_steps", lambda _: None, raising=False)
        asyncio.run(served.flows.certify(flow, "tedarik", by="ayse"))
    served.flows.statements.keep_only([])  # as after a restart
    asked = len(served.database.asked)
    for path in ("/flows/renamed", "/flows/renamed/metrics"):
        answer = site.get(path)
        assert answer.status_code == 409, answer.text
        assert "certified again" in answer.text
    assert len(served.database.asked) == asked
