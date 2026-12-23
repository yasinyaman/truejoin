"""Lines name the ORDER by a number two orders share: what is given, and what the new check says."""
import asyncio, datetime as dt
from tests.flows.adapters.test_flow_rules import reading, ruled
from tests.flows.adapters.test_same_day import Rows
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.application.flows.checker import FlowChecker
from truejoin.domain.flows.checks import blocking
from truejoin.domain.flows.flow import Flow

FLOW = Flow.model_validate(dict(
    format="truejoin-flow/0", name="mine", dialect="postgres", follows="ord",
    objects=dict(ord=dict(table="ord", key="id", counts=[dict(expr="live = 1")]), pay=dict(table="pay", key="id", via=[["by_lines"]])),
    links={"by_lines": {"from": "pay", "to": "ord", "through": {"table": "ln", "from": {"pay": "id"}, "to": {"ord_no": "no"}}}},
    stages=[dict(id=x, object="ord", kind="milestones", at=f"{x}_at") for x in ("opened", "sent")],
    measures={"paid": dict(object="pay", expr="amount", at=[dict(object="pay", column="on_day")])},
))
def rows(live2):
    return Rows((
        "CREATE TABLE ord (id INTEGER, no INTEGER, live INTEGER, opened_at TIMESTAMP, sent_at TIMESTAMP)",
        "INSERT INTO ord VALUES (1, 9, 1, '2026-03-01 09:00', NULL)",
        f"INSERT INTO ord VALUES (2, 9, {live2}, '2026-03-01 09:00', '2026-03-02 09:00')",   # the same number as order 1
        "CREATE TABLE pay (id INTEGER, amount NUMERIC(12,2), on_day TIMESTAMP)",
        "INSERT INTO pay VALUES (1, 640, '2026-03-03')",
        "CREATE TABLE ln (pay INTEGER, ord_no INTEGER)",
        "INSERT INTO ln VALUES (1, 9)",
    ), ("ord", "pay", "ln"))
# By hand: 640 in the table. Both count: each is given 640 (1280 of 640), which the check has to stop.
# Order 2 cancelled: 640 to order 1 (opened), nothing to stop.
async def main():
    for label, live2 in (("both orders count", 1), ("order 2 does not count", 0)):
        for shared in ("by_line", "equal"):
            flow = ruled(FLOW, shared=shared); got = set()
            for dialect in DIALECTS:
                q = SqlglotFlowCompiler().compile(changed(flow, dialect=dialect)).query("amount", "paid")
                r = await reading(rows(live2), dialect).execute_query(q.sql, q.bind({"at": dt.datetime(2026, 4, 1)}))
                got.add(tuple(sorted((str(list(x.values())[0]), float(list(x.values())[1] or 0)) for x in r)))
            report = await FlowChecker(SqlglotFlowCheckCompiler()).check(flow, reading(rows(live2), "postgres"), at=dt.datetime(2026, 4, 1), offset_minutes=0)
            said = [(r.name, str(r.outcome), r.message[:120]) for r in report.results if r.name == "lines_name_one"]
            stops = sorted({r.name for r in blocking(report, frozenset())})
            print(f"{label} [{shared}]: {len(got)} reading(s) {dict(next(iter(got)))} of 640; stops {stops}; {said}")
asyncio.run(main())
