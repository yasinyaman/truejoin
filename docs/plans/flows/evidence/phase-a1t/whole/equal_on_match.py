"""Finding R1, with numbers of my own: one payment whose reference three orders carry."""
import asyncio, datetime as dt
from tests.flows.adapters.test_flow_rules import reading, ruled
from tests.flows.adapters.test_same_day import Rows, Told
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from truejoin.domain.flows.flow import Flow
from truejoin.application.flows.checker import FlowChecker
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler

STAGES = [dict(id=x, object="ord", kind="milestones", at=f"{x}_at") for x in ("opened", "sent")]
FLOW = Flow.model_validate(dict(
    format="truejoin-flow/0", name="mine", dialect="postgres", follows="ord",
    objects=dict(ord=dict(table="ord", key="id"), pay=dict(table="pay", key="id", via=[["by_ref"]])),
    links={"by_ref": {"from": "pay", "to": "ord", "match": {"ref": "ref"}}},
    stages=STAGES,
    measures={"paid": dict(object="pay", expr="amount", at=[dict(object="pay", column="on_day")])},
))
ROWS = Rows((
    "CREATE TABLE ord (id INTEGER, ref INTEGER, opened_at TIMESTAMP, sent_at TIMESTAMP)",
    "INSERT INTO ord VALUES (1, 4, '2026-03-01 09:00', NULL)",
    "INSERT INTO ord VALUES (2, 4, '2026-03-01 09:00', NULL)",
    "INSERT INTO ord VALUES (3, 4, '2026-03-01 09:00', '2026-03-02 09:00')",
    "INSERT INTO ord VALUES (4, 5, '2026-03-01 09:00', NULL)",
    "CREATE TABLE pay (id INTEGER, amount NUMERIC(12,2), on_day TIMESTAMP, ref INTEGER)",
    "INSERT INTO pay VALUES (1, 900, '2026-03-03', 4)",
    "INSERT INTO pay VALUES (2, 50, '2026-03-03', 5)",
), ("ord", "pay"))
# By hand: 950 was paid in all. Divided evenly, the three orders of reference 4 get 300 each:
# opened 300 + 300 + 50 = 650, sent 300.
HAND = {"opened": 650, "sent": 300}

async def main() -> None:
    for shared in ("by_line", "equal"):
        flow = ruled(FLOW, shared=shared)
        for dialect in DIALECTS:
            told = Told(reading(ROWS, dialect), changed(flow, dialect=dialect))
            q = told.compiled.query("amount", "paid")
            rows = await told.database.execute_query(q.sql, q.bind({"at": dt.datetime(2026, 4, 1)}))
            got = {str(list(r.values())[0]): float(list(r.values())[1] or 0) for r in rows}
            print(f"{shared:8} {dialect:9} {got}")
        report = await FlowChecker(SqlglotFlowCheckCompiler()).check(
            flow, reading(ROWS, "postgres"), at=dt.datetime(2026, 4, 1), offset_minutes=0)
        print(f"{shared:8} checks:", [(r.name, str(r.outcome), r.message[:110]) for r in report.results
                                       if r.name in ("link_fans", "nobodys")], "stops:", [s.name for s in report.stops])
    print("by hand, divided evenly:", HAND, "| in the table: 950")
asyncio.run(main())
