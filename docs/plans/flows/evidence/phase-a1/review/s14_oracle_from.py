"""In the Oracle and T-SQL text of the fixtures' flows: a SELECT with no FROM (Oracle before 23c
needs FROM dual), a boolean used as a value, LIMIT/TOP oddities."""
import sys
sys.path.insert(0, "/home/claude/truejoin")
import sqlglot
from sqlglot import exp
from tests.flows.support import load_world
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
found = 0
for world in ("tedarik", "musteri"):
    for name, flow in load_world(world).flows.items():
        for dialect in ("oracle", "tsql"):
            f = flow.model_copy(update={"dialect": dialect})
            queries = {**SqlglotFlowCompiler().compile(f).queries, **SqlglotFlowCheckCompiler().compile(f).queries}
            for key, q in queries.items():
                tree = sqlglot.parse_one(q.sql.replace(":", "p_"), dialect=dialect)
                for select in tree.find_all(exp.Select):
                    if select.args.get("from") is None and select.args.get("from_") is None:
                        found += 1; print(dialect, name, key, "SELECT without FROM:", select.sql(dialect=dialect)[:80])
print("statements with a FROM-less SELECT:", found)
