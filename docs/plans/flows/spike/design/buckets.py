"""The supply world week by week, as the routes answer it: the data of the dashboard prototype.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/design/buckets.py OUT.json

Two certified flows of the same world are asked: the seven stages (`supply-chain`) and the five
places (`supply-places`, the coarser definition of `places.py`). Each week is one call of
`/metrics` with that week as its window; the least group is 1 so that a figure is a figure.
Nothing is computed here but the windows.
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from places import PLACES, coarser

from tests.flows.support import load_world
from tests.flows.test_routes import Site
from truejoin.adapters.outbound.flows.flow_files import read_flow


def main() -> None:
    world = load_world("tedarik")
    moments = world.expected["moments"]
    end = datetime.fromisoformat(moments["as_of"])
    start = datetime.fromisoformat(moments["may_start"])
    weeks = []
    at = end
    while at - timedelta(days=7) >= start - timedelta(days=1):
        weeks.append((at - timedelta(days=7), at))
        at -= timedelta(days=7)
    weeks.reverse()
    with tempfile.TemporaryDirectory() as tmp:
        site = Site(Path(tmp), "tedarik", least=1)
        asyncio.run(
            site.served.flows.certify(
                read_flow(coarser(), "supply-places.yaml"), "tedarik", by="ayse"
            )
        )

        def get(path: str, **params: str) -> dict:
            return site.client.get(path, headers={"X-API-Key": "k-reader"}, params=params).json()

        out: dict = {"places": PLACES, "weeks": [], "flows": {}}
        for name in ("supply-chain", "supply-places"):
            out["flows"][name] = {"look": get(f"/flows/{name}")}
            out["flows"][name]["whole"] = get(
                f"/flows/{name}/metrics", **{"from": moments["june_start"], "to": moments["as_of"]}
            )
        for begin, finish in weeks:
            window = {"from": begin.isoformat(sep=" "), "to": finish.isoformat(sep=" ")}
            out["weeks"].append(
                {
                    **window,
                    **{name: get(f"/flows/{name}/metrics", **window) for name in out["flows"]},
                }
            )
    for flow in out["flows"].values():
        flow["look"]["certified"]["at"] = flow["look"]["certified"]["at"][:10]
    json.dump(out, open(sys.argv[1], "w"), indent=1, default=str, ensure_ascii=False)
    print(len(out["weeks"]), "weeks:", out["weeks"][0]["from"], "…", out["weeks"][-1]["to"])
    for week in out["weeks"]:
        m = week["supply-places"]
        print(
            week["to"][:10],
            {k: v["value"] for k, v in m["stock"].items()},
            "| moves:",
            [(t["from"][:3], t["to"][:3], t["objects"]["value"]) for t in m["transitions"]],
            "| counted:",
            m["counted"]["value"],
            "| late:",
            {k: v["share"].get("value") for k, v in (m["late"] or {}).items()},
        )


if __name__ == "__main__":
    main()
