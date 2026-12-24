"""The planner's check of the built goal, with inputs of its own.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/goal/verify_build.py

The routes are asked as the tests ask them (DuckDB, both sample worlds). What the route says of
a goal is held against the trial's own working-out (trial.py, written before the build), the
hand figures, the approved design's tiles, and the rows the read gets (listened to).
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).parent
src = (HERE / "trial.py").read_text(encoding="utf-8").replace("\nmain()\n", "\n")
t: dict = {"__name__": "goal_trial", "__file__": str(HERE / "trial.py")}
exec(compile(src, "trial.py", "exec"), t)

from tests.flows.adapters.test_places import PLACES, gathered  # noqa: E402
from tests.flows.support import load_world  # noqa: E402
from tests.flows.test_routes import Site  # noqa: E402
from truejoin.domain.flows.figures import given  # noqa: E402
from truejoin.domain.flows.flow import Flow, FlowError  # noqa: E402

ok = True


def say(what: str, good: bool, more: str = "") -> None:
    global ok
    ok &= good
    print(("ok   " if good else "FAIL ") + what + (" " + more if more else ""))


def with_goal(flow: Flow, goal: str | None) -> Flow:
    said = flow.model_dump(by_alias=True) | {"certification": None}
    if goal is None:
        said.pop("goal", None)
    else:
        said["goal"] = goal
    return Flow.model_validate(said)


def figure(one: dict) -> Decimal | None:
    return None if one["value"] is None else Decimal(str(one["value"]))


def certified(site: Site, world: str, flow: Flow) -> None:
    asyncio.run(site.served.flows.certify(flow, world, by="planner"))


def main() -> None:
    hand, behind, weeks_of, goal_of = t["HAND"], t["behind"], t["weeks_of"], t["goal_of"]
    cases = given_though_held = 0
    for world, said in hand.items():
        name, goal = said["flow"], said["goal"]
        plain = load_world(world).flows[name]
        placed = gathered(plain, PLACES[world])
        moments = load_world(world).expected["moments"]
        named = {
            "june": {"from": moments["june_start"], "to": moments["as_of"]},
            "may": {"from": moments["may_start"], "to": moments["june_start"]},
        }
        windows = [*named.items(), *weeks_of(world)]
        with tempfile.TemporaryDirectory() as tmp:
            site = Site(Path(tmp), world, least=1)
            certified(site, world, placed)
            without = {n: site.get(f"/flows/{name}/metrics", **w).json() for n, w in windows}
            certified(site, world, with_goal(placed, goal))
            look = site.get(f"/flows/{name}").json()
            say(f"{world}: the look says the goal", look["definition"].get("goal") == goal)
            say(f"{world}: the digest is another with a goal", look["digest"] != without["june"]["digest"])
            differ, rows = [], {}
            for n, w in windows:
                got = site.get(f"/flows/{name}/metrics", **w).json()
                rows[n] = {m: dict(r) for m, r in behind.items()}
                reached, waiting = goal_of([s["id"] for s in look["definition"]["stages"]], goal, without[n])
                told = got.get("goal") or {}
                if (
                    told.get("stage") != goal
                    or figure(told["reached"]) != reached
                    or {m: figure(f) for m, f in told["waiting"].items()} != waiting
                ):
                    differ.append(n)
                rest = {k: v for k, v in got.items() if k not in ("goal", "digest")}
                if rest != {k: v for k, v in without[n].items() if k != "digest"}:
                    differ.append(n + " (the other figures)")
            say(
                f"{world}: in {len(windows)} windows the route's goal is what the trial worked out "
                "from the flow without one, and every other figure is as it was",
                not differ,
                str(differ),
            )
            wrong = []
            for n, by_hand in said["windows"].items():
                told = site.get(f"/flows/{name}/metrics", **named[n]).json()["goal"]
                if figure(told["reached"]) != by_hand["reached"]:
                    wrong.append(n)
                for m, amount in by_hand.get("waiting", {}).items():
                    if figure(told["waiting"][m]) != Decimal(amount):
                        wrong.append(f"{n} {m}")
            say(f"{world}: the hand figures", not wrong, str(wrong))
            by_place = site.get(f"/flows/{name}/metrics", by="place", **named["june"]).json()
            say(f"{world}: the place view's answer has no goal", "goal" not in by_place)
            past = site.get(f"/flows/{name}/history", to=moments["as_of"], every="7", count="8").json()
            weekly = [figure(m["inflow"][goal]) for m in past["moments"]]
            apart = [
                figure(site.get(f"/flows/{name}/metrics", **{"from": m["from"], "to": m["to"]}).json()["goal"]["reached"])
                for m in past["moments"]
            ]
            say(f"{world}: the history's eight weeks of the goal's entries are each week's reached", weekly == apart, f"{[str(v) for v in weekly]}")
            if world == "tedarik":
                design = t["DESIGN"]
                drawn = [design["flows"]["supply-places"]["whole"]] + [w["supply-places"] for w in design["weeks"]]
                same = 0
                for (n, w), d in zip(weeks_of(world), drawn, strict=True):
                    told = site.get(f"/flows/{name}/metrics", **w).json()["goal"]
                    before = sum(figure(d["measures"]["amount"]["amount"][p]) for p in ("vendor", "warehouse", "factory"))
                    same += (figure(told["reached"]), figure(told["waiting"]["amount"])) == (figure(d["inflow"]["customer"]), before)
                say("tedarik: the approved design's two tiles in its nine windows", same == 9, f"{same} of 9")
                # goals of my own: one in the middle, and the first stage
                certified(site, world, with_goal(placed, "stored"))
                told = site.get(f"/flows/{name}/metrics", **named["june"]).json()["goal"]
                say(
                    "tedarik: goal `stored`, June: reached 4, waiting 800 (400 + 400 + 0, by hand from expected.yaml)",
                    (figure(told["reached"]), figure(told["waiting"]["amount"])) == (4, 800),
                    json.dumps(told),
                )
                certified(site, world, with_goal(placed, "requested"))
                told = site.get(f"/flows/{name}/metrics", **named["june"]).json()["goal"]
                say(
                    "tedarik: goal the first stage, June: reached 2, nothing waits",
                    (figure(told["reached"]), figure(told["waiting"]["amount"])) == (2, 0),
                    json.dumps(told),
                )
                today = site.get("/flows/work-orders/metrics").json()
                say("tedarik: a flow without a goal answers without the key", "goal" not in today and "goal" not in without["june"])
        # small groups: judged as one, by the rows the read got
        least = t["LEAST"][world]
        stages = [s.id for s in plain.stages]
        before = stages[: stages.index(goal)]
        with tempfile.TemporaryDirectory() as tmp:
            held = Site(Path(tmp), world, least=least)
            certified(held, world, with_goal(placed, goal))
            off = []
            for n, w in weeks_of(world):
                got = held.get(f"/flows/{name}/metrics", **w).json()
                for m, told in got["goal"]["waiting"].items():
                    true = sum((rows[n][m][s][0] for s in before if s in rows[n][m]), Decimal(0))
                    about = sum(rows[n][m][s][1] for s in before if s in rows[n][m])
                    as_one = given(true, about, least)
                    cases += 1
                    if (figure(told), told.get("below")) != (as_one.value, as_one.below):
                        off.append(f"{n} {m}")
                    shown = got["measures"][m]["amount"]
                    given_though_held += as_one.value is not None and any(shown[s].get("below") for s in before)
            say(f"{world}, least {least}: what waits is judged as one figure by the objects behind it", not off, str(off))
    say(f"given as one figure though a stage before the goal is held back: {given_though_held} of {cases} cases", given_though_held > 0)

    supply = load_world("tedarik")
    for goal, why in (("nowhere", "names no stage"), ("", "is empty")):
        try:
            with_goal(supply.flows["supply-chain"], goal)
            say(f"refused: a goal that {why}", False)
        except (FlowError, ValueError) as refused:
            say(f"refused: a goal that {why}", True, next((line.strip() for line in str(refused).splitlines() if "goal" in line and "error" not in line), str(refused))[:120])
    try:
        with_goal(supply.flows["work-orders"], "finished")
        say("refused: a goal in a flow of today's states", False)
    except (FlowError, ValueError) as refused:
        say("refused: a goal in a flow of today's states", True, next((line.strip() for line in str(refused).splitlines() if "goal" in line and "error" not in line), str(refused))[:120])
    a, b = with_goal(supply.flows["supply-chain"], "delivered"), with_goal(supply.flows["supply-chain"], "stored")
    say("two goals, two digests; none, the digest of before", len({a.definition, b.definition, supply.flows["supply-chain"].definition}) == 3)
    print(json.dumps({n: f.definition for w in ("tedarik", "musteri") for n, f in load_world(w).flows.items()}, sort_keys=True), file=sys.stderr)
    print("all held" if ok else "NOT ALL HELD")


main()
