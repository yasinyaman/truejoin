"""A flow's goal, tried before it is built: its two figures worked out here from what the routes
answer today. Thresholds and hand figures: THRESHOLDS.md and hand.yaml beside this, written first.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/goal/trial.py

The package's code is not changed. The routes are asked as the tests ask them (DuckDB, the two
sample worlds); what is behind an amount (how many objects) is listened to where the read gets
its rows, since no answer says it.
"""

from __future__ import annotations

import asyncio
import json
import tempfile
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import yaml

from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.support import load_world
from tests.flows.test_routes import Site
from truejoin.application.flows import service
from truejoin.domain.flows.figures import given

HERE = Path(__file__).parent
HAND = yaml.safe_load((HERE / "hand.yaml").read_text(encoding="utf-8"))
DESIGN = json.loads((HERE.parent / "design" / "buckets.json").read_text(encoding="utf-8"))
LEAST = {"tedarik": 3, "musteri": 5}
ok = True

# -- what is behind an amount: the rows the read gets anyway, listened to
behind: dict[str, dict[str, tuple[Decimal, int]]] = {}
_rows = service._Asking.rows


async def _listened(self, figure, of=None):
    rows = await _rows(self, figure, of)
    if figure == "amount":
        behind[of] = {r["stage"]: (Decimal(str(r["amount"])), int(r["objects"])) for r in rows}
    return rows


service._Asking.rows = _listened


def verdict(name: str, held: bool, words: str) -> None:
    global ok
    ok &= held
    print(f"{name} {'held' if held else 'NOT HELD'}: {words}")


def number(figure: dict) -> Decimal | None:
    return None if figure["value"] is None else Decimal(str(figure["value"]))


def goal_of(stages: list[str], goal: str, figures: dict) -> tuple[Decimal | None, dict[str, Decimal]]:
    """The proposal: reached is the goal's inflow; waiting sums what stands before it."""
    before = stages[: stages.index(goal)]
    waiting = {
        measure: sum((number(one["amount"][s]) or Decimal(0) for s in before), Decimal(0))
        for measure, one in figures["measures"].items()
    }
    return number(figures["inflow"][goal]), waiting


def weeks_of(world: str) -> list[tuple[str, dict[str, str]]]:
    moments = load_world(world).expected["moments"]
    end = datetime.fromisoformat(moments["as_of"])
    found = [("thirty days", {"from": moments["june_start"], "to": moments["as_of"]})]
    for back in range(8, 0, -1):
        start, finish = end - timedelta(days=7 * back), end - timedelta(days=7 * (back - 1))
        found.append((f"week to {finish:%b %d}", {"from": start.isoformat(sep=" "), "to": finish.isoformat(sep=" ")}))
    return found


def main() -> None:
    read: dict[str, dict] = {}
    for world, said in HAND.items():
        flow, goal = said["flow"], said["goal"]
        moments = load_world(world).expected["moments"]
        named = {
            "june": {"from": moments["june_start"], "to": moments["as_of"]},
            "may": {"from": moments["may_start"], "to": moments["june_start"]},
        }
        with tempfile.TemporaryDirectory() as tmp:
            site = Site(Path(tmp), world, least=1)
            asyncio.run(
                site.served.flows.certify(
                    gathered(load_world(world).flows[flow], PLACES[world]), world, by="ayse"
                )
            )
            stages = [s["id"] for s in site.get(f"/flows/{flow}").json()["definition"]["stages"]]
            got = {}
            for name, window in [*named.items(), *weeks_of(world)]:
                by_stage = site.get(f"/flows/{flow}/metrics", **window).json()
                raw = {m: dict(rows) for m, rows in behind.items()}
                by_place = site.get(f"/flows/{flow}/metrics", by="place", **window).json()
                got[name] = (by_stage, raw, by_place)
            today = site.get("/flows/work-orders/metrics").json() if world == "tedarik" else None
        with tempfile.TemporaryDirectory() as tmp:
            held = Site(Path(tmp), world, least=LEAST[world])
            small = {name: held.get(f"/flows/{flow}/metrics", **window).json() for name, window in weeks_of(world)}
        read[world] = {"stages": stages, "goal": goal, "got": got, "small": small, "today": today}

    # G1 the hand figures
    wrong = []
    for world, said in HAND.items():
        one = read[world]
        for name, hand in said["windows"].items():
            reached, waiting = goal_of(one["stages"], one["goal"], one["got"][name][0])
            if reached != hand["reached"]:
                wrong.append(f"{world} {name} reached {reached}, by hand {hand['reached']}")
            for measure, amount in hand.get("waiting", {}).items():
                if waiting[measure] != Decimal(amount):
                    wrong.append(f"{world} {name} waiting {measure} {waiting[measure]}, by hand {amount}")
            print(f"   {world} {name}: reached {reached}, waiting {({m: str(v) for m, v in waiting.items()})}")
    verdict("G1", not wrong, "; ".join(wrong) or "every hand figure of both worlds is what the stage view gives")

    # G2 the approved design's tiles
    one = read["tedarik"]
    design = [("thirty days", DESIGN["flows"]["supply-places"]["whole"])] + [
        (None, week["supply-places"]) for week in DESIGN["weeks"]
    ]
    differ = []
    for (name, window), (_, drawn) in zip(weeks_of("tedarik"), design, strict=True):
        figures = one["got"][name][0]
        assert (figures["from"], figures["to"]) == (drawn["from"], drawn["to"]), (name, figures["from"], drawn["from"])
        reached, waiting = goal_of(one["stages"], one["goal"], figures)
        delivered = number(drawn["inflow"]["customer"])
        before = sum(number(drawn["measures"]["amount"]["amount"][p]) for p in ("vendor", "warehouse", "factory"))
        print(f"   {name}: reached {reached} (design {delivered}), waiting {waiting['amount']} (design {before})")
        if (reached, waiting["amount"]) != (delivered, before):
            differ.append(name)
    verdict("G2", not differ, f"{len(design) - len(differ)} of {len(design)} windows as the approved design's two tiles" + (f"; differ: {differ}" if differ else ""))

    # G3 and G6: the goal's place is not the goal
    one = read["musteri"]
    place = next(p for p, stages in PLACES["musteri"].items() if one["goal"] in stages)
    earlier = list(PLACES["musteri"])[: list(PLACES["musteri"]).index(place)]
    entries, amounts = [], []
    for name, _ in weeks_of("musteri"):
        by_stage, _, by_place = one["got"][name]
        reached, waiting = goal_of(one["stages"], one["goal"], by_stage)
        into = number(by_place["inflow"][place])
        if into != reached:
            entries.append(f"{name}: into {place} {into}, reached {one['goal']} {reached}")
        for measure, amount in waiting.items():
            places = sum(number(by_place["measures"][measure]["amount"][p]) for p in earlier)
            if places != amount:
                amounts.append(f"{name} {measure}: places before {place} {places}, waiting {amount}")
    verdict("G3", bool(entries), f"{len(entries)} of 9 windows differ; " + "; ".join(entries[:3]))
    verdict("G6", bool(amounts), f"{len(amounts)} of 18 differ; " + "; ".join(amounts[:3]))

    # G4 the sum of what is given, against the amount judged as one
    short = []
    for world in HAND:
        one, least = read[world], LEAST[world]
        before = one["stages"][: one["stages"].index(one["goal"])]
        for name, _ in weeks_of(world):
            for measure, rows in one["got"][name][1].items():
                true = sum((rows[s][0] for s in before if s in rows), Decimal(0))
                about = sum(rows[s][1] for s in before if s in rows)
                shown = one["small"][name]["measures"][measure]["amount"]
                screen = sum((number(shown[s]) or Decimal(0) for s in before), Decimal(0))
                withheld = sum(1 for s in before if shown[s].get("below"))
                as_one = given(true, about, least)
                if screen != true and as_one.value == true:
                    short.append(
                        f"{world} {name} {measure}: the stages' given amounts sum to {screen} "
                        f"({withheld} held back), the amount is {true} about {about} objects"
                    )
    verdict("G4", bool(short), f"{len(short)} cases; " + "; ".join(short[:3]))

    # G5 a flow of today's states
    today = read["tedarik"]["today"]
    verdict(
        "G5",
        not today["inflow"] and not today["measures"],
        f"work-orders: inflow {today['inflow']}, measures {today['measures']}; {today['without'][:60]}…",
    )
    print("\nall held" if ok else "\nNOT ALL HELD")


main()
