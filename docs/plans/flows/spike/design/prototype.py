"""A dashboard for one flow, as proposed (A2.0): one self-contained page that moves.

    python3 docs/plans/flows/spike/design/prototype.py BUCKETS.json CARBON_ICONS OUT.html

``BUCKETS.json`` is what ``buckets.py`` wrote (the routes' answers, week by week, for the supply
world's seven stages and its five places); ``CARBON_ICONS`` an unpacked ``@carbon/icons``
(Apache-2.0). Every figure on the page is one of those answers. What the page works out itself
is said on it: the average a stock is held against, and how many dots a line carries.

A proposal to look at, not the console's code: scripts and styles are in the page.
"""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
PLEX = (HERE / "../../../../../truejoin/adapters/inbound/http/console/vendor/plex").resolve()

NAMES = {
    "vendor": "Satıcı", "warehouse": "Depo", "factory": "Fabrika", "customer": "Müşteri", "returned": "İade",
    "requested": "Talep", "approved": "Onay", "received": "Kabul", "stored": "Depo",
    "produced": "Üretim", "delivered": "Teslim",
}  # fmt: skip
ICONS = {"vendor": "delivery-truck", "warehouse": "inventory-management", "factory": "industry",
         "customer": "customer", "returned": "return"}  # fmt: skip
MONTHS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def value(figure: dict[str, Any] | None) -> Any:
    return None if figure is None else figure.get("value")


def frame(label: str, got: dict[str, Any], flows: tuple[str, str]) -> dict[str, Any]:
    """One window as the page needs it: the routes' figures, picked, none changed."""
    out: dict[str, Any] = {
        "label": label,
        "from": got[flows[0]]["from"][:10],
        "to": got[flows[0]]["to"][:10],
    }
    for key, name in zip(("P", "F"), flows, strict=True):
        m = got[name]
        out[key] = {
            "counted": value(m["counted"]),
            "stock": {k: value(v) for k, v in m["stock"].items()},
            "inflow": {k: value(v) for k, v in m["inflow"].items()},
            "outflow": {k: value(v) for k, v in m["outflow"].items()},
            "amount": {k: value(v) for k, v in m["measures"]["amount"]["amount"].items()},
            "moves": [
                {
                    "f": t["from"],
                    "t": t["to"],
                    "n": value(t["objects"]),
                    "d": value(t["median_days"]),
                }
                for t in m["transitions"]
            ],
            "late": {
                k: {"share": value(v["share"]), "judged": value(v["judged"])}
                for k, v in (m["late"] or {}).items()
            },
        }
    return out


def day(text: str) -> str:
    return f"{int(text[8:10])} {MONTHS[int(text[5:7]) - 1]}"


def main() -> None:
    buckets = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    icons = Path(sys.argv[2])
    flows = ("supply-places", "supply-chain")
    whole = {name: buckets["flows"][name]["whole"] for name in flows}
    frames = [frame("30 gün", whole, flows)]
    frames += [frame(day(week["to"]), week, flows) for week in buckets["weeks"]]
    look = buckets["flows"]["supply-places"]["look"]
    data = {
        "name": look["name"], "title": (look.get("title") or {}).get("tr"), "database": look["database"], "digest": look["digest"],
        "certified": look["certified"], "places": buckets["places"], "names": NAMES,
        "positions": look["positions"], "frames": frames,
        "evidence": {s["id"]: s["evidence"]["source"] for s in look["definition"]["stages"]},
    }  # fmt: skip
    pict = {}
    for place, name in {**ICONS, "warning": "warning--alt"}.items():
        text = (icons / "svg" / "32" / f"{name}.svg").read_text(encoding="utf-8")
        pict[place] = text[text.index(">") + 1 : text.rindex("</svg>")]
    fonts = {
        name: base64.b64encode((PLEX / f"{name}.woff2").read_bytes()).decode()
        for name in ("IBMPlexSans-Regular", "IBMPlexSans-SemiBold")
    }
    page = (HERE / "prototype.html").read_text(encoding="utf-8")
    page = page.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False))
    page = page.replace("/*ICONS*/null", json.dumps(pict))
    for name, encoded in fonts.items():
        page = page.replace(f"FONT:{name}", f"data:font/woff2;base64,{encoded}")
    Path(sys.argv[3]).write_text(page, encoding="utf-8")
    print(sys.argv[3], len(page) // 1024, "kB;", len(frames), "frames")


if __name__ == "__main__":
    main()
