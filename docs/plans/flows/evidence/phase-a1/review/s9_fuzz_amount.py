"""Random small worlds: a divided measure against the division written out in Python.

Each line weighs its share over all the lines of its document; a line to a record that does
not count (or to none) gives its part to nobody; a document counts from its date."""
import random, sys
sys.path.insert(0, "/tmp/review-a1")
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import duckdb
from h import run
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler

FLOW = """
format: truejoin-flow/0
name: f
dialect: DIALECT
follows: t
objects:
  t: {table: t, key: id, counts: [{expr: "ok = 1"}]}
  doc: {table: doc, key: id, counts: [{expr: "ok = 1"}], via: [[doc_of_t]]}
links:
  doc_of_t: {from: doc, to: t, through: {table: line, from: {doc_id: id}, to: {t_id: id}, share: w}}
stages:
  - {id: a, object: t, kind: milestones, at: a_at}
  - {id: b, object: doc, kind: chain, at: d_at}
measures:
  billed: {object: doc, expr: total, at: [{object: doc, column: d_at}, {object: t, column: a_at}]}
"""
T0 = datetime(2026, 6, 1)
def moment(rng, none=0.15):
    return None if rng.random() < none else T0 + timedelta(days=rng.randrange(0, 10))
rng = random.Random(5)
N = int(sys.argv[1]) if len(sys.argv) > 1 else 120
figs = {d: SqlglotFlowCompiler().compile(read_flow(FLOW.replace("DIALECT", d))) for d in ("postgres", "mysql", "tsql", "oracle")}
chks = {d: SqlglotFlowCheckCompiler().compile(read_flow(FLOW.replace("DIALECT", d))) for d in figs}
where = Counter(); shown = 0
for trial in range(N):
    ts = [(i, int(rng.random() < 0.85), moment(rng, 0.1)) for i in range(1, rng.randrange(2, 6))]
    docs = [(100 + j, int(rng.random() < 0.85), moment(rng, 0.25), rng.choice([100, 250, 999, -40, 0, None])) for j in range(rng.randrange(1, 6))]
    lines = [(rng.choice([d[0] for d in docs]), rng.choice([t[0] for t in ts] + [None, 77]), rng.choice([1, 2, 3, 5, 0, None, 4]))
             for _ in range(rng.randrange(0, 12))]
    at = T0 + timedelta(days=rng.randrange(1, 12))
    con = duckdb.connect()
    con.execute("create table t(id int, ok int, a_at timestamp)")
    con.execute("create table doc(id int, ok int, d_at timestamp, total decimal(12,2))")
    con.execute("create table line(doc_id int, t_id int, w decimal(12,2))")
    con.executemany("insert into t values (?,?,?)", ts); con.executemany("insert into doc values (?,?,?,?)", docs)
    if lines: con.executemany("insert into line values (?,?,?)", lines)
    # -- by the rules, in Python
    counting = {t[0]: t[2] for t in ts if t[1]}
    weight = defaultdict(float)
    for d, _t, w in lines: weight[d] += float(w or 0)
    parts = defaultdict(list)   # doc -> [(t, part or None)]
    for d, t, w in lines:
        if t in counting:
            parts[d].append((t, None if w is None or not weight[d] else float(w) / weight[d]))
    dated = {}
    for d, ok, d_at, total in docs:
        if ok and parts[d]:
            own = d_at
            dated[d] = own if own is not None else min([counting[t] for t, _ in parts[d] if counting[t]], default=None)
    totals = defaultdict(lambda: None)
    for d, ok, d_at, total in docs:
        if ok and parts[d] and dated[d] is not None and dated[d] < at:
            for t, part in parts[d]:
                if part is not None and total is not None:
                    totals[t] = (totals[t] or 0.0) + float(total) * part
    # where each t stands at `at`: a, then b from the first document that counts and is dated
    firsts = {}
    for t, a in counting.items():
        if a: firsts[t, 1] = a
    for d, ok, d_at, total in docs:
        if ok and d_at:
            for t, _ in parts[d]:
                firsts[t, 2] = min(firsts.get((t, 2), d_at), d_at)
    kept = {k: m for k, m in firsts.items() if not any(i == k[0] and s > k[1] and m2 <= m for (i, s), m2 in firsts.items())}
    stands = {}
    for t in counting:
        mine = sorted((m, s) for (i, s), m in kept.items() if i == t and m < at)
        if mine: stands[t] = "ab"[mine[-1][1] - 1]
    amount, about = defaultdict(float), defaultdict(int)
    for t, stage in stands.items():
        amount[stage] += totals[t] or 0.0
        about[stage] += totals[t] is not None
    want_amount = sorted((s, round(amount[s], 6), about[s]) for s in set(stands.values()))
    want_undated = [(sum(1 for d in dated.values() if d is None),)]
    whole = sum(abs(float(d[3])) for d in docs if d[1] and d[3] is not None)
    given = defaultdict(float); any_part = set()
    for d, ok, d_at, total in docs:
        if ok and total is not None:
            for t, part in parts[d]:
                if part is not None: given[d] += float(total) * part
    nobodys = sum(max(0.0, abs(float(d[3])) - abs(given[d[0]])) for d in docs if d[1] and d[3] is not None)
    for dialect in figs:
        got_amount = sorted((s, round(float(a), 6), n) for s, a, n in run(con, figs[dialect].queries["amount", "billed"], dialect, at=at))
        got_undated = run(con, figs[dialect].queries["undated", "billed"], dialect)
        got_nobody = run(con, chks[dialect].queries["nobodys", "billed"], dialect)
        for name, got, want in (("amount", got_amount, want_amount), ("undated", got_undated, want_undated)):
            ok = len(got) == len(want) and all(g[0] == w[0] and all(abs(float(x) - float(y)) < 1e-4 for x, y in zip(g[1:], w[1:])) for g, w in zip(got, want)) if name == "amount" else got == want
            if not ok:
                where[dialect, name] += 1
                if shown < 5: shown += 1; print("DIFF", trial, dialect, name, "\n  got ", got, "\n  want", want)
        (n, w), = got_nobody
        if abs(float(n) - nobodys) > 1e-4 or abs(float(w) - whole) > 1e-4:
            where[dialect, "nobodys"] += 1
            if shown < 5: shown += 1; print("DIFF", trial, dialect, "nobodys", (float(n), float(w)), "want", (nobodys, whole))
print(dict(where)); print("worlds", N, "differences", sum(where.values()))
