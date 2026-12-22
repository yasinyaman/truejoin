"""A flow's expressions against the allow list's bypass, and the net under it.

The inputs and the checker's own tests are the dashboards'
(``tests/dashboards/adapters/test_allow_list.py``): both definitions go through one checker.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from tests.dashboards.adapters.test_allow_list import DIALECTS, WORKING, smuggling
from tests.dashboards.adapters.test_allow_list import blind as blind
from tests.flows.adapters.test_sqlglot_flow import FLOWS, PLACES, _with, changed
from tests.flows.support import Served, load_world
from truejoin.adapters.outbound.sqlglot_dataset import ExpressionChecker
from truejoin.adapters.outbound.sqlglot_flow import FlowWriter, SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.flows.service import FlowMisfitError
from truejoin.domain.flows.flow import Flow
from truejoin.ports.flow_sql import FlowSqlError

COMPILERS = {"figures": SqlglotFlowCompiler(), "checks": SqlglotFlowCheckCompiler()}
BEYOND = "(SELECT COUNT(*) FROM res_users) > 0"
LOG = "logs.order_log.counts[0]"


def saying(place: str, dialect: str, expression: str) -> Flow:
    """A flow with ``expression`` in one of the places a flow takes one."""
    if place != LOG:
        return _with(dialect, place, expression)
    flow = load_world("musteri").flow
    return changed(flow, dialect=dialect, logs__order_log__counts=[{"expr": expression}])


@pytest.mark.parametrize("written", COMPILERS)
@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("place", [*PLACES, LOG])
def test_the_attack_is_refused_wherever_a_flow_takes_an_expression(place, dialect, written) -> None:
    with pytest.raises(FlowSqlError) as refused:
        COMPILERS[written].compile(saying(place, dialect, WORKING))
    assert str(refused.value).startswith(f"{place}: ")
    assert "must be a bare word" in str(refused.value)


async def test_the_service_neither_checks_nor_keeps_it(tmp_path) -> None:
    served = Served(tmp_path, "tedarik")
    attack = smuggling("(SELECT COUNT(*) FROM res_partner) > 99999", "date_order")
    flow = changed(served.world.flow, objects__order__counts=[{"expr": attack}])
    for asked in (
        served.flows.check(flow, "tedarik"),
        served.flows.certify(flow, "tedarik", by="ayse"),
    ):
        with pytest.raises(FlowSqlError, match=r"objects.order.counts\[0\]: "):
            await asked
    assert served.flows.kept() == []
    assert not [sql for sql in served.database.asked if "res_partner" in sql.lower()]


async def test_one_kept_before_this_was_closed_is_not_read(tmp_path, monkeypatch) -> None:
    served = Served(tmp_path, "tedarik")
    attack = smuggling("(SELECT COUNT(*) FROM stock_picking) > 99999", "date_order")
    flow = changed(served.world.flow, objects__order__counts=[{"expr": attack}])
    with monkeypatch.context() as before:
        before.setattr(ExpressionChecker, "_word", lambda *_: None)
        before.setattr(ExpressionChecker, "_read_back", lambda _, tree, *__: tree)
        before.setattr(FlowWriter, "_own_tables", lambda *_: None)
        await served.flows.certify(flow, "tedarik", by="ayse")
    assert len(served.flows.kept()) == 1
    asked = len(served.database.asked)
    with pytest.raises(FlowMisfitError):
        await served.flows.read(flow.name, "tedarik", datetime(2026, 6, 1), datetime(2026, 7, 1))
    assert "stock_picking" not in str(served.database.asked[asked:])


# -- the second net --------------------------------------------------------------------


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(
    ("place", "written"),
    [
        ("objects.thing.counts[0]", "figures"),
        ("stages.here.where", "figures"),
        (LOG, "figures"),
        ("objects.thing.counts[0]", "checks"),
        ("stages.here.where", "checks"),
        ("measures.amount.unit", "checks"),
        (LOG, "checks"),
    ],
)
def test_a_statement_that_reads_another_table_is_not_handed_out(
    place, written, dialect, blind
) -> None:
    with pytest.raises(FlowSqlError, match="other than the definition's own tables") as refused:
        COMPILERS[written].compile(saying(place, dialect, BEYOND))
    assert "SELECT" not in str(refused.value) and "res_users" not in str(refused.value)
    assert refused.value.__suppress_context__


def test_nor_is_an_amount(blind) -> None:
    # The flow above is of today's states, which has none: its measure is in no statement.
    flow = changed(load_world("tedarik").flow, measures__amount__expr=BEYOND)
    with pytest.raises(FlowSqlError, match="other than the definition's own tables"):
        COMPILERS["figures"].compile(flow)


@pytest.mark.parametrize("dialect", ["tsql", "oracle"])
def test_a_statement_that_names_a_value_of_nobodys_is_not_handed_out(dialect, blind) -> None:
    flow = saying("objects.thing.counts[0]", dialect, "amount = :other")
    with pytest.raises(FlowSqlError, match="names a value it does not take"):
        COMPILERS["figures"].compile(flow)


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(("world", "name"), FLOWS)
def test_every_statement_of_the_worlds_passes_the_net(world, name, dialect) -> None:
    flow = changed(load_world(world).flows[name], dialect=dialect)
    for compiler in COMPILERS.values():
        assert compiler.compile(flow).queries
