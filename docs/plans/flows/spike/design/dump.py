"""What the flow routes answer for both sample worlds: the data the design is drawn from."""

import json
import sys
import tempfile
from pathlib import Path

from tests.flows.support import load_world
from tests.flows.test_routes import Site

out = {}
for world, flow in (("tedarik", "supply-chain"), ("musteri", "lead-to-payment")):
    moments = load_world(world).expected["moments"]
    with tempfile.TemporaryDirectory() as tmp:
        site = Site(Path(tmp), world, least=int(sys.argv[1]))
        look = site.get(f"/flows/{flow}").json()
        keys = sorted(moments)
        window = {"from": moments.get("june_start") or moments[keys[0]], "to": moments["as_of"]}
        figures = site.client.get(
            f"/flows/{flow}/metrics", headers={"X-API-Key": "k-reader"}, params=window
        ).json()
        out[world] = {"look": look, "metrics": figures, "moments": moments}
json.dump(out, open(sys.argv[2], "w"), indent=1, default=str)
for world, got in out.items():
    look, m = got["look"], got["metrics"]
    print(world, "| stages:", [s["id"] for s in look["definition"]["stages"]])
    print("  positions:", look["positions"])
    print("  keys of metrics:", sorted(m))
    print(
        "  counted:",
        m.get("counted"),
        "| least:",
        m.get("least"),
        "| window:",
        m.get("from"),
        m.get("to"),
    )
    print("  stock:", {k: v.get("value", "below") for k, v in m["stock"].items()})
    print(
        "  transitions:",
        [
            (
                t["from"],
                t["to"],
                t["objects"].get("value", "below"),
                t["median_days"].get("value", "below"),
            )
            for t in m["transitions"]
        ],
    )
    print(
        "  measures:",
        {
            k: {
                a: {s: v.get("value", "below") for s, v in (b or {}).items()}
                if isinstance(b, dict)
                else b
                for a, b in x.items()
            }
            for k, x in m["measures"].items()
        },
    )
    print("  late:", m.get("late"))
