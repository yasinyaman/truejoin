"""own_world.py in the four dialects as DuckDB reads them, and on PostgreSQL 16 (rev_own_8871): the one statement and
the history against a statement a figure, by stage and by place, with the default and with other rules.
    PYTHONPATH=. .venv/bin/python <this>"""
import asyncio, itertools, sys, traceback
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import asyncpg, duckdb
from own_world import STATEMENTS, definition
from tests.flows.support import BindingDuckDb, speaking, whole_as_apart, history_as_apart
from truejoin.adapters.outbound.db.params import bind_named_params
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.domain.flows.flow import Flow
from truejoin.domain.flows.windows import windows_back
RULES = [{}, dict(entry="last"), dict(backdated="kept"), dict(days="calendar"), dict(due_day="end", grace_days=1), dict(shared="equal"),
         dict(entry="last", backdated="kept", days="calendar", due_day="end", grace_days=2, shared="equal")]
W = dict(at="2026-07-01T00:00:00", to="2026-07-01T00:00:00", **{"from": "2026-06-01T00:00:00"})
class Pg:
    def __init__(s, c): s.c = c
    async def execute_query(s, q, p=None):
        sql, vals = bind_named_params(q, p, "postgresql"); return [dict(r) for r in await s.c.fetch(sql, *vals)]
async def main():
    pg = await asyncpg.connect(host="127.0.0.1", port=5544, user="flows", password="flows", database="rev_own_8871")
    held = failed = 0
    for engine in ("postgres", "mysql", "tsql", "oracle", "PG16"):
        dialect = "postgres" if engine == "PG16" else engine
        for rules, by in itertools.product(RULES, ("stage", "place")):
            flow = Flow.model_validate(definition(dialect, rules=rules))
            if engine == "PG16": db = Pg(pg)
            else:
                con = duckdb.connect()
                for s in STATEMENTS: con.execute(s.replace(' at TIMESTAMP', ' "at" TIMESTAMP'))
                db = BindingDuckDb.__new__(BindingDuckDb); db._connection = con; db.asked = []; db.dialect = dialect; speaking(db, dialect)
            try:
                held += await whole_as_apart(db, SqlglotFlowCompiler().compile(flow, by=by), **W)
                for unit, every, count in (("days", 7, 8), ("months", 1, 4), ("days", 1, 10)):
                    held += await history_as_apart(db, flow, windows_back(datetime(2026, 7, 1), count, every, unit), by)
            except Exception as e:
                failed += 1; print("FAILED", engine, rules, by, type(e).__name__, str(e)[:300])
    print(held, "rows the same;", failed, "cases failed")
asyncio.run(main())
