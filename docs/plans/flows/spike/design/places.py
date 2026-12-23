"""Can the same flow be shown in fewer, more abstract steps (vendor, warehouse, factory, customer)?

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/design/places.py OUT.json

Two ways, both on the supply world, with the least group at 1 so that the figures can be compared:

A. **A coarser definition.** The same objects and links, five stages instead of seven; certified
   and read by the product as it is. Nothing is built for it.
B. **Grouping the seven stages** of the certified flow into the same five places, from what the
   routes already answer. What can be added up is added up; what cannot is said.

The grouping (which stage belongs to which place) is written here by hand, before the run.
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from pathlib import Path

import yaml

from tests.flows.support import load_world
from tests.flows.test_routes import Site
from truejoin.adapters.outbound.flows.flow_files import read_flow

PLACES = {  # written before the run
    "vendor": ["requested", "approved"],
    "warehouse": ["received", "stored"],
    "factory": ["produced"],
    "customer": ["delivered"],
    "returned": ["returned"],
}
#: The entry that opens each place in the coarser definition: the first stage of its group.
OPENS = {place: stages[0] for place, stages in PLACES.items()}


def coarser() -> str:
    """The supply flow's file with a place for a stage: only `stages` and `late` change."""
    source = Path("tests/flows/fixtures/tedarik/flows/supply-chain.yaml").read_text(
        encoding="utf-8"
    )
    flow = yaml.safe_load(source)
    by_id = {stage["id"]: stage for stage in flow["stages"]}
    flow["name"] = "supply-places"
    flow["stages"] = [{**by_id[first], "id": place} for place, first in OPENS.items()]
    flow["late"] = [{**rule, "stage": "warehouse"} for rule in flow["late"]]
    return yaml.safe_dump(flow, sort_keys=False)


def main() -> None:
    world = load_world("tedarik")
    window = {
        "from": world.expected["moments"]["june_start"],
        "to": world.expected["moments"]["as_of"],
    }
    with tempfile.TemporaryDirectory() as tmp:
        site = Site(Path(tmp), "tedarik", least=1)
        text = coarser()
        asyncio.run(
            site.served.flows.certify(read_flow(text, "supply-places.yaml"), "tedarik", by="ayse")
        )

        def get(path: str, **p: str) -> dict:
            return site.client.get(path, headers={"X-API-Key": "k-reader"}, params=p).json()

        a = {
            "look": get("/flows/supply-places"),
            "metrics": get("/flows/supply-places/metrics", **window),
        }
        fine = get("/flows/supply-chain/metrics", **window)

    place_of = {stage: place for place, stages in PLACES.items() for stage in stages}
    stock = {
        place: sum(fine["stock"][s]["value"] for s in stages) for place, stages in PLACES.items()
    }
    moves: dict[tuple[str, str], int] = {}
    inside = 0
    for move in fine["transitions"]:
        pair = (place_of[move["from"]], place_of[move["to"]])
        if pair[0] == pair[1]:
            inside += move["objects"]["value"]
        else:
            moves[pair] = moves.get(pair, 0) + move["objects"]["value"]
    amount = {
        place: sum(fine["measures"]["amount"]["amount"][s]["value"] for s in stages)
        for place, stages in PLACES.items()
    }

    a_stock = {k: v["value"] for k, v in a["metrics"]["stock"].items()}
    a_moves = {
        (m["from"], m["to"]): (m["objects"]["value"], m["median_days"]["value"])
        for m in a["metrics"]["transitions"]
    }
    a_amount = {k: v["value"] for k, v in a["metrics"]["measures"]["amount"]["amount"].items()}
    print("A (coarser definition, read by the product)   B (the seven stages, grouped here)")
    print("stock ", a_stock, "|", stock, "| the same:", a_stock == stock)
    print("amount", a_amount, "|", amount, "| the same:", a_amount == amount)
    print("moves between places, A (objects, median days):", a_moves)
    print(
        "moves between places, B (objects only; a median of medians is no median):",
        moves,
        "| inside a place:",
        inside,
    )
    print("moves, objects the same:", {k: v[0] for k, v in a_moves.items()} == moves)
    print("late, A:", a["metrics"]["late"], "| fine:", fine["late"])
    print(
        "digest of A:",
        a["look"]["digest"],
        "| stages:",
        [s["id"] for s in a["look"]["definition"]["stages"]],
        "| positions:",
        a["look"]["positions"],
    )
    json.dump(
        {"tedarik_places": {**a, "moments": world.expected["moments"]}},
        open(sys.argv[1], "w"),
        indent=1,
        default=str,
    )


if __name__ == "__main__":
    main()
