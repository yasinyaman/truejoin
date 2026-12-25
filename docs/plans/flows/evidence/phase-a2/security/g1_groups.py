"""Point 2: what is held back (least 3 on 8881) and what a reader works out from the new answers.
    .venv/bin/python g1_groups.py > g1.txt"""
import httpx, collections
from datetime import datetime, timedelta
c = httpx.Client(follow_redirects=True, timeout=60, base_url="http://127.0.0.1:8881/api/v1/flows/supply-plain", headers={"X-API-Key": "sample-sec-a2-masked"}, params={"database": "supply"})
asked = collections.Counter()
def get(path, kind, **p): asked[kind] += 1; r = c.get(path, params={"database": "supply", **p}); r.raise_for_status(); return r.json()
W = {"from": "2026-11-24T00:00:00", "to": "2026-12-25T00:00:00"}
stage, place = get("/metrics", "metrics", **W), get("/metrics", "metrics", **W, by="place")
show = lambda f: f["value"] if f["value"] is not None else f"<{f['below']}"
print("least", stage["least"], "counted", show(stage["counted"]))
print("stock by stage", {k: show(v) for k, v in stage["stock"].items()}); print("stock by place", {k: show(v) for k, v in place["stock"].items()})
print("sum of the stock given by stage and counted: held back in all =", show(stage["counted"]) - sum(v["value"] or 0 for v in stage["stock"].values()))
look = get("", "look"); print("places", {p["name"]: p["stages"] for p in look["places"]})
print("\n== a place given, and all its stages but one given: the last is the difference")
for p in look["places"]:
    held = [s for s in p["stages"] if stage["stock"][s]["value"] is None]
    if place["stock"][p["name"]]["value"] is not None and held: print(p["name"], show(place["stock"][p["name"]]), "stages", {s: show(stage["stock"][s]) for s in p["stages"]}, "=>", held, "together", place["stock"][p["name"]]["value"] - sum(stage["stock"][s]["value"] or 0 for s in p["stages"]))
print("\n== the moment of ONE object's entry, from 'none' (0) against 'fewer than 3', by the old route and by a history")
def bisect(route, stage_id):
    asked.clear(); lo, hi = datetime(2026, 6, 1), datetime(2026, 12, 25)  # the first entry into the stage is in here
    start = "2020-01-01T00:00:00"
    if route == "metrics":
        while hi - lo > timedelta(seconds=1):
            mid = lo + (hi - lo) / 2; f = get("/metrics", "metrics", **{"from": start, "to": mid.isoformat()})["inflow"][stage_id]
            lo, hi = (mid, hi) if f["value"] == 0 else (lo, mid)
    else:
        end = hi  # days first: 53 moments a day apart, then one at a time inside the day
        for back in range(0, 210, 53):
            ms = get("/history", "history", to=(end - timedelta(days=back)).isoformat(), every=1, count=53)["moments"]
            for m in ms:
                if m["inflow"][stage_id]["value"] != 0: lo, hi = datetime.fromisoformat(m["from"]), datetime.fromisoformat(m["to"]); first = True
        while hi - lo > timedelta(seconds=1):
            mid = lo + (hi - lo) / 2; f = get("/history", "history", to=mid.isoformat(), every=1, count=1)["moments"][0]
            hit = f["inflow"][stage_id]["value"] != 0; lo, hi = (lo, mid) if hit else (mid, hi)
    return lo, hi, dict(asked)
for s in ("returned", "requested"):
    if s in stage["inflow"]:
        for route in ("metrics", "history"): print(f"{s:10} by {route:8}", *map(str, bisect(route, s)))
print("\n== a history's held-back stock, from its own inflow and counted: 53 days, by stage")
h = get("/history", "history", to=W["to"], every=1, count=53)["moments"]
print("figures held back:", sum(v["value"] is None for m in h for k in ("stock", "inflow") for v in m[k].values()), "of", sum(len(m["stock"]) + len(m["inflow"]) + 1 for m in h))
first = look["definition"]["stages"][0]["id"]; seen = [show(m["counted"]) for m in h]; print("counted by day", seen)
print("\n== the goal's waiting, against amounts by stage: supply-chain, as finance")
g = c.get("http://127.0.0.1:8881/api/v1/flows/supply-chain/metrics", params={**W, "database": "supply"}, headers={"X-API-Key": "sample-sec-a2-finance"}).json()
print("goal", g["goal"]["stage"], "waiting", {k: show(v) for k, v in g["goal"]["waiting"].items()}, "amounts", {k: show(v) for k, v in g["measures"]["amount"]["amount"].items()})
