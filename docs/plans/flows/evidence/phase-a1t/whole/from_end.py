"""Do the amounts overstate when the lines name the DOCUMENT (the `from` end) by a column two documents share?"""
import asyncio, datetime as dt
from tests.flows.adapters.test_flow_rules import reading, ruled
from tests.flows.adapters.test_same_day import Rows
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.flows.checker import FlowChecker
from truejoin.domain.flows.flow import Flow

FLOW = Flow.model_validate(dict(
    format="truejoin-flow/0", name="mine", dialect="postgres", follows="ord",
    objects=dict(ord=dict(table="ord", key="id"), pay=dict(table="pay", key="id", via=[["by_lines"]])),
    links={"by_lines": {"from": "pay", "to": "ord", "through": {"table": "ln", "from": {"pay_no": "no"}, "to": {"ord": "id"}}}},
    stages=[dict(id=x, object="ord", kind="milestones", at=f"{x}_at") for x in ("opened", "sent")],
    measures={"paid": dict(object="pay", expr="amount", at=[dict(object="pay", column="on_day")])},
))
BASE = (
    "CREATE TABLE ord (id INTEGER, opened_at TIMESTAMP, sent_at TIMESTAMP)",
    "INSERT INTO ord VALUES (1, '2026-03-01 09:00', NULL)",
    "INSERT INTO ord VALUES (2, '2026-03-01 09:00', '2026-03-02 09:00')",
    "CREATE TABLE pay (id INTEGER, no INTEGER, amount NUMERIC(12,2), on_day TIMESTAMP)",
    "INSERT INTO pay VALUES (1, 5, 100, '2026-03-03')",
    "INSERT INTO pay VALUES (2, 5, 200, '2026-03-03')",   # the same number as payment 1
    "CREATE TABLE ln (pay_no INTEGER, ord INTEGER)",
)
CASES = {
    # By hand: the table holds 300. Whatever the reading, no more than 300 may be given in all.
    "one line: number 5 -> order 1": ("INSERT INTO ln VALUES (5, 1)",),
    "two lines: number 5 -> orders 1 and 2": ("INSERT INTO ln VALUES (5, 1)", "INSERT INTO ln VALUES (5, 2)"),
}
async def main():
    for name, lines in CASES.items():
        rows = Rows((*BASE, *lines), ("ord", "pay", "ln"))
        for shared in ("by_line", "equal"):
            flow = ruled(FLOW, shared=shared)
            got = set()
            for dialect in DIALECTS:
                q = SqlglotFlowCompiler().compile(changed(flow, dialect=dialect)).query("amount", "paid")
                r = await reading(rows, dialect).execute_query(q.sql, q.bind({"at": dt.datetime(2026, 4, 1)}))
                got.add(tuple(sorted((str(list(x.values())[0]), float(list(x.values())[1] or 0)) for x in r)))
            report = await FlowChecker(SqlglotFlowCheckCompiler()).check(flow, reading(rows, "postgres"), at=dt.datetime(2026, 4, 1), offset_minutes=0)
            said = [(r.name, str(r.outcome), r.message[:90]) for r in report.results if r.name in ("lines_name_one", "nobodys")]
            total = sum(v for _, v in next(iter(got)))
            print(f"{name} [{shared}]: {len(got)} reading(s) {dict(next(iter(got)))}; given in all {total:g} of 300; {said}")
asyncio.run(main())
