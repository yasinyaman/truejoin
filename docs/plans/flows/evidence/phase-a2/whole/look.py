"""The whole-system check of phase A2, by the routes: the same figure by several ways, the
callers, what changes at run time, the trail. Against setup.py's server on 127.0.0.1:8891.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/evidence/phase-a2/whole/look.py

Prints one line a look: `agrees` or `DIFFERS`/`UNEXPECTED`, and what was seen. Every key is a
made-up sample of config.yaml.
"""

from __future__ import annotations

import asyncio
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import asyncpg
import httpx

B = "http://127.0.0.1:8891"
P = f"{B}/api/v1"
KEYS = {
    "dpo": "sys-dpo-key-000000000000002",  # reads, exempt from masks
    "chief": "sys-chief-key-0000000000006",  # administrator, exempt from masks
    "admin": "sys-admin-key-0000000000004",  # administrator, masked
    "analyst": "sys-analyst-key-00000000003",  # reads, masked
    "tenant_a": "sys-tenant-a-key-0000000001",  # row rules on the smoke database's tables
    "asker": "sys-query-only-key-00000005",  # may query, may not read
}
AUDIT = Path("/tmp/phase-a2/sys/logs/audit.jsonl")
found = 0


def as_(who: str | None) -> httpx.Client:
    headers = {"X-API-Key": KEYS[who]} if who in KEYS else ({"X-API-Key": who} if who else {})
    return httpx.Client(headers=headers, trust_env=False, timeout=60)


def said(ok: bool, what: str) -> None:
    global found
    found += not ok
    print(f"{'agrees    ' if ok else 'DIFFERS   '} {what}")


def events() -> list[dict]:
    return [json.loads(line) for line in AUDIT.read_text().splitlines() if line.strip()]


async def by_sql(database: str, sql: str) -> int:
    conn = await asyncpg.connect(host="127.0.0.1", port=5544, user="flows", password="flows", database=database)
    try:
        return await conn.fetchval(sql)
    finally:
        await conn.close()


def main() -> None:
    today = datetime.combine(date.today(), datetime.min.time())
    window = {"from": (today - timedelta(days=29)).isoformat(), "to": (today + timedelta(days=1)).isoformat()}
    dpo = as_("dpo")
    chief = as_("chief")

    print("# 0. The least group is the console's to set (the file says none): 5 by default, 1 for these looks")
    before = dpo.get(f"{P}/flows/supply-chain/metrics", params={"database": "supply", **window}).json()
    bare = chief.put(f"{P}/settings", json={"changes": {"settings.flows.min_group": 1}})
    said(before["least"] == 5 and bare.status_code in (400, 409, 422), f"by default the least is {before['least']}; lowering it without the path typed back: {bare.status_code} {bare.text[:140]}")
    typed = chief.put(f"{P}/settings", json={"changes": {"settings.flows.min_group": 1}, "confirm": ["settings.flows.min_group"]})
    said(typed.status_code == 200, f"with it typed back: {typed.status_code} {typed.text[:120] if typed.status_code != 200 else ''}")

    print("# 1. One figure, several ways (supply-chain; the window is the screen's: thirty days up to the end of today)")
    stage = dpo.get(f"{P}/flows/supply-chain/metrics", params={"database": "supply", **window}).json()
    place = dpo.get(f"{P}/flows/supply-chain/metrics", params={"database": "supply", "by": "place", **window}).json()
    look = dpo.get(f"{P}/flows/supply-chain", params={"database": "supply"}).json()
    counted = stage["counted"]["value"]
    mine = asyncio.run(by_sql("screen_supply_8891", "SELECT count(*) FROM purchase_order WHERE state <> 'cancel'"))
    olap = dpo.post(f"{B}/olap/query", json={"sql": "SELECT count(*) AS n FROM supply.purchase_order WHERE state <> 'cancel'"}).json()["rows"][0]["n"]
    tool = dpo.post(f"{B}/olap/tools/query_data", json={"sql": "SELECT count(*) AS n FROM supply.purchase_order WHERE state <> 'cancel'"})
    gate = dpo.get(f"{P}/supply/purchase_order", params={"limit": 100}).json()
    gate_n = sum(1 for row in gate["items"] if row["state"] != "cancel")
    said(counted == mine == olap == gate_n == place["counted"]["value"], f"orders that count: flow by stage {counted}, by place {place['counted']['value']}, my SQL at the database {mine}, /olap/query {olap}, REST gateway rows {gate_n} of {gate['total']}")
    try:
        tool_n = json.dumps(tool.json())
        said(f'"n": {mine}' in tool_n or f'"n":{mine}' in tool_n, f"the same through the tool route /olap/tools/query_data: status {tool.status_code}, {tool_n[:120]}")
    except ValueError:
        said(False, f"/olap/tools/query_data: status {tool.status_code}, {tool.text[:120]}")

    # A stage that names no place is a place of its own, called as the stage is.
    of = {s["id"]: s.get("place") or s["id"] for s in look["definition"]["stages"]}
    sums: dict[str, int] = {}
    for sid, figure in stage["stock"].items():
        sums[of[sid]] = sums.get(of[sid], 0) + figure["value"]
    shown = {name: figure["value"] for name, figure in place["stock"].items()}
    said(sums == shown, f"what stands in a place is the sum of its stages: by stage {sums}, by place {shown}")
    said(sum(shown.values()) <= counted, f"and no more stand in places ({sum(shown.values())}) than count ({counted})")

    goal = stage.get("goal")
    said(goal is not None and goal["reached"] == stage["inflow"][goal["stage"]], f"the goal's reached is its stage's inflow: {goal and goal['reached']} and {goal and stage['inflow'][goal['stage']]}")
    said("goal" not in place, f"the place view carries no goal: keys {sorted(place)}")

    for by, apart in (("stage", stage), ("place", place)):
        past = dpo.get(f"{P}/flows/supply-chain/history", params={"database": "supply", "to": window["to"], "every": 30, "count": 1, "by": by}).json()
        moment = past["moments"][0]
        said(moment["stock"] == apart["stock"] and moment["counted"] == apart["counted"] and moment["inflow"] == apart["inflow"], f"a history of one moment of thirty days is /metrics of that window, by {by}: from {moment['from']} to {moment['to']}")
    weeks = dpo.get(f"{P}/flows/supply-chain/history", params={"database": "supply", "to": window["to"], "by": "place"}).json()
    last = weeks["moments"][-1]
    said(last["stock"] == place["stock"], f"the last of the eight weeks stands where the window ends: {[(k, v['value']) for k, v in last['stock'].items()]}")

    delivered = asyncio.run(by_sql("screen_supply_8891", "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'"))
    held = dpo.get(f"{B}/olap/sources").json()
    loaded = [t["name"] for s in held["sources"] for t in s["tables"] if t["loaded"]]
    said(loaded in ([], ["supply.purchase_order"]), f"the analytics store holds nothing the flows read ({delivered} tables at the source): loaded {loaded} (purchase_order only by my own /olap/query above)")

    print("# 2. The callers")
    for who, expect in (("dpo", 200), ("chief", 200), ("analyst", 403), ("admin", 403), ("tenant_a", 403), ("asker", 403), (None, 401), ("no-such-key", 401)):
        with as_(who) as c:
            got = [
                c.get(f"{P}/flows", params={"database": "supply"}).status_code,
                c.get(f"{P}/flows/supply-chain", params={"database": "supply"}).status_code,
                c.get(f"{P}/flows/supply-chain/metrics", params={"database": "supply", **window}).status_code,
                c.get(f"{P}/flows/supply-chain/metrics", params={"database": "supply", "by": "place", **window}).status_code,
                c.get(f"{P}/flows/supply-chain/history", params={"database": "supply"}).status_code,
            ]
            said(set(got) == {expect}, f"{who or 'no key'}: list, look, metrics, by place, history -> {got} (expected {expect} each)")
    body = {"positions": {"requested": [0.0, 240.0]}}
    for who, expect in (("dpo", 403), ("analyst", 403), ("admin", 403), ("tenant_a", 403), (None, 401), ("chief", 200)):
        with as_(who) as c:
            put = c.put(f"{P}/flows/supply-chain/layout", params={"database": "supply"}, json=body)
            said(put.status_code == expect, f"{who or 'no key'} saves a position: {put.status_code} (expected {expect}) {put.text[:110] if put.status_code != 200 else ''}")
    with as_("chief") as c:
        after = c.get(f"{P}/flows/supply-chain", params={"database": "supply"}).json()
        said(after["positions"]["requested"] == [0.0, 240.0], f"the saved position is what the look gives: {after['positions']['requested']} (was {look['positions']['requested']})")
        said(after["digest"] == look["digest"], "and the digest did not change")
        again = dpo.get(f"{P}/flows/supply-chain/metrics", params={"database": "supply", **window}).json()
        said(again == stage, "and the figures are the same to the letter")
        gone = c.delete(f"{P}/flows/supply-chain/layout", params={"database": "supply"})
        back = c.get(f"{P}/flows/supply-chain", params={"database": "supply"}).json()
        said(gone.status_code == 200 and back["positions"] == look["positions"], f"as certified again: {gone.status_code}, positions as they were")

    print("# 3. What changes at run time")
    with as_("chief") as c:
        changed = c.put(f"{P}/settings", json={"changes": {"settings.flows.min_group": 3}, "confirm": ["settings.flows.min_group"]})
        said(changed.status_code == 200, f"min_group set to 3 from the console's route: {changed.status_code} {changed.text[:100] if changed.status_code != 200 else ''}")
        held_back = dpo.get(f"{P}/flows/supply-chain/metrics", params={"database": "supply", **window}).json()
        below = {k: v for k, v in held_back["stock"].items() if v.get("below")}
        small = {k: v["value"] for k, v in stage["stock"].items() if v["value"] is not None and 0 < v["value"] < 3}  # none at all is given, as 0
        said(held_back["least"] == 3 and set(below) == set(small), f"the next read holds back what is under three: least {held_back['least']}, held back {sorted(below)}, under three before {small}")
        past = dpo.get(f"{P}/flows/supply-chain/history", params={"database": "supply", "to": window["to"]}).json()
        said(past["least"] == 3 if "least" in past else False, f"and so does the history: least {past.get('least')}")
        back = c.put(f"{P}/settings", json={"changes": {"settings.flows.min_group": 1}, "confirm": ["settings.flows.min_group"]})
        again = dpo.get(f"{P}/flows/supply-chain/metrics", params={"database": "supply", **window}).json()
        said(back.status_code == 200 and again == stage, f"put back: {back.status_code}, and the figures are as before to the letter")

        taken = c.post(f"{P}/databases", json={"name": "flows", "type": "postgresql", "host": "127.0.0.1", "port": 5544, "database": "screen_supply_8891", "username": "flows", "password": "flows", "options": {"ssl": False}})
        said(taken.status_code in (400, 409, 422), f"a database called 'flows' is refused: {taken.status_code} {taken.text[:120]}")
        added = c.post(f"{P}/databases", json={"name": "supply2", "type": "postgresql", "host": "127.0.0.1", "port": 5544, "database": "screen_supply_8891", "username": "flows", "password": "flows", "options": {"ssl": False}})
        said(added.status_code in (200, 201), f"a database added while running (the same tables under another name): {added.status_code} {added.text[:100] if added.status_code > 201 else ''}")
        listed = dpo.get(f"{P}/flows", params={"database": "supply2"})
        said(listed.status_code == 200, f"its flows are listed: {listed.status_code} {[(f['name'], f['fit']) for f in listed.json().get('flows', [])] if listed.status_code == 200 else listed.text[:150]}")
        read = dpo.get(f"{P}/flows/supply-chain/metrics", params={"database": "supply2", **window})
        said(read.status_code in (200, 404, 409), f"and a read of one there: {read.status_code} {read.text[:160] if read.status_code != 200 else 'counted ' + str(read.json()['counted'])}")
        several = dpo.get(f"{P}/flows")
        said(several.status_code == 422 or several.status_code == 400, f"with several databases and none named: {several.status_code} {several.text[:110]}")
        removed = c.delete(f"{P}/databases/supply2")
        after = dpo.get(f"{P}/flows", params={"database": "supply2"})
        said(removed.status_code in (200, 204) and after.status_code == 404, f"removed: {removed.status_code}; its flows then: {after.status_code} {after.text[:100]}")
        still = dpo.get(f"{P}/flows/supply-chain/metrics", params={"database": "supply", **window}).json()
        said(still == stage, "and the first database's figures are as before")

    print("# 4. The trail")
    trail = events()
    flows = [e for e in trail if "flow" in json.dumps(e)]
    kinds: dict[str, int] = {}
    for e in flows:
        key = f"{e.get('action')} {e.get('status_code', e.get('status', ''))} {e.get('resource', e.get('table', ''))}"[:60]
        kinds[key] = kinds.get(key, 0) + 1
    print("           events that name a flow, by action, status and resource:")
    for key, n in sorted(kinds.items()):
        print(f"             {n:3d}  {key}")
    text = AUDIT.read_text()
    leaked = [w for w in ("SELECT", "tj_", "purchase_order WHERE", "240.0", "positions", "sys-") if w in text]
    said(not leaked, f"no SQL, step name, position or key in the trail: found {leaked}")
    log = Path("/tmp/phase-a2/sys/logs/serve.log").read_text()
    leaked = [w for w in ("sys-dpo", "sys-chief", "password", "flows:flows", "SELECT count") if w in log]
    said(not leaked, f"no key, password or statement in the server's log: found {leaked}")
    print(f"# {found} looks did not agree")


if __name__ == "__main__":
    main()
