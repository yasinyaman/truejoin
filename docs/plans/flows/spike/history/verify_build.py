"""The planner's check of the history build: the route against the weekly dump taken from main."""

import asyncio, json, tempfile
from pathlib import Path
import yaml
from tests.flows.support import load_world
from tests.flows.test_routes import Site
from truejoin.adapters.outbound.flows.flow_files import read_flow

PLAN = Path("/home/claude/truejoin/docs/plans/flows/spike")
dump = json.loads((PLAN / "design" / "buckets.json").read_text())
PLACES = {
    "vendor": ["requested", "approved"],
    "warehouse": ["received", "stored"],
    "factory": ["produced"],
    "customer": ["delivered"],
}
ok = True


def say(what, good, more=""):
    global ok
    ok &= good
    print(("ok   " if good else "FAIL ") + what + (" " + more if more else ""))


vals = lambda m: {k: v["value"] for k, v in m.items()}
world = load_world("tedarik")
with tempfile.TemporaryDirectory() as tmp:
    site = Site(Path(tmp), "tedarik", least=1)
    get = lambda path, **p: site.client.get(path, headers={"X-API-Key": "k-reader"}, params=p)
    to = dump["weeks"][-1]["to"]
    r = get("/flows/supply-chain/history", to=to, every="7", count="8")
    say("the route answers", r.status_code == 200, str(r.status_code))
    h = r.json()
    say(
        "eight moments, oldest first, the windows of the dump",
        [(m["from"][:10], m["to"][:10]) for m in h["moments"]]
        == [(w["from"][:10], w["to"][:10]) for w in dump["weeks"]],
    )
    for name in ("stock", "inflow"):
        say(
            f"by stage, {name} of each week as /metrics gave it on main",
            all(
                vals(m[name]) == vals(w["supply-chain"][name])
                for m, w in zip(h["moments"], dump["weeks"])
            ),
        )
    say(
        "by stage, counted of each week",
        [m["counted"]["value"] for m in h["moments"]]
        == [w["supply-chain"]["counted"]["value"] for w in dump["weeks"]],
        str([m["counted"]["value"] for m in h["moments"]]),
    )
    for bad in (
        {"count": "0"},
        {"count": "54"},
        {"every": "0"},
        {"every": "93"},
        {"by": "nowhere"},
    ):
        say(f"refused: {bad}", get("/flows/supply-chain/history", to=to, **bad).status_code == 422)
    say(
        "a flow of today's states has no history",
        get("/flows/work-orders/history", to=to).status_code == 409,
        str(get("/flows/work-orders/history", to=to).status_code),
    )
    data = yaml.safe_load(Path("tests/flows/fixtures/tedarik/flows/supply-chain.yaml").read_text())
    place_of = {s: p for p, ss in PLACES.items() for s in ss}
    for stage in data["stages"]:
        if stage["id"] in place_of:
            stage["place"] = place_of[stage["id"]]
    asyncio.run(
        site.served.flows.certify(
            read_flow(yaml.safe_dump(data, sort_keys=False), "supply-chain.yaml"),
            "tedarik",
            by="ayse",
        )
    )
    p = get("/flows/supply-chain/history", to=to, every="7", count="8", by="place").json()
    say(
        "by place, stock of each week as the coarser flow gave it on main",
        all(
            vals(m["stock"]) == vals(w["supply-places"]["stock"])
            for m, w in zip(p["moments"], dump["weeks"])
        ),
        str(vals(p["moments"][-1]["stock"])),
    )
    same = True
    for m in p["moments"]:
        one = get(
            "/flows/supply-chain/metrics", by="place", **{"from": m["from"], "to": m["to"]}
        ).json()
        same &= (
            one["stock"] == m["stock"]
            and one["inflow"] == m["inflow"]
            and one["counted"] == m["counted"]
        )
    say("by place, each moment is /metrics?by=place of its window", same)
print("all held" if ok else "NOT ALL HELD")
