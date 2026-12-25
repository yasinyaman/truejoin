"""The planner's check of saving where a flow is drawn, with inputs of its own.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/redraw/verify_build.py

The customer world (the build's own tests use the supply world), its flow gathered into places,
asked through the routes as the tests ask them (DuckDB). Callers, bodies and numbers are this
script's; the keys are made up.
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.support import load_world
from tests.flows.test_routes import ELSEWHERE, Site
from truejoin.application.settings import ApiKeyConfig, AuthConfig
from truejoin.domain.flows.flow import Flow

WORLD, NAME = "musteri", "lead-to-payment"
LOOK, LAYOUT = f"/flows/{NAME}", f"/flows/{NAME}/layout"
AUTH = AuthConfig(
    enabled=True,
    api_keys=[
        ApiKeyConfig(key="p-boss", name="boss", permissions=["read", "admin"]),
        ApiKeyConfig(key="p-reader", name="reader", permissions=["read"]),
        ApiKeyConfig(key="p-admin-only", name="only", permissions=["admin"]),
        ApiKeyConfig(key="p-all", name="all", permissions=["all"]),
        ApiKeyConfig(key="p-ruled", name="ruled", permissions=["all"], row_filters=ELSEWHERE),
        ApiKeyConfig(key="p-writer", name="writer", permissions=["read", "create", "update", "delete", "query", "audit"]),
    ],
)
#: Numbers nothing else in an answer, an event or a log has.
ODD = (7319.25, 4861.75)
ok = True


def say(what: str, good: bool, more: str = "") -> None:
    global ok
    ok &= good
    print(("ok   " if good else "FAIL ") + what + (" " + more if more else ""))


def call(site: Site, method: str, path: str = LAYOUT, body: Any = None, key: str | None = "p-boss") -> Any:
    headers = {"X-API-Key": key} if key else {}
    if method == "GET":
        return site.client.get(path, headers=headers)
    if method == "DELETE":
        return site.client.delete(path, headers=headers)
    sent = body if isinstance(body, str | bytes) else json.dumps(body)
    return site.client.put(path, content=sent, headers={**headers, "Content-Type": "application/json"})


def tree(folder: Path) -> list[str]:
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file())


def main() -> None:
    heard = io.StringIO()
    logging.getLogger().addHandler(logging.StreamHandler(heard))
    with tempfile.TemporaryDirectory() as tmp:
        site = Site(Path(tmp), WORLD, auth=AUTH, least=1)
        placed = gathered(load_world(WORLD).flows[NAME], PLACES[WORLD])
        asyncio.run(site.served.flows.certify(placed, WORLD, by="planner"))
        kept = site.served.flows.kept_as(NAME)
        certified = Path(site.served.folder) / f"{kept.name}.yaml"
        beside = Path(site.served.folder) / f"{kept.name}.layout.json"
        was = certified.read_bytes()
        before = call(site, "GET", LOOK).json()
        metrics = site.get(f"/flows/{NAME}/metrics", key="p-boss").json()
        history = site.get(f"/flows/{NAME}/history", key="p-boss").json()
        at, places = before["positions"], before["place_positions"]
        stages = list(at)
        a, b = stages[1], stages[2]

        # -- who
        events = len(site.served.events())
        codes = {
            "no key": call(site, "PUT", body={"positions": {a: list(ODD)}}, key=None).status_code,
            "read only": call(site, "PUT", body={"positions": {a: list(ODD)}}, key="p-reader").status_code,
            "admin without read": call(site, "PUT", body={"positions": {a: list(ODD)}}, key="p-admin-only").status_code,
            "everything but admin": call(site, "PUT", body={"positions": {a: list(ODD)}}, key="p-writer").status_code,
            "all, with row rules": call(site, "PUT", body={"positions": {a: list(ODD)}}, key="p-ruled").status_code,
            "read only, DELETE": call(site, "DELETE", key="p-reader").status_code,
            "all, with row rules, DELETE": call(site, "DELETE", key="p-ruled").status_code,
        }
        say("nobody without `admin` and `read`, and nobody with row rules, draws", list(codes.values()) == [401, 403, 403, 403, 403, 403, 403], json.dumps(codes))
        refused = [(e.get("actor"), e.get("status")) for e in site.served.events()[events:]]
        # A missing permission is refused before any route's own code, here as on every route
        # of the product, and leaves no event; a caller with row rules is refused by the flows'
        # own code, and does.
        say("the two calls refused for row rules are in the trail with 403; a missing permission leaves no event, as on every route", refused == [("ruled", 403), ("ruled", 403)], str(refused))

        say("nothing was kept for them, and the look is what it was", not beside.exists() and call(site, "GET", LOOK).json() == before)

        # -- a good one: two stages swap their cells, and a place moves below the others
        events = len(site.served.events())
        low = max(y for _, y in places.values()) + 120
        body = {"positions": {a: at[b], b: at[a]}, "place_positions": {"offer": [places["offer"][0], low]}}
        answer = call(site, "PUT", body=body)
        after = call(site, "GET", LOOK).json()
        say("two stages swap cells and a place moves: 200, and the answer is the look", answer.status_code == 200 and answer.json() == after, str(answer.status_code))
        moved = after["positions"][a] == at[b] and after["positions"][b] == at[a] and after["place_positions"]["offer"] == [places["offer"][0], low]
        rest = all(after["positions"][s] == at[s] for s in stages if s not in (a, b)) and all(after["place_positions"][p] == places[p] for p in places if p != "offer")
        say("the three stand where they were said, the others where they were", moved and rest)
        same = {k: v for k, v in after.items() if k not in ("positions", "place_positions")} == {k: v for k, v in before.items() if k not in ("positions", "place_positions")}
        say("digest, certification, rules, definition in the look: as they were", same)
        say("/metrics and /history to the letter what they were", site.get(f"/flows/{NAME}/metrics", key="p-boss").json() == metrics and site.get(f"/flows/{NAME}/history", key="p-boss").json() == history)
        say("the certified file is what it was, byte for byte", certified.read_bytes() == was)
        kept_beside = json.loads(beside.read_text(encoding="utf-8"))
        say("beside it one file, holding a format, a time and positions and nothing else", sorted(kept_beside) == ["format", "place_positions", "positions", "saved_at"], str(sorted(kept_beside)))
        new = site.served.events()[events:]
        one = [e for e in new if e.get("change", "").startswith("flow layout")]
        say("one `update` event: the flow, its digest and `3 positions`", len(one) == 1 and one[0]["action"] == "update" and one[0]["flow"] == NAME and one[0]["change"] == f"flow layout {before['digest']}: 3 positions" and one[0]["actor"] == "boss" and one[0]["status"] == 200, json.dumps(one[0] if one else None)[:260])

        # -- bodies that are refused
        events = len(site.served.events())
        free = [at[a][0], max(y for _, y in at.values()) + 360]
        bad = {
            "nothing": {},
            "nothing in a part": {"positions": {}},
            "a key that is none": {"positions": {a: free}, "icons": {a: "user"}},
            "a list": [1, 2],
            "words": "draw it there",
            "one number": {"positions": {a: [1]}},
            "three numbers": {"positions": {a: [1, 2, 3]}},
            "a number in quotes": {"positions": {a: ["1", 2]}},
            "true for a number": {"positions": {a: [True, 2]}},
            "NaN": '{"positions": {"%s": [NaN, 0]}}' % a,
            "Infinity": '{"positions": {"%s": [Infinity, 0]}}' % a,
            "a number past every float": '{"positions": {"%s": [1e400, 0]}}' % a,
            "beyond the bound": {"positions": {a: [100000.5, 0]}},
            "a name the flow has not": {"positions": {"nowhere": free}},
            "a place's name among the stages": {"positions": {"offer": free}},
            "a stage's name among the places": {"place_positions": {a: free}},
            "over a stage that is not said": {"positions": {stages[3]: after["positions"][stages[4]]}},
            "two said in one cell": {"positions": {a: free, b: free}},
            "seventy thousand bytes": json.dumps({"positions": {a: free}, "x": "y" * 70_000}),
            "not JSON": "{{{",
            "a thousand and one names": {"positions": {f"s{n}": [0, 0] for n in range(1001)}},
        }
        got = {label: call(site, "PUT", body=body).status_code for label, body in bad.items()}
        wrong = {label: code for label, code in got.items() if code != 422}
        say(f"{len(bad)} bodies refused with 422", not wrong, json.dumps(wrong))
        say("none of them changed the look", call(site, "GET", LOOK).json() == after)
        new = site.served.events()[events:]
        say("each refusal is one event with its status", len([e for e in new if e.get("status") == 422]) == len(bad), f"{len([e for e in new if e.get('status') == 422])} of {len(bad)}")

        # A name said twice in one body is JSON's own matter: the last one counts.
        twice = call(site, "PUT", body='{"positions": {"%s": [0, 2400], "%s": [240, 2400]}}' % (a, a))
        say("a name said twice in one body: accepted, the last one kept (JSON's own rule; not refused)", twice.status_code == 200 and twice.json()["positions"][a] == [240, 2400], str(twice.status_code))
        call(site, "PUT", body={"positions": {a: after["positions"][a]}})

        # -- names that are no flow, or no name
        events, files = len(site.served.events()), tree(Path(tmp))
        names = {"no-such-flow": 404, "..": None, "%2e%2e%2f%2e%2e%2fetc": None, "a" * 200: None, "lead-to-payment%00": None, f"{kept.name}": 404}
        got = {n: (call(site, "PUT", f"/flows/{n}/layout", {"positions": {a: free}}).status_code, call(site, "DELETE", f"/flows/{n}/layout").status_code) for n in names}
        good = all(code[0] in (404, 405, 422) and code[1] in (404, 405, 422) for code in got.values()) and got["no-such-flow"] == (404, 404)
        say("a name that is no flow or no name is answered 404 (never 200), the store's own name too", good, json.dumps({k[:24]: v for k, v in got.items()}))
        say("and no file came to be anywhere", tree(Path(tmp)) [:0] == [] and [f for f in tree(Path(tmp)) if f not in files and "audit" not in f] == [])

        # -- a file beside that somebody planted
        outside = Path(tmp) / "outside.txt"
        outside.write_text("not to be touched", encoding="utf-8")
        beside.unlink()
        os.symlink(outside, beside)
        through = call(site, "GET", LOOK).json()
        say("a link planted beside the flow: the look is as certified and says nothing of what it points to", through == before and "not to be touched" not in json.dumps(through))
        answer = call(site, "PUT", body={"positions": {a: free}})
        say("saving then: the file it pointed to is untouched", outside.read_text(encoding="utf-8") == "not to be touched" and answer.status_code in (200, 409, 422, 500), f"{answer.status_code}; beside is a link: {beside.is_symlink()}")
        if beside.is_symlink() or not beside.exists():
            beside.unlink(missing_ok=True)
            call(site, "PUT", body={"positions": {a: free}})

        # -- many at once: none is lost. On one loop, as the server runs them: the harness's
        # source cannot be asked from several threads (eight looks at once fail there too).
        call(site, "DELETE")
        base = max(y for _, y in at.values()) + 1200

        async def at_once() -> list[Any]:
            flows = site.served.flows
            return await asyncio.gather(
                *(flows.redraw(NAME, WORLD, {s: (at[s][0], base + 120.0 * n)}, {}) for n, s in enumerate(stages)),
                return_exceptions=True,
            )

        done = asyncio.run(at_once())
        failed = [type(d).__name__ for d in done if isinstance(d, Exception)]
        final = call(site, "GET", LOOK).json()["positions"]
        kept_all = all(final[s] == [at[s][0], base + 120 * n] for n, s in enumerate(stages) if not isinstance(done[n], Exception))
        say(f"{len(stages)} savings at once on one loop: every one that was answered is kept", kept_all and set(failed) <= {"FlowBusyError"}, f"{len(stages) - len(failed)} answered, refused as busy: {len(failed)}")

        # -- taken back, twice
        events = len(site.served.events())
        first, second = call(site, "DELETE"), call(site, "DELETE")
        say("DELETE: drawn as certified, the file beside gone; again: the same answer", first.status_code == 200 and first.json() == before and second.json() == before and not beside.exists())
        new = [e for e in site.served.events()[events:] if e.get("change", "").startswith("flow layout")]
        say("each a `flow layout …: as certified` event", len(new) == 2 and all(e["change"].endswith(": as certified") for e in new))

        # -- certified again under the name
        call(site, "PUT", body={"positions": {a: list(ODD)}, "place_positions": {"offer": [places["offer"][0], low]}})
        again = Flow.model_validate(placed.model_dump(by_alias=True) | {"goal": "paid", "certification": None})
        asyncio.run(site.served.flows.certify(again, WORLD, by="planner"))
        new_look = call(site, "GET", LOOK).json()
        say("certified again with a goal: the saved positions are the new flow's, and no file is beside the old", new_look["definition"].get("goal") == "paid" and new_look["positions"][a] == list(ODD) and new_look["place_positions"]["offer"] == [places["offer"][0], low] and not beside.exists() and not list(Path(site.served.folder).glob("*.layout.json")))
        say("DELETE now leaves them: they are what was certified", call(site, "DELETE").json()["positions"][a] == list(ODD))

        # -- nothing of a body in the trail or a log
        trail = Path(site.served.trail).read_text(encoding="utf-8")
        log = heard.getvalue()
        leaked = [str(n) for n in (*ODD, 100000.5) if str(n) in trail or str(n) in log] + [w for w in ("draw it there", "nowhere") if w in trail or w in log]
        say("no coordinate and no word of a body is in the audit trail or a log", not leaked, str(leaked))

    # -- a flow that says no place takes no place position
    with tempfile.TemporaryDirectory() as tmp:
        site = Site(Path(tmp), WORLD, auth=AUTH, least=1)
        look = call(site, "GET", LOOK).json()
        code = call(site, "PUT", body={"place_positions": {"offer": [0, 0]}}).status_code
        say("a flow that says no place takes no place position (422), and its look has none", code == 422 and "place_positions" not in look, str(code))
    print("all held" if ok else "NOT ALL HELD")


main()
