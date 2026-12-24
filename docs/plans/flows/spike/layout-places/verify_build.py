"""The planner's check of the places' layout and pictograms: the look over HTTP."""

import asyncio, json, tempfile
from pathlib import Path
import yaml
from tests.flows.test_routes import Site
from truejoin.adapters.outbound.flows.flow_files import read_flow

PLAN = Path("/home/claude/truejoin/docs/plans/flows/spike")
trial = json.loads((PLAN / "layout-places" / "layout.json").read_text())
before = json.loads((PLAN / "design" / "data.json").read_text())
PLACES = {
    "tedarik": {
        "vendor": ["requested", "approved"],
        "warehouse": ["received", "stored"],
        "factory": ["produced"],
        "customer": ["delivered"],
    },
    "musteri": {
        "lead": ["new", "open"],
        "offer": ["quoted"],
        "order": ["ordered"],
        "cash": ["invoiced", "paid"],
        "gone": ["lost", "cancelled"],
    },
}
ok = True


def say(what, good, more=""):
    global ok
    ok &= good
    print(("ok   " if good else "FAIL ") + what + (" " + more if more else ""))


for world, flow in (("tedarik", "supply-chain"), ("musteri", "lead-to-payment")):
    with tempfile.TemporaryDirectory() as tmp:
        site = Site(Path(tmp), world, least=1)
        get = lambda path, **p: site.client.get(path, headers={"X-API-Key": "k-reader"}, params=p)
        look = get(f"/flows/{flow}").json()
        was = before[world]["look"]
        say(
            f"{world}: no place said, the look's keys and positions are what main gave",
            set(look) - {"places"} == set(was)
            and look["positions"] == was["positions"]
            and look["digest"] == was["digest"],
            str(sorted((set(look) - {"places"}) ^ set(was))),
        )
        path = Path(f"tests/flows/fixtures/{world}/flows/{flow}.yaml")
        data = yaml.safe_load(path.read_text())
        place_of = {s: p for p, ss in PLACES[world].items() for s in ss}
        for stage in data["stages"]:
            if stage["id"] in place_of:
                stage["place"] = place_of[stage["id"]]
        first = next(iter(PLACES[world]))
        data["layout"] = {"icons": {first: "delivery-truck", data["stages"][-1]["id"]: "return"}}
        asyncio.run(
            site.served.flows.certify(
                read_flow(yaml.safe_dump(data, sort_keys=False), path.name), world, by="ayse"
            )
        )
        placed = get(f"/flows/{flow}").json()
        want = trial[f"{world}/place"]["at Y1 (laid_out over places)"]
        say(
            f"{world}: the places stand where the trial's Y1 put them",
            placed.get("place_positions") == want,
            json.dumps(placed.get("place_positions")),
        )
        say(f"{world}: the stages stand where they stood", placed["positions"] == was["positions"])
        say(
            f"{world}: the look says the pictograms",
            placed.get("icons") == data["layout"]["icons"],
            json.dumps(placed.get("icons")),
        )
        bad = dict(data, layout={"icons": {first: "truck"}})
        try:
            read_flow(yaml.safe_dump(bad, sort_keys=False), path.name)
            say(f"{world}: a pictogram outside the list is refused", False)
        except Exception as error:
            say(
                f"{world}: a pictogram outside the list is refused",
                "truck" in str(error),
                type(error).__name__ + ": " + str(error)[:110],
            )
        again = dict(data)
        again["layout"] = {"place_positions": {first: [0.0, 480.0]}}
        asyncio.run(
            site.served.flows.certify(
                read_flow(yaml.safe_dump(again, sort_keys=False), path.name), world, by="ayse"
            )
        )
        moved = get(f"/flows/{flow}").json()
        say(
            f"{world}: a place dragged elsewhere stays there, the digest and the others as they were",
            moved["place_positions"][first] == [0.0, 480.0]
            and moved["digest"] == placed["digest"]
            and all(moved["place_positions"][p] == want[p] for p in want if p != first),
        )
print("all held" if ok else "NOT ALL HELD")
