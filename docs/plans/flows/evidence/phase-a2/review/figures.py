"""The figures of own_world.py over HTTP against HAND, and each history against /metrics of its windows.
    .venv/bin/python figures.py [port]      (serve_own.py --port 8871 --extra has to be running)"""
import json, sys, urllib.request, urllib.parse, itertools
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from own_world import HAND, HAND_PAST, WINDOW
PORT = sys.argv[1] if len(sys.argv) > 1 else "8871"
def get(path, key="sample-screen-admin", **q):
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/v1/flows/{path}?{urllib.parse.urlencode(q)}", headers={"X-API-Key": key})
    try:
        with urllib.request.urlopen(r) as a: return a.status, json.load(a)
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())
v = lambda f: f["value"]; bad = 0; n = 0
def same(what, got, want):
    global bad, n
    n += 1
    ok = got == want if not isinstance(want, float) else abs(got - want) < 1e-4
    if not ok: bad += 1; print("DIFFERS", what, "got", got, "by hand", want)
for by, hand in HAND.items():
    s, m = get("own/metrics", database="own", by=by, **{"from": WINDOW[0], "to": WINDOW[1]})
    assert s == 200, m
    same("counted", v(m["counted"]), hand["counted"])
    for f in ("stock", "inflow", "outflow"): same((by, f), {k: v(x) for k, x in m[f].items()}, hand[f])
    same((by, "order"), list(m["stock"]), list(hand["stock"]))
    same((by, "moves"), [(t["from"], t["to"], v(t["objects"])) for t in m["transitions"]] and {(t["from"], t["to"]): v(t["objects"]) for t in m["transitions"]}, {k: x[0] for k, x in hand["transitions"].items()})
    for t in m["transitions"]: same((by, "days", t["from"], t["to"]), v(t["median_days"]), float(hand["transitions"][t["from"], t["to"]][1]))
    for k in ("amount", "paid"): same((by, k), {a: v(x) for a, x in m["measures"][k]["amount"].items()}, hand[k])
    same((by, "undated"), v(m["measures"]["paid"]["undated"]), hand["paid_undated"])
    l = m["late"]["delivered"]; same((by, "late"), (v(l["share"]), v(l["judged"]), v(l["undated"])), hand["late"]["delivered"])
    same((by, "goal"), "goal" in m, "goal" in hand)
    if "goal" in hand:
        g = m["goal"]; same("goal", {"stage": g["stage"], "reached": v(g["reached"]), "waiting": {k: v(x) for k, x in g["waiting"].items()}}, hand["goal"])
    s, h = get("own/history", database="own", by=by, to="2026-07-01T00:00:00")
    p = [x for x in h["moments"] if x["to"] == "2026-06-10T00:00:00"][0]
    same((by, "past"), {"counted": v(p["counted"]), "stock": {k: v(x) for k, x in p["stock"].items()}, "inflow": {k: v(x) for k, x in p["inflow"].items()}}, HAND_PAST[by])
print("by hand:", n, "compared,", bad, "differ")
n = bad = 0
CASES = [dict(to="2026-07-01T00:00:00", unit="days", every=1, count=53), dict(to="2026-07-31T10:00:00", unit="months", every=1, count=8),
 dict(to="2028-02-29T12:00:00", unit="months", every=3, count=12), dict(to="2026-08-31T00:00:00", unit="months", every=3, count=5),
 dict(to="2026-06-12T11:00:00", unit="days", every=92, count=2), dict(to="2026-06-12T11:00:00.000001", unit="days", every=1, count=9), dict(to="2026-03-31T09:00:00", unit="months", every=1, count=3)]
for c, by, flow in itertools.product(CASES, ("stage", "place"), ("own", "no places")):
    s, h = get(urllib.parse.quote(flow) + "/history", database="own", by=by, **c); assert s == 200, h
    assert len(h["moments"]) == c["count"] and h["moments"][-1]["to"] == c["to"], h["moments"][-1]
    for a, b in itertools.pairwise(h["moments"]): assert a["to"] == b["from"]
    for x in h["moments"][-6:]:
        s, m = get(urllib.parse.quote(flow) + "/metrics", database="own", by=by, **{"from": x["from"], "to": x["to"]})
        same((flow, by, c, x["to"]), {k: x[k] for k in ("counted", "stock", "inflow")}, {k: m[k] for k in ("counted", "stock", "inflow")})
    if by == "stage" and flow == "own" and c["unit"] == "months": print(c["to"], c["every"], [x["from"][:10] for x in h["moments"]])
print("history against /metrics:", n, "moments,", bad, "differ")
# a goal that is the first stage, the last stage
for db in ("two", "own"):
    s, m = get("shared%20name/metrics", database=db, **{"from": WINDOW[0], "to": WINDOW[1]}); print(db, "goal", json.dumps(m["goal"]))
