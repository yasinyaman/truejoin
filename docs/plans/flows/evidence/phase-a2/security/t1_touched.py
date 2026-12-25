"""Point 1: what a mask is judged by (`touched`) against every column of the source's tables that the new
statements name, by this script's own reading.   PYTHONPATH=. .venv/bin/python t1_touched.py > t1.txt"""
import re, sqlglot
from sqlglot import exp
from tests.flows.adapters.test_places import PLACES
from tests.flows.adapters.test_sqlglot_flow import changed
from tests.flows.support import load_world
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
C, judged, missing, stage_differs, cols = SqlglotFlowCompiler(), 0, [], 0, 0
RULES = [{}, {"entry": "last", "backdated": "kept", "days": "calendar", "due_day": "end", "grace_days": 7, "shared": "equal"}]
for w, goal in (("tedarik", "delivered"), ("musteri", "paid")):
    world = load_world(w)
    for f in world.flows.values():
        for d in ("postgres", "mysql", "tsql", "oracle"):
            for r in RULES if f is world.flow else RULES[:1]:
                raw = f.model_dump(by_alias=True)
                if f is world.flow:
                    of = {s: p for p, ss in PLACES[w].items() for s in ss}; raw["goal"] = goal
                    for s in raw["stages"]: s["place"] = of.get(s["id"])
                g = changed(type(f).model_validate(raw), dialect=d, rules=r)
                both = {by: C.compile(g, by=by) for by in ("stage", "place")}; stage_differs += both["stage"].touched != both["place"].touched
                sqls = [q.sql for c in both.values() for q in (*c.queries.values(), c.whole.query)]
                if not both["stage"].without: sqls += [C.history(g, n, by).query.sql for n in (1, 3) for by in ("stage", "place")]
                for sql in sqls:
                    tree = sqlglot.parse_one(re.sub(r"(?<![\w:]):([a-z_]\w*)", "'2026-01-01'", sql), dialect=d); judged += 1
                    for select in tree.find_all(exp.Select):
                        own = {j.this.alias_or_name: j.this.name for j in [select.args.get("from_") or select.args.get("from"), *(select.args.get("joins") or [])] if j is not None and isinstance(j.this, exp.Table) and j.this.name in g.tables}
                        for col in select.find_all(exp.Column):
                            cols += col.table in own
                            if col.table in own and col.name not in both["stage"].touched[own[col.table]]: missing.append((w, d, own[col.table], col.name))
print(judged, "statements judged,", cols, "columns of source tables in them; columns read and not in `touched`:", len(missing), sorted(set(missing))[:5], "| views whose `touched` differ:", stage_differs)
