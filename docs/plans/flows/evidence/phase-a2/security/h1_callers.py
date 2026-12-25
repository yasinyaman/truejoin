"""Point 1: who may call each route of flows, new and old, for every kind of caller.

    .venv/bin/python docs/plans/flows/evidence/phase-a2/security/h1_callers.py [port] > h1.txt

Against serve_sec.py (masks on; least 1). For each caller and flow: the status of every route,
how many events each request left in the trail, and three rules held over the whole table:

 R1  history, by=place, months and the look give a caller a flow exactly when /metrics by stage does
     (a flow of today's states has no history: 409 for whoever may read it);
 R2  PUT and DELETE …/layout answer 200 only to a caller who holds `admin` and is given the look;
 R3  nothing a refused answer says holds a column, a label, SQL or a figure.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8881
BASE = f"http://127.0.0.1:{PORT}/api/v1"
TRAIL = Path(f"/tmp/sec-a2/{PORT}/audit.jsonl")
CALLERS = [
    None, "WRONG", "noread", "reader", "admin", "adminonly", "all", "ruled", "ruled-admin",
    "masked", "masked-admin", "finance", "finance-admin", "tenant", "tenant-ruled",
]  # fmt: skip
ADMINS = {"admin", "all", "masked-admin", "finance-admin", "ruled-admin", "adminonly"}
FLOWS = ["supply-chain", "supply-plain", "work-orders", "no-such-flow"]
WINDOW = {"from": "2026-11-24T00:00:00", "to": "2026-12-25T00:00:00"}
NEVER = ("amount_total", "money", "person_name", "SELECT", "tj_", "purchase_order.name", "/tmp/")
STAGE_OF = {"supply-chain": "requested", "supply-plain": "requested", "work-orders": "waiting"}
PLACE_OF = {"supply-chain": "vendor", "supply-plain": "vendor"}


def events() -> int:
    return len(TRAIL.read_text(encoding="utf-8").splitlines()) if TRAIL.exists() else 0


def main() -> None:
    client = httpx.Client(timeout=120)
    table: dict[tuple[str, str], dict[str, int]] = {}
    said: list[tuple[str, str, str, int, str]] = []
    for caller in CALLERS:
        headers = {} if caller is None else {"X-API-Key": f"sample-sec-a2-{caller}"}
        if caller == "WRONG":
            headers = {"X-API-Key": "sample-sec-a2-not-a-key"}
        who = str(caller)

        def ask(route: str, method: str, path: str, flow: str = "", **kwargs) -> httpx.Response:
            before = events()
            answer = client.request(method, BASE + path, headers=headers, **kwargs)
            left = events() - before
            table.setdefault((who, flow), {})[route] = answer.status_code
            table[who, flow][route + "#events"] = left
            if answer.status_code != 200:
                said.append((who, flow, route, answer.status_code, answer.text[:300]))
            return answer

        ask("list", "GET", "/flows", params={"database": "supply"})
        for flow in FLOWS:
            q = {"database": "supply"}
            look = ask("look", "GET", f"/flows/{flow}", flow, params=q)
            if look.status_code == 200:
                body = look.json()
                new = [k for k in ("places", "place_positions", "icons") if k in body]
                goal = body["definition"].get("goal")
                table[who, flow]["look.new"] = len(new) * 10 + (1 if goal else 0)
            ask("metrics", "GET", f"/flows/{flow}/metrics", flow, params={**q, **WINDOW})
            got = ask(
                "metrics.place", "GET", f"/flows/{flow}/metrics", flow,
                params={**q, **WINDOW, "by": "place"},
            )  # fmt: skip
            if got.status_code == 200:
                table[who, flow]["goal.in.place"] = int("goal" in got.json())
            ask("history", "GET", f"/flows/{flow}/history", flow, params=q)
            ask("history.place", "GET", f"/flows/{flow}/history", flow, params={**q, "by": "place"})
            ask(
                "history.months", "GET", f"/flows/{flow}/history", flow,
                params={**q, "unit": "months", "every": 1, "count": 3},
            )  # fmt: skip
            stage = STAGE_OF.get(flow, "requested")
            drawing = {"positions": {stage: [0.0, 600.0]}, "place_positions": {}}
            ask("put", "PUT", f"/flows/{flow}/layout", flow, params=q, json=drawing)
            if flow in PLACE_OF:
                drawing = {"positions": {}, "place_positions": {PLACE_OF[flow]: [0.0, 600.0]}}
                ask("put.place", "PUT", f"/flows/{flow}/layout", flow, params=q, json=drawing)
            ask("delete", "DELETE", f"/flows/{flow}/layout", flow, params=q)

    routes = [
        "list", "look", "metrics", "metrics.place", "history", "history.place", "history.months",
        "put", "put.place", "delete",
    ]  # fmt: skip
    print("status (events left in the trail) by caller, flow and route\n")
    print(f"{'caller':<14}{'flow':<14}" + "".join(f"{r:<16}" for r in routes))
    for (who, flow), row in table.items():
        cells = "".join(
            f"{(str(row[r]) + ' (' + str(row[r + '#events']) + ')') if r in row else '-':<16}"
            for r in routes
        )
        extra = "".join(
            f" {k}={row[k]}" for k in ("look.new", "goal.in.place") if k in row
        )
        print(f"{who:<14}{flow or '(list)':<14}{cells}{extra}")

    print("\nR1: the new reads follow /metrics by stage")
    bad = 0
    for (who, flow), row in table.items():
        if not flow:
            continue
        base = row["metrics"]
        for route in ("look", "metrics.place", "history", "history.place", "history.months"):
            want = base
            if flow == "work-orders" and route.startswith("history") and base == 200:
                want = 409
            if row[route] != want:
                bad += 1
                print(f"  DIFFERS {who} {flow} {route}: {row[route]}, metrics by stage {base}")
    print(f"  {bad} differ")

    print("\nR2: the layout routes answer 200 only to admin who is given the look")
    bad = 0
    for (who, flow), row in table.items():
        if not flow:
            continue
        may = who in ADMINS and row["look"] == 200
        for route in ("put", "put.place", "delete"):
            if route in row and (row[route] == 200) != may:
                # a place of a flow is 200 only where the flow has it
                bad += 1
                print(f"  DIFFERS {who} {flow} {route}: {row[route]}, admin+look {may}")
    print(f"  {bad} differ")

    print("\nR3: what the refusals say (each text once), and whether any holds what it must not")
    seen: dict[str, list[str]] = {}
    for who, flow, route, status, text in said:
        seen.setdefault(f"{status} {text}", []).append(f"{who}/{flow}/{route}")
    leaks = 0
    for text, where in seen.items():
        leak = [word for word in NEVER if word in text]
        leaks += bool(leak)
        print(f"  {text}\n      x{len(where)}, first {where[0]}" + (f"  LEAK {leak}" if leak else ""))
    print(f"  {leaks} hold a word of {NEVER}")

    print("\nthe trail's events of this run, by status, action and what they name")
    kinds: dict[str, int] = {}
    for line in TRAIL.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if event.get("request_id") is None and "flow" not in event:
            continue
        key = json.dumps(
            {k: event.get(k) for k in ("action", "status", "actor", "flow", "table", "change")},
            sort_keys=True,
        )
        kinds[key] = kinds.get(key, 0) + 1
    for key, number in sorted(kinds.items()):
        print(f"  x{number} {key}")


main()
