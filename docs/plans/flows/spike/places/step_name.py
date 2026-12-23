"""A table called as one of the compiler's steps: is a figure wrong? (the developer agent's finding)"""
import asyncio

from tests.flows.adapters.test_flow_rules import reading
from tests.flows.adapters.test_same_day import Rows
from tests.flows.support import ask
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.domain.flows.flow import Flow


def flow(table: str) -> Flow:
    return Flow.model_validate(dict(
        format="truejoin-flow/0", name="t", dialect="postgres", follows="rec",
        objects=dict(rec=dict(table=table, key="id")),
        stages=[dict(id=x, object="rec", kind="milestones", at=f"{x}_at") for x in "ab"],
        measures=dict(n=dict(object="rec", expr="1")),
    ))


async def main() -> None:
    for table in ("clinic", "visits", "entries", "documents", "totals", "dated", "firsts", "kept", "still_in", "stands_at", "in_turn", "moves"):
        rows = Rows((
            f"CREATE TABLE {table} (id INTEGER, a_at TIMESTAMP, b_at TIMESTAMP)",
            f"INSERT INTO {table} VALUES (1, TIMESTAMP '2026-03-01 10:00', TIMESTAMP '2026-03-05 10:00')",
            f"INSERT INTO {table} VALUES (2, TIMESTAMP '2026-03-02 10:00', NULL)",
        ), (table,))
        try:
            queries = SqlglotFlowCompiler().compile(flow(table)).queries
            db = reading(rows, "postgres")
            got = {}
            for (figure, of), q in queries.items():
                if q.moments == ("at",):
                    got[figure] = {k: float(v) for k, v in (await ask(db, q, at="2026-04-01 00:00:00")).items() if v}
            print(f"{table:<10} amount {got.get('amount')}  stock {got.get('stock')}  counted {got.get('counted')}")
        except Exception as error:  # noqa: BLE001
            print(f"{table:<10} {type(error).__name__}: {str(error)[:110]}")


asyncio.run(main())
