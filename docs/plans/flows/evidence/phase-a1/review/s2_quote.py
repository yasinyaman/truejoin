"""A string literal with an apostrophe in a condition, per dialect, then the gateway's binder."""
import sys
sys.path.insert(0, "/tmp/review-a1")
from datetime import datetime
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.db.params import bind_named_params
FLOW = """
format: truejoin-flow/0
name: orders
dialect: DIALECT
follows: order
objects:
  order: {table: orders, key: id, counts: [{expr: "state <> 'won''t ship'"}]}
logs:
  order_log: {table: order_log, of: order, match: {order_id: id}, at: changed_at, old: old_state, new: new_state}
stages:
  - {id: placed, object: order, kind: milestones, at: ordered_at}
  - {id: closed, object: order, kind: history, log: order_log, becomes: Closed}
"""
ENGINE = {"postgres": "postgresql", "mysql": "mysql", "tsql": "mssql", "oracle": "oracle"}
for d in ("postgres", "mysql", "tsql", "oracle"):
    c = SqlglotFlowCompiler().compile(read_flow(FLOW.replace("DIALECT", d)))
    q = c.query("stock")
    line = next(l for l in q.sql.splitlines() if "ship" in l)
    try:
        sql, values = bind_named_params(q.sql, q.bind({"at": datetime(2026, 7, 1)}), ENGINE[d])
        print(d, "|", line.strip(), "| bound", len(values), "values")
    except Exception as e:
        print(d, "|", line.strip(), "| BINDER:", type(e).__name__, e)
