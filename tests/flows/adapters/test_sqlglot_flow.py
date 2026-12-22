"""A flow's figures as SQL: every figure worked out by hand, and the rules each rests on."""

from __future__ import annotations

import re
from datetime import datetime

import pytest
import sqlglot
from sqlglot import exp

from bench.discovery.worlds import ENGINE_OF
from tests.dashboards.adapters.test_sqlglot_dataset import ATTACKS
from tests.flows.support import (
    EVER,
    WORLDS,
    BindingDuckDb,
    ask,
    check_flow,
    load_world,
    speaking,
)
from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.domain.flows.flow import Flow
from truejoin.ports.dataset_sql import TableFacts
from truejoin.ports.flow_sql import FlowSqlError

compiler = SqlglotFlowCompiler()
FLOWS = [(world, name) for world in WORLDS for name in load_world(world).flows]
DIALECTS = ("postgres", "mysql", "tsql", "oracle")


def changed(flow: Flow, **changes) -> Flow:
    """``flow`` with some of it written otherwise: ``objects__move__counts=[]``."""
    data = flow.model_dump(by_alias=True)
    for path, value in changes.items():
        node = data
        *above, last = path.split("__")
        for step in above:
            node = node[step]
        node[last] = value
    return Flow.model_validate(data)


class Asked:
    """One world on DuckDB, its rows changed or not, and what a flow says of it."""

    def __init__(self, name: str, *statements: str) -> None:
        self.world = load_world(name)
        self.database = BindingDuckDb.holding(self.world)
        for statement in statements:
            self.database._run(statement)

    async def __call__(self, figure: str, when: str = "", of: str | None = None, flow=None):
        expected = self.world.expected
        if when in expected["moments"]:
            moments = {"at": expected["moments"][when]}
        else:
            moments = expected["windows"].get(when, {})
        query = compiler.compile(flow or self.world.flow).query(figure, of)
        if figure in ("days", "late") and not when:
            moments = EVER
        got = await ask(self.database, query, **moments)
        return {name: float(value) for name, value in got.items()}


# -- the figures worked out by hand ----------------------------------------------------


@pytest.mark.parametrize(("name", "flow"), FLOWS)
async def test_every_figure_comes_out_as_worked_out_by_hand(name, flow) -> None:
    world = load_world(name)
    held = await check_flow(world, world.flows[flow], BindingDuckDb.holding(world))
    assert len(held) == {"work-orders": 2, "supply-chain": 22, "lead-to-payment": 27}[flow], held


@pytest.mark.parametrize("dialect", ["tsql", "oracle"])
async def test_the_text_for_the_other_engines_asks_the_same_question(dialect) -> None:
    # Read by DuckDB, not by the engine: it shows what the statement says, not that it runs there.
    world = load_world("tedarik")
    database = speaking(BindingDuckDb.holding(world), dialect)
    compiled = compiler.compile(changed(world.flow, dialect=dialect))
    at, window = {"at": world.expected["moments"]["as_of"]}, world.expected["windows"]["june"]

    def by_hand(figure: str, when: str) -> dict[str, float]:
        gives = world.expected[figure]["gives"][when]
        return {name: float(value) for name, value in gives.items() if float(value)}

    async def got(figure, of=None, **moments):
        rows = await ask(database, compiled.query(figure, of), **moments)
        return {name: float(value) for name, value in rows.items()}

    assert await got("stock", **at) == by_hand("stock", "as_of")
    assert await got("transitions", **window) == by_hand("transitions", "june")
    assert await got("amount", "amount", **at) == by_hand("amount", "as_of")
    days = await got("days", **EVER)
    assert (days["received > stored"], days["approved > received"]) == (5, 21)
    days = await got("days", **window)
    # 11 days and 14.5 hours. A DATE of Oracle's keeps the time of day; DuckDB's does not.
    half = 11 if dialect == "oracle" else 11.6
    assert (days["received > stored"], days["approved > received"]) == (6, half)
    late = await got("late", "received", **EVER)
    assert late == {"late_share": 0.43, "judged": 7, "undated": 0}
    late = await got("late", "received", **window)
    assert late == {"late_share": 0.5, "judged": 2, "undated": 0}


@pytest.mark.parametrize("dialect", ["tsql", "oracle"])
async def test_a_divided_amount_asks_the_same_question_in_the_other_engines(dialect) -> None:
    async def got(world, flow, figure, of, **moments):
        database = speaking(BindingDuckDb.holding(world), dialect)
        compiled = compiler.compile(changed(flow, dialect=dialect))
        return {
            k: float(v)
            for k, v in (await ask(database, compiled.query(figure, of), **moments)).items()
        }

    world = load_world("musteri")
    june = {"at": world.expected["moments"]["june_start"]}
    assert await got(world, world.flow, "amount", "billed", **june) == {
        "invoiced": 1500,
        "paid": 3000,
    }
    assert await got(world, world.flow, "undated", "billed") == {"": 0}
    # Two routes, a link walked from the end its lines name, and two dates in turn.
    world = load_world("tedarik")
    flow = changed(
        world.flow,
        measures={
            "sent": {
                "object": "delivery",
                "expr": "1",
                "at": [
                    {"object": "delivery", "column": "date_done"},
                    {"object": "order", "column": "date_order"},
                ],
            }
        },
    )
    now = {"at": world.expected["moments"]["as_of"]}
    assert await got(world, flow, "amount", "sent", **now) == {"delivered": 4, "returned": 1}


# -- the rules -------------------------------------------------------------------------


async def test_rule_1_a_document_carries_only_when_every_object_on_its_way_counts() -> None:
    before = Asked("musteri")
    assert (await before("stock", "as_of"))["paid"] == 3
    # PAY-02 still counts; the invoice it pays no longer does, and LEAD-03 stays ordered.
    after = Asked("musteri", "UPDATE `tabSales Invoice` SET docstatus = 0 WHERE name = 'INV-02'")
    stock = await after("stock", "as_of")
    assert (stock["paid"], stock["ordered"]) == (2, 2)
    # With the condition out of the definition the same document carries it again.
    loose = changed(after.world.flow, objects__invoice__counts=[])
    assert (await after("stock", "as_of", flow=loose))["paid"] == 3


async def test_rule_1_a_followed_object_that_does_not_count_is_nowhere() -> None:
    asked = Asked("tedarik")
    assert await asked("counted", "as_of") == {"": 11}
    assert (await asked("inflow", "june"))["delivered"] == 4
    everything = changed(asked.world.flow, objects__order__counts=[])
    assert await asked("counted", "as_of", flow=everything) == {"": 12}
    assert (await asked("inflow", "june", flow=everything))["delivered"] == 5


async def test_rule_2_a_dated_stage_is_entered_with_the_first_document() -> None:
    stock = await Asked("tedarik")("stock", "as_of")
    assert (stock["delivered"], stock["produced"]) == (4, 1)
    # Without the first delivery only the one after the reading moment (OUT27) is left.
    later = Asked("tedarik", "DELETE FROM stock_picking WHERE name = 'OUT24'")
    stock = await later("stock", "as_of")
    assert (stock["delivered"], stock["produced"]) == (2, 3)


async def test_rule_2_a_log_stage_is_entered_at_every_row_that_says_so() -> None:
    # LEAD-05 was open in May, lost, and is open again in June.
    assert (await Asked("musteri")("transitions", "june"))["lost > open"] == 1
    once = Asked("musteri", "DELETE FROM `tabVersion` WHERE name = 'v14'")
    assert "lost > open" not in await once("transitions", "june")
    again = Asked(
        "musteri",
        "INSERT INTO `tabVersion` VALUES ('v18', 'Opportunity', 'OPP-12', 'Lost', 'Open', "
        "'2026-06-20 10:00:00')",
    )
    assert (await again("transitions", "june"))["lost > open"] == 2


async def test_rule_2_one_log_row_is_one_entry_however_many_lines_lead_to_it() -> None:
    lines = Asked("musteri", "INSERT INTO `tabSales Order Item` VALUES ('x', 'SO-06', 'QTN-06', 1)")
    assert (await lines("inflow", "june"))["cancelled"] == 1


async def test_rule_3_a_date_only_moves_an_object_forward() -> None:
    # P008 was approved a week after its goods came: it was never waiting there.
    assert (await Asked("tedarik")("inflow", "may"))["approved"] == 3
    approved = "UPDATE purchase_order SET date_approve = '{}' WHERE name = 'P008'"
    earlier = Asked("tedarik", approved.format("2026-05-27 08:00:00"))
    assert (await earlier("inflow", "may"))["approved"] == 4
    # At the very moment it was received nothing says which came first, and it was approved;
    # an hour later that day, it was received by then.
    same = Asked("tedarik", approved.format("2026-05-29 08:00:00"))
    assert (await same("inflow", "may"))["approved"] == 4
    later = Asked("tedarik", approved.format("2026-05-29 09:00:00"))
    assert (await later("inflow", "may"))["approved"] == 3
    # The order of the stages is what "further" means.
    flow = Asked("tedarik").world.flow
    stages = [s.model_dump() for s in flow.stages]
    stages[1], stages[2] = stages[2], stages[1]
    assert (await Asked("tedarik")("inflow", "june", flow=changed(flow, stages=stages)))[
        "approved"
    ] == 2


async def test_rule_3_a_log_entry_neither_is_dropped_nor_drops_a_date() -> None:
    # "lost" is further on than "quoted", and LEAD-05 was lost before it was quoted.
    june = await Asked("musteri")("transitions", "june")
    assert (june["open > quoted"], june["quoted > ordered"]) == (3, 2)
    # LEAD-01 had paid when its opportunity was opened again: the log takes it back.
    back = Asked(
        "musteri",
        "INSERT INTO `tabVersion` VALUES ('v18', 'Opportunity', 'OPP-01', 'Lost', 'Open', "
        "'2026-06-20 10:00:00')",
    )
    stock = await back("stock", "as_of")
    assert (stock["paid"], stock["open"]) == (2, 2)


async def test_rule_4_on_equal_moments_the_stage_earlier_in_the_definition_comes_first() -> None:
    # OPP-08 was opened and lost in the same second.
    both = Asked(
        "musteri",
        "INSERT INTO `tabVersion` VALUES ('v18', 'Opportunity', 'OPP-08', 'Open', 'Lost', "
        "'2026-05-28 10:00:00')",
    )
    stock = await both("stock", "as_of")
    assert (stock.get("open", 0), stock["lost"]) == (0, 3)
    assert (await both("transitions", "may"))["open > lost"] == 2
    flow = both.world.flow
    stages = [s.model_dump() for s in flow.stages]
    lost = stages.pop(next(i for i, s in enumerate(stages) if s["id"] == "lost"))
    stock = await both("stock", "as_of", flow=changed(flow, stages=[lost, *stages]))
    assert (stock["open"], stock["lost"]) == (1, 2)


async def test_rule_4_an_object_leaves_a_stage_when_it_enters_the_next() -> None:
    asked = Asked("tedarik")
    for window, (start, end) in {
        "may": ("may_start", "june_start"),
        "june": ("june_start", "as_of"),
    }.items():
        came, went = await asked("inflow", window), await asked("outflow", window)
        before, after = await asked("stock", start), await asked("stock", end)
        for stage in (s.id for s in asked.world.flow.stages):
            change = after.get(stage, 0) - before.get(stage, 0)
            assert came.get(stage, 0) - went.get(stage, 0) == change, (window, stage)


# -- what the measures mean ------------------------------------------------------------


async def test_a_window_takes_its_start_and_not_its_end() -> None:
    asked = Asked("musteri")
    query = compiler.compile(asked.world.flow).query("inflow")
    day = {"from": "2026-05-08", "to": "2026-05-20"}  # invoiced on the first, paid on the last
    got = await ask(asked.database, query, **day)
    assert got["invoiced"] == 2 and "paid" not in got


async def test_a_measure_has_a_row_for_every_stage_somebody_stands_in() -> None:
    # INV-02 is reached through both lines of SO-03: its total is 1500, not 3000. The 900 of
    # LEAD-07, open on June 1, was billed on June 22.
    asked = Asked("musteri")
    query = compiler.compile(asked.world.flow).query("amount", "billed")
    rows = await asked.database.execute_query(query.sql, query.bind({"at": datetime(2026, 6, 1)}))
    assert {r["stage"]: float(r["amount"]) for r in rows} == {
        "new": 0, "open": 0, "ordered": 0, "invoiced": 1500, "paid": 3000, "lost": 0,
    }  # fmt: skip


async def test_the_date_it_is_late_after_is_the_earliest_on_the_way() -> None:
    # A second invoice of LEAD-03 was due before its payment: then all three were late.
    asked = Asked(
        "musteri",
        "INSERT INTO `tabSales Invoice` VALUES ('INV-04', 1, '2026-05-26', '2026-06-01', 1)",
        "INSERT INTO `tabSales Invoice Item` VALUES ('sii-5', 'INV-04', 'SO-03', 1)",
    )
    assert await asked("late", of="paid") == {"late_share": 1, "judged": 3, "undated": 0}


# -- a flow of today's states ----------------------------------------------------------


@pytest.mark.parametrize(
    "figure", ["inflow", "outflow", "transitions", "days", "late", "amount", "undated"]
)
def test_a_flow_of_today_has_no_moves_and_says_why(figure) -> None:
    compiled = compiler.compile(load_world("tedarik").flows["work-orders"])
    with pytest.raises(FlowSqlError, match=f"{figure}: .*only today's state"):
        compiled.query(figure)
    assert compiled.query("stock").moments == compiled.query("counted").moments == ()


def test_a_figure_the_definition_does_not_have_is_refused() -> None:
    compiled = compiler.compile(load_world("tedarik").flow)
    for figure, of in (("amount", "weight"), ("late", "stored"), ("amount", None)):
        with pytest.raises(FlowSqlError, match=f"{figure}.*the definition has none"):
            compiled.query(figure, of)


def test_a_query_takes_its_own_moments_and_no_others() -> None:
    compiled = compiler.compile(load_world("musteri").flow)
    now = datetime(2026, 7, 1)
    bound = compiled.query("stock").bind({"at": now})
    assert bound == {
        "at": now, "becomes_open": "Open", "becomes_lost": "Lost", "becomes_cancelled": "Cancelled",
    }  # fmt: skip
    for given in ({}, {"from": now}, {"at": now, "to": now}):
        with pytest.raises(FlowSqlError, match="it takes at"):
            compiled.query("stock").bind(given)
    with pytest.raises(FlowSqlError, match="it takes no moment, not at"):
        compiled.query("undated", "billed").bind({"at": now})
    for figure, of in (("days", None), ("late", "paid")):
        with pytest.raises(FlowSqlError, match="it takes from, to, not at"):
            compiled.query(figure, of).bind({"at": now})
    # Only what a statement names is bound: the gateway's binder refuses the rest.
    assert compiled.query("undated", "billed").bind() == {}


# -- the text --------------------------------------------------------------------------


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(("world", "name"), FLOWS)
def test_each_dialect_reads_back_what_is_written_for_it(world, name, dialect) -> None:
    flow = changed(load_world(world).flows[name], dialect=dialect)
    compiled = compiler.compile(flow)
    figures = {figure for figure, _ in compiled.queries}
    assert figures == (
        {"counted", "stock"}
        if name == "work-orders"
        else {"counted", "stock", "inflow", "outflow", "transitions", "amount", "days", "late"}
        | ({"undated"} if name == "lead-to-payment" else set())
    )
    now = datetime(2026, 7, 1)
    for query in compiled.queries.values():
        values = query.bind(dict.fromkeys(query.moments, now))
        sql, bound = bind_named_params(query.sql, values, ENGINE_OF[dialect])
        (tree,) = sqlglot.parse(sql.replace("%s", "?"), dialect=dialect)
        assert isinstance(tree, exp.Query)
        assert set(bound) == set(values.values())
        assert not re.search(r"\b(20\d\d|Open|Lost|Cancelled)\b", query.sql)
        for moment in query.moments:
            assert f":{moment}" in query.sql


def test_the_median_is_written_as_each_engine_has_it() -> None:
    flow = load_world("tedarik").flow
    said = {
        d: " ".join(compiler.compile(changed(flow, dialect=d)).query("days").sql.split())
        for d in DIALECTS
    }
    assert "PERCENTILE_CONT(0.5) WITHIN GROUP" in said["postgres"]
    assert "EXTRACT(EPOCH FROM left_at - entered) / 86400" in said["postgres"]
    assert "PERCENTILE" not in said["mysql"] and "TIMESTAMPDIFF(SECOND, " in said["mysql"]
    assert "DATEDIFF_BIG(SECOND, " in said["tsql"] and " OVER (PARTITION BY" in said["tsql"]
    assert "CAST(left_at AS DATE) - CAST(entered AS DATE)" in said["oracle"]


def test_a_name_the_database_reports_is_quoted() -> None:
    sql = compiler.compile(load_world("musteri").flow).query("stock").sql
    assert "`tabSales Order Item` AS" in sql and ".`prevdoc_docname`" in sql
    flow = load_world("tedarik").flows["work-orders"]
    hostile = changed(flow, objects__workorder__table='x"; DROP TABLE users; --')
    assert 'FROM "x""; DROP TABLE users; --" AS x' in compiler.compile(hostile).query("stock").sql


@pytest.mark.parametrize("name", ["it's", "a :at", "a:b :c"])
def test_a_name_the_binder_would_misread_is_refused(name) -> None:
    flow = load_world("tedarik").flows["work-orders"]
    with pytest.raises(FlowSqlError, match="cannot be told from a value"):
        compiler.compile(changed(flow, objects__workorder__table=name))


def test_a_log_value_is_never_text_whatever_it_holds() -> None:
    flow = load_world("musteri").flow
    stages = [s.model_dump() for s in flow.stages]
    stages[1]["becomes"] = "x' OR 'a'='a\\"
    query = compiler.compile(changed(flow, stages=stages)).query("stock")
    assert "OR 'a'" not in query.sql and query.values["becomes_open"] == "x' OR 'a'='a\\"


# -- expressions, held to the profile's own list ---------------------------------------


def _with(dialect: str, place: str, expression: str) -> Flow:
    counts = [{"expr": expression}] if place == "objects.thing.counts[0]" else []
    stage = {"id": "here", "object": "thing", "kind": "snapshots", "where": "state = 1"}
    if place == "stages.here.where":
        stage["where"] = expression
    measure = {"object": "thing", "expr": "amount", "unit": "currency"}
    if place.startswith("measures"):
        measure[place.rsplit(".", 1)[-1]] = expression
    return Flow.model_validate(
        {
            "format": "truejoin-flow/0",
            "name": "things",
            "dialect": dialect,
            "follows": "thing",
            "objects": {"thing": {"table": "things", "key": "id", "counts": counts}},
            "stages": [stage],
            "measures": {"amount": measure},
        }
    )


PLACES = (
    "objects.thing.counts[0]", "stages.here.where", "measures.amount.expr", "measures.amount.unit",
)  # fmt: skip
#: As the dataset compiler's, where a flow's column stands bare. Two are about the alias itself
#: and are below; an empty expression is already refused by the model.
BARE = [
    (dialect, expression.replace("l.", ""), said)
    for dialect, expression, said in ATTACKS
    if expression.strip() and "alias" not in said and expression != "l.*"
]


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize(("dialect", "expression", "said"), BARE)
def test_what_a_profile_may_not_say_a_flow_may_not(place, dialect, expression, said) -> None:
    with pytest.raises(FlowSqlError, match=f"{re.escape(place)}: .*({said})"):
        compiler.compile(_with(dialect, place, expression))


@pytest.mark.parametrize(
    "expression",
    ["x.amount", "public.l.amount", "things.amount", "l.*", "*", ":at", "amount = :at"],
)
def test_an_expression_names_only_the_columns_of_its_own_table(expression) -> None:
    with pytest.raises(FlowSqlError, match="measures.amount.expr"):
        compiler.compile(_with("postgres", "measures.amount.expr", expression))


def test_a_condition_on_a_log_is_held_too() -> None:
    flow = load_world("musteri").flow
    hostile = changed(flow, logs__order_log__counts=[{"expr": "LOAD_FILE('/etc/passwd') = 1"}])
    with pytest.raises(FlowSqlError, match=r"logs.order_log.counts\[0\]: function LOAD_FILE"):
        compiler.compile(hostile)


def test_a_bare_name_is_always_a_column_of_its_table() -> None:
    # Oracle's USER is the account when bare, and a column once its table is before it.
    flow = _with("oracle", "stages.here.where", "USER = 'SYS'")
    assert "x.USER = 'SYS'" in compiler.compile(flow).query("stock").sql
    with pytest.raises(FlowSqlError, match="has no column 'USER'"):
        compiler.compile(flow, {"things": TableFacts(frozenset({"id", "amount", "currency"}))})


def test_several_conditions_are_each_in_their_own_brackets() -> None:
    flow = load_world("tedarik").flows["work-orders"]
    either = changed(
        flow, objects__workorder__counts=[{"expr": "id = 1 OR id = 2"}, {"expr": "id = 3"}]
    )
    sql = " ".join(compiler.compile(either).query("counted").sql.split())
    assert sql.endswith("WHERE ( x.id = 1 OR x.id = 2 ) AND ( x.id = 3 )")


# -- what it reads ---------------------------------------------------------------------


@pytest.mark.parametrize(("world", "name"), FLOWS)
def test_it_says_which_columns_it_needs(world, name) -> None:
    held = load_world(world)
    schema = {table: TableFacts(columns) for table, columns in held.columns.items()}
    flow = held.flows[name]
    touched = compiler.compile(flow, schema).touched
    assert touched == compiler.compile(flow).touched
    assert set(touched) == set(flow.tables)
    assert all(columns and columns <= held.columns[t] for t, columns in touched.items())
    if name == "work-orders":
        assert touched == {"mrp_workorder": {"id", "state"}}
    if name == "lead-to-payment":
        assert touched["tabVersion"] == {
            "docname", "creation", "old_value", "new_value", "ref_doctype",
        }  # fmt: skip
        assert touched["tabOpportunity"] == {
            "name", "party_name", "opportunity_amount", "currency",
        }  # fmt: skip
        assert touched["tabSales Invoice Item"] == {"parent", "sales_order", "amount"}
        assert touched["tabPayment Entry Reference"] == {
            "parent", "reference_name", "allocated_amount",
        }  # fmt: skip
        assert touched["tabSales Invoice"] == {
            "name", "docstatus", "posting_date", "due_date", "grand_total",
        }  # fmt: skip


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({"objects__order__table": "orders"}, "table 'orders' is not in the database"),
        ({"objects__order__key": "nr"}, "objects.order.key: .*no column 'nr'"),
        ({"links__receipt_of_order__match": {"order": "id"}}, "links.receipt_of_order: .*'order'"),
        (
            {"objects__order__counts": [{"expr": "stat = 1"}]},
            r"objects.order.counts\[0\]: .*'stat'",
        ),
        ({"measures__amount__unit": "money"}, "measures.amount.unit: .*'money'"),
        (
            {"links__material_of_production__share": "SUM(qty)"},
            r"links.material_of_production.share: .*'SUM\(qty\)'",
        ),
        (
            {
                "measures__sent": {
                    "object": "delivery",
                    "expr": "1",
                    "at": [{"object": "order", "column": "sent"}],
                }
            },
            "measures.sent.at: table 'purchase_order' has no column 'sent'",
        ),
        (
            {
                "late": [
                    {
                        "stage": "received",
                        "after": [
                            {"object": "order", "column": "date_planned"},
                            {"object": "order", "column": "promised"},
                        ],
                    }
                ]
            },
            "late.received: .*'promised'",
        ),
    ],
)
def test_a_name_the_database_lacks_is_refused_with_its_place(change, said) -> None:
    held = load_world("tedarik")
    schema = {table: TableFacts(columns) for table, columns in held.columns.items()}
    with pytest.raises(FlowSqlError, match=said):
        compiler.compile(changed(held.flow, **change), schema)


def test_a_share_in_a_table_of_lines_is_held_to_that_table() -> None:
    held = load_world("musteri")
    schema = {table: TableFacts(columns) for table, columns in held.columns.items()}
    data = held.flow.model_dump(by_alias=True)
    data["links"]["invoice_of_order"]["through"]["share"] = "grand_total"  # the invoice's own
    with pytest.raises(FlowSqlError, match="links.invoice_of_order.share: .*Item' has no column"):
        compiler.compile(Flow.model_validate(data), schema)
