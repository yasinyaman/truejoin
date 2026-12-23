"""Random small worlds: the compiled figures against the four rules written out in Python.

Rules as ANALIZ 5.4 writes them (ties included, as written): a dated stage is entered once,
with the first document that counts; a dated entry is dropped when a dated stage further on
was entered at or before it; a log entry at every row; in order of (moment, step)."""
import random, sys, statistics
sys.path.insert(0, "/tmp/review-a1")
from datetime import datetime, timedelta
import duckdb
from h import run
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler

FLOW = """
format: truejoin-flow/0
name: f
dialect: DIALECT
follows: t
objects:
  t: {table: t, key: id, counts: [{expr: "ok = 1"}]}
  doc: {table: doc, key: id, counts: [{expr: "ok = 1"}], via: [[doc_of_t]]}
links:
  doc_of_t: {from: doc, to: t, match: {t_id: id}}
logs:
  t_log: {table: t_log, of: t, match: {t_id: id}, at: at, old: old, new: new}
stages:
  - {id: a, object: t, kind: milestones, at: a_at}
  - {id: b, object: doc, kind: chain, at: b_at}
  - {id: c, object: t, kind: milestones, at: c_at}
  - {id: d, object: t, kind: history, log: t_log, becomes: D}
  - {id: e, object: t, kind: history, log: t_log, becomes: E}
late:
  - {stage: c, after: [{object: doc, column: due}, {object: t, column: a_at}]}
"""
T0 = datetime(2026, 6, 1)
def moment(rng):
    return None if rng.random() < 0.15 else T0 + timedelta(hours=12 * rng.randrange(0, 12))

def world(rng):
    ts = [(i, int(rng.random() < 0.85), moment(rng), moment(rng)) for i in range(1, rng.randrange(2, 8))]
    docs = [(100 + j, rng.choice([t[0] for t in ts] + [None, 999]), int(rng.random() < 0.8), moment(rng), moment(rng))
            for j in range(rng.randrange(0, 10))]
    logs = [(rng.choice([t[0] for t in ts] + [999]), moment(rng), "x", rng.choice(["D", "E", "Z"]))
            for _ in range(rng.randrange(0, 10))]
    return ts, docs, logs

def reference(ts, docs, logs, start, end):
    counting = {t[0] for t in ts if t[1]}
    firsts = {}
    for i, ok, a, c in ts:
        if ok:
            if a: firsts[i, 1] = a
            if c: firsts[i, 3] = c
    for _, t_id, ok, b, _due in docs:
        if ok and t_id in counting and b:
            firsts[t_id, 2] = min(firsts.get((t_id, 2), b), b)
    kept = {k: m for k, m in firsts.items()
            if not any(i == k[0] and s > k[1] and m2 <= m for (i, s), m2 in firsts.items())}
    entries = {(i, s, m) for (i, s), m in kept.items()}
    for t_id, at, _old, new in logs:
        if t_id in counting and at and new in ("D", "E"):
            entries.add((t_id, 4 if new == "D" else 5, at))
    name = {1: "a", 2: "b", 3: "c", 4: "d", 5: "e"}
    visits = []
    for i in counting:
        mine = sorted((m, s) for (j, s, m) in entries if j == i)
        for n, (m, s) in enumerate(mine):
            nxt = mine[n + 1] if n + 1 < len(mine) else None
            visits.append((i, name[s], m, nxt[0] if nxt else None, name[nxt[1]] if nxt else None))
    out = {}
    out["counted", None] = [(len({i for (i, s, m) in entries if m < end}),)]
    def by(rows):
        got = {}
        for key in rows: got[key] = got.get(key, 0) + 1
        return sorted((*([k] if isinstance(k, str) else k), n) for k, n in got.items())
    out["stock", None] = by([v[1] for v in visits if v[2] < end and (v[3] is None or v[3] >= end)])
    out["inflow", None] = by([v[1] for v in visits if start <= v[2] < end])
    out["outflow", None] = by([v[1] for v in visits if v[3] is not None and start <= v[3] < end])
    out["transitions", None] = by([(v[1], v[4]) for v in visits if v[3] is not None and start <= v[3] < end])
    days = {}
    for v in visits:
        if v[3] is not None and start <= v[3] < end:
            days.setdefault((v[1], v[4]), []).append((v[3] - v[2]).total_seconds() / 86400)
    out["days", None] = sorted((a, b, statistics.median(d)) for (a, b), d in days.items())
    # late into c: the earliest due of the documents that count, else the object's own a_at
    due = {}
    for i in counting:
        mine = [d[4] for d in docs if d[2] and d[1] == i and d[4]]
        own = next(t[2] for t in ts if t[0] == i)
        due[i] = min(mine) if mine else own
    judged = late = undated = 0
    for v in visits:
        if v[1] == "c" and start <= v[2] < end:
            if due[v[0]] is None: undated += 1
            else:
                judged += 1; late += v[2] > due[v[0]]
    out["late", "c"] = [(late / judged if judged else None, judged, undated)]
    return out

def close(a, b):
    if isinstance(a, (float, int)) and isinstance(b, (float, int)) and not isinstance(a, bool):
        return abs(float(a) - float(b)) < 1e-6
    return a == b

def same(got, want):
    got = [tuple(float(x) if hasattr(x, "as_tuple") else x for x in row) for row in got]
    return len(got) == len(want) and all(len(g) == len(w) and all(close(x, y) for x, y in zip(g, w)) for g, w in zip(sorted(got, key=repr), sorted(want, key=repr)))

rng = random.Random(11)
bad = 0
from collections import Counter
where = Counter()
N = int(sys.argv[1]) if len(sys.argv) > 1 else 150
compiled = {d: SqlglotFlowCompiler().compile(read_flow(FLOW.replace("DIALECT", d))) for d in ("postgres", "mysql", "tsql", "oracle")}
for trial in range(N):
    ts, docs, logs = world(rng)
    con = duckdb.connect()
    con.execute("create table t(id int, ok int, a_at timestamp, c_at timestamp)")
    con.execute("create table doc(id int, t_id int, ok int, b_at timestamp, due timestamp)")
    con.execute('create table t_log(t_id int, "at" timestamp, "old" text, "new" text)')
    if ts: con.executemany("insert into t values (?,?,?,?)", ts)
    if docs: con.executemany("insert into doc values (?,?,?,?,?)", docs)
    if logs: con.executemany("insert into t_log values (?,?,?,?)", logs)
    start = T0 + timedelta(hours=12 * rng.randrange(0, 6)); end = start + timedelta(hours=12 * rng.randrange(1, 8))
    want = reference(ts, docs, logs, start, end)
    for d, comp in compiled.items():
        for key, expected in want.items():
            q = comp.queries[key]
            try:
                got = run(con, q, d, **{"at": end, "from": start, "to": end})
            except Exception as e:
                got = [("ERR", str(e)[:100])]
            if not same(got, expected):
                bad += 1
                where[d, key] += 1
                if (d, key) == ('oracle', ('days', None)): continue
                if bad <= 6:
                    print("DIFF", trial, d, key, "\n  got ", sorted(got, key=repr), "\n  want", expected)
print(dict(where))
print("worlds", N, "x 4 dialects x", len(want), "figures; differences:", bad)
