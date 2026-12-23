"""The planner's own check of the places build: run in the build's worktree.

    in the build's checkout: PYTHONPATH=. uv run --frozen python <plan>/docs/plans/flows/spike/places/verify_build.py
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import tempfile
from pathlib import Path
from typing import Any

import yaml

from tests.flows.adapters.test_flow_rules import reading
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from tests.flows.support import BindingDuckDb, ask, load_world, speaking
from tests.flows.test_routes import Site
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.domain.flows.flow import Flow

PLAN = Path("/home/claude/truejoin/docs/plans/flows/spike")
spec = importlib.util.spec_from_file_location("places_trial", PLAN / "places" / "trial.py")
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)
OK = True


def say(what: str, good: bool, more: str = "") -> None:
    global OK
    OK &= good
    print(f"{'ok  ' if good else 'FAIL'} {what}{' ' + more if more else ''}")


def with_places(flow: Flow, places: dict[str, list[str]], **more: Any) -> Flow:
    place_of = {s: p.lower() for p, stages in places.items() for s in stages}
    data = flow.model_dump(by_alias=True)
    for stage in data["stages"]:
        if place_of[stage["id"]] != stage["id"]:  # a stage with no place is its own, by its id
            stage["place"] = place_of[stage["id"]]
    return Flow.model_validate(data | more)


async def built(database: Any, flow: Flow, expected: dict[str, Any]) -> dict[str, dict[str, Any]]:
    found = {}
    for (figure, of), query in SqlglotFlowCompiler().compile(flow, by="place").queries.items():
        if figure in ("undated", "late"):
            continue
        for when, given in trial.whens_of(expected, query).items():
            found[".".join(p for p in (figure, of, when) if p)] = await ask(database, query, **given)
    return found


async def main() -> None:
    # 1. The hand case, with the place said in the definition, as the build compiles it.
    hand = trial.HAND
    want = {
        k: {m.lower(): float(v) for m, v in said.items()} if isinstance(said, dict) else {"": float(said)}
        for k, said in hand["expected"].items()
    }
    rows = trial.hand_rows()
    for dialect in DIALECTS:
        flow = with_places(trial.hand_flow(dialect), hand["places"])
        got = await built(reading(rows, dialect), flow, trial.HAND_WHEN)
        got = {k: {m: float(v) for m, v in said.items() if v} for k, said in got.items()}
        say(f"hand.yaml, {dialect}", got == want, "" if got == want else str(got))
    try:
        connection = await trial.real("places_verify", rows.statements)
        try:
            got = await built(trial.Pg(connection), with_places(trial.hand_flow(), hand["places"]), trial.HAND_WHEN)
            got = {k: {m: float(v) for m, v in said.items() if v} for k, said in got.items()}
            say("hand.yaml, real PostgreSQL 16", got == want, "" if got == want else str(got))
        finally:
            await connection.close()
    except OSError as error:
        print(f"not run: real PostgreSQL ({type(error).__name__})")

    # 2. Both worlds: what the build gives is what the trial's added step gave, every figure.
    for name in ("tedarik", "musteri"):
        world = load_world(name)
        for dialect in DIALECTS:
            database = speaking(BindingDuckDb.holding(world), dialect)
            fine = changed(world.flow, dialect=dialect)
            tried = await trial.figures(database, fine, world.expected, True)
            placed = with_places(fine, trial.PLACES[world.flow.name])
            now = await built(database, placed, world.expected)
            same = {k: trial.clean(v) for k, v in tried.items()} == {k: trial.clean(v) for k, v in now.items()}
            say(f"{name}, {dialect}: {len(now)} figures as the trial's step gave them", same)
            # and the stage view of the definition with places is the fine flow's own
            a = SqlglotFlowCompiler().compile(fine).queries
            b = SqlglotFlowCompiler().compile(placed).queries
            say(f"{name}, {dialect}: the stage view's statements unchanged by saying places", {k: q.sql for k, q in a.items()} == {k: q.sql for k, q in b.items()})



def served() -> None:
    # 3. Over HTTP, the supply world.
    before = json.loads((PLAN / "design" / "data.json").read_text())["tedarik"]
    world = load_world("tedarik")
    window = {"from": world.expected["moments"]["june_start"], "to": world.expected["moments"]["as_of"]}
    with tempfile.TemporaryDirectory() as tmp:
        site = Site(Path(tmp), "tedarik", least=1)

        def get(path: str, **params: str) -> Any:
            return site.client.get(path, headers={"X-API-Key": "k-reader"}, params=params)

        look = get("/flows/supply-chain").json()
        say("the digest of the definition that says no place is the one main gave", look["digest"] == before["look"]["digest"], look["digest"])
        stage_view = get("/flows/supply-chain/metrics", **window).json()
        for key in ("stock", "inflow", "outflow", "counted", "measures", "late"):
            say(f"by stage, '{key}' as main answered", stage_view[key] == before["metrics"][key])
        moves = lambda m: sorted((t["from"], t["to"], json.dumps(t["objects"]), json.dumps(t["median_days"])) for t in m["transitions"])  # noqa: E731
        say("by stage, the moves as main answered (in any order)", moves(stage_view) == moves(before["metrics"]))
        unplaced = get("/flows/supply-chain/metrics", by="place", **window)
        say("no place said: by=place answers each stage as its own place", unplaced.status_code == 200 and unplaced.json()["stock"] == stage_view["stock"], str(unplaced.status_code))
        say("a bad 'by' is refused", get("/flows/supply-chain/metrics", by="nowhere", **window).status_code in (400, 422), str(get("/flows/supply-chain/metrics", by="nowhere", **window).status_code))

        text = Path("tests/flows/fixtures/tedarik/flows/supply-chain.yaml").read_text(encoding="utf-8")
        data = yaml.safe_load(text)
        place_of = {s: p for p, stages in trial.PLACES["supply-chain"].items() for s in stages}
        for stage in data["stages"]:
            if place_of[stage["id"]] != stage["id"]:
                stage["place"] = place_of[stage["id"]]
        placed_text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
        asyncio.run(site.served.flows.certify(read_flow(placed_text, "supply-chain.yaml"), "tedarik", by="ayse"))
        look2 = get("/flows/supply-chain").json()
        say("saying places changes the digest", look2["digest"] != look["digest"], look2["digest"])
        print("     places said by the route:", json.dumps(look2.get("places"))[:200])
        by_place = get("/flows/supply-chain/metrics", by="place", **window).json()
        stock = {k: v["value"] for k, v in by_place["stock"].items()}
        say("by place, stock", stock == {"vendor": 3, "warehouse": 2, "factory": 1, "customer": 4, "returned": 1}, str(stock))
        listed = [(t["from"], t["to"], t["objects"]["value"], round(t["median_days"]["value"], 1)) for t in by_place["transitions"]]
        want_moves = [("vendor", "warehouse", 2, 14.3), ("vendor", "customer", 1, 28.0), ("warehouse", "factory", 3, 21.0), ("factory", "customer", 3, 7.0), ("customer", "returned", 1, 14.0)]
        say("by place, the moves and their days, in the definition's order", listed == want_moves, str(listed))
        amount = {k: v["value"] for k, v in by_place["measures"]["amount"]["amount"].items()}
        say("by place, amount", {k: float(v) for k, v in amount.items()} == {"vendor": 800.0, "warehouse": 1800.0, "factory": 900.0, "customer": 3800.0, "returned": 2000.0}, str(amount))
        say("by place, late stays the stage's", list(by_place["late"]) == ["received"] and by_place["late"] == stage_view["late"], str(list(by_place["late"])))
        again = get("/flows/supply-chain/metrics", **window).json()
        say("with places said, the stage view's figures are as before", all(again[k] == stage_view[k] for k in ("stock", "inflow", "outflow", "counted", "measures", "late", "transitions")))
        print("     the answer says its view:", {k: by_place[k] for k in by_place if k in ("by", "view")})
        events = [e for e in site.served.events() if e.get("action") in ("flow", "flows", "query") or "flow" in str(e.get("action"))]
        print("     last audit event:", json.dumps(events[-1], default=str)[:300] if events else "none found")


if __name__ == "__main__":
    import sys

    if "served" not in sys.argv:
        asyncio.run(main())
    served()
    print("\nall held" if OK else "\nNOT ALL HELD")
