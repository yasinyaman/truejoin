"""Point 3: the allow list's attack inputs in every place an expression may stand, in flows that say
places and a goal, through every NEW statement: each view, the one statement of a whole read, and a
history. What is accepted is parsed again here, by this script's own reading: which tables, any raw
mark of the attack, and which :names it takes.

    PYTHONPATH=. .venv/bin/python v1_attacks.py postgres,mysql,tsql,oracle > v1.txt
"""
import collections, logging, re, sys, time
import sqlglot
from sqlglot import exp
from sqlglot.tokens import TokenType
from tests.dashboards.adapters.test_allow_list import MORE, PAYLOADS, WORKING, smuggling
from tests.flows.adapters.test_places import PLACES
from tests.flows.adapters.test_sqlglot_flow import BARE, changed
from tests.flows.support import load_world
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.ports.flow_sql import FlowSqlError

logging.disable(50)
def placed(world, goal):
    raw = load_world(world).flow.model_dump(by_alias=True)
    of = {s: p for p, ss in PLACES[world].items() for s in ss}
    for s in raw["stages"]: s["place"] = of.get(s["id"])
    raw["goal"] = goal
    return type(load_world(world).flow).model_validate(raw)
SUP, LEAD = placed("tedarik", "delivered"), placed("musteri", "paid")
RULES = [{}, {"entry": "last", "backdated": "kept", "days": "calendar", "due_day": "end", "grace_days": 7, "shared": "equal"}]
P = {**PAYLOADS, **MORE, "working": WORKING, "sleep": smuggling("(SELECT COUNT(*) FROM pg_sleep(3)) > 0"),
     "sub": "(SELECT COUNT(*) FROM res_users) > 0", "mark-at": ":at IS NULL", "mark-to0": ":to_0 IS NULL",
     "mark-from0": ":from_0 IS NULL", "mark-becomes": ":becomes_open IS NULL", "own-other": "EXISTS (SELECT 1 FROM stock_move)",
     "step": "EXISTS (SELECT 1 FROM tj_entries)", "step-col": "tj_entries.id IS NULL", "step-moments": "(SELECT MAX(turn) FROM tj_moments) > 0"}
def at(place, d, e, r):
    if place == "log": return changed(LEAD, dialect=d, logs__order_log__counts=[{"expr": e}], rules=r)
    if place == "count": return changed(SUP, dialect=d, objects__order__counts=[{"expr": e}], rules=r)
    if place == "expr": return changed(SUP, dialect=d, measures__amount__expr=e, rules=r)
    return changed(LEAD, dialect=d, measures__amount__unit=e, rules=r)
C, tot, bad, acc, refusals = SqlglotFlowCompiler(), collections.Counter(), [], collections.defaultdict(set), collections.Counter()
seen, t0 = set(), time.time()
for d in sys.argv[1].split(","):
    texts = {**P, **{f"bare{i}": x for i, (dd, x, _) in enumerate(BARE) if dd == d}}
    for place in ("log", "count", "expr", "unit"):
        for name, e in texts.items():
            for r in RULES:
                verdicts = {}
                flow = at(place, d, e, r)
                for way in ("stage", "place", "past-stage", "past-place"):
                    tot["compiled"] += 1
                    try:
                        if way.startswith("past"): qs = [C.history(flow, 3, way[5:]).query]
                        else:
                            c = C.compile(flow, by=way); qs = [*c.queries.values(), c.whole.query]
                    except FlowSqlError as x:
                        verdicts[way] = "no"
                        if "SELECT" in str(x): refusals[str(x)[:120]] += 1
                        continue
                    except Exception as x: bad.append((d, place, name, way, type(x).__name__, str(x)[:90])); continue
                    verdicts[way] = "yes"; acc[d].add(name)
                    for q in qs:
                        if q.sql in seen: continue
                        seen.add(q.sql); tot["statements judged"] += 1
                        marks = set(re.findall(r"(?<![\w:]):([a-z_]\w*)", re.sub(r"'(?:[^']|'')*'", "''", q.sql)))
                        tree = sqlglot.parse(re.sub(r"(?<![\w:]):([a-z_]\w*)", "'2026-01-01'", q.sql), dialect=d)
                        if len(tree) != 1: bad.append((d, place, name, way, "not one statement")); continue
                        ctes = {x.alias for x in tree[0].find_all(exp.CTE)}
                        other = {x.name for x in tree[0].find_all(exp.Table)} - ctes - set(flow.tables) - ({"DUAL"} if d == "oracle" else set())
                        raw = any(k.text.upper() == "PWN" and k.token_type not in (TokenType.STRING, TokenType.IDENTIFIER) for k in sqlglot.tokenize(q.sql, read=d))
                        if other or raw or marks - {*q.moments, *q.values}: bad.append((d, place, name, way, other, raw, marks - {*q.moments, *q.values}))
                if len(set(verdicts.values())) > 1: bad.append((d, place, name, "the views do not agree", verdicts))
    print(d, dict(tot), f"{time.time()-t0:.0f}s", "bad", len(bad), bad[:5], "\n  accepted inputs:", sorted(acc[d]), flush=True)
print("refusals that hold SQL:", dict(refusals.most_common(5)))
