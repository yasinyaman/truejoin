"""Y2: every statement of flows that the build may not touch, to be compared with ``main``'s.

Writes the statements (figures and checks, four dialects) to a file, as JSON. Run once over
this checkout and once over a copy of ``main`` (``git archive main``), then compared:

    PYTHONPATH=. python docs/plans/flows/spike/equal-match/statements.py write now.json
    (cd <copy of main> && PYTHONPATH=. python <this file> write main.json)
    python docs/plans/flows/spike/equal-match/statements.py compare main.json now.json

``untouched/``: must be the same byte for byte. ``touched/``: the flows of ``hand.yaml`` under
``equal``, which must differ, or the comparison would see nothing.
"""

import json
import sys
from pathlib import Path


def cases():
    from tests.flows.adapters import test_flow_rules as rules
    from tests.flows.adapters import test_same_day as sameday
    from tests.flows.adapters.test_flow_decisions import billed, deliveries, sharing
    from tests.flows.domain.test_rules import OTHERWISE
    from tests.flows.support import load_world
    from truejoin.domain.flows.flow import Flow

    supply, customer = load_world("tedarik").flow, load_world("musteri").flow
    lines, match = {"from": {"of": "id"}, "to": {"leads_to": "id"}}, {"ref": "id"}
    held = {
        **load_world("tedarik").flows, **load_world("musteri").flows,
        "deliveries": deliveries(supply), "deliveries-by-line": deliveries(sharing(supply, True)),
        "billed": billed(customer), "billed-by-line": billed(sharing(customer, True)),
        "paid": rules.PAID, "sent": rules.SENT, "records": sameday.RECORDS,
        "orders": sameday.ORDERS, "tickets": sameday.TICKETS,
    }  # fmt: skip
    for name, flow in held.items():
        yield f"untouched/{name}/no rules", flow, {}
        yield f"untouched/{name}/by_line", flow, {"shared": "by_line"}
        for setting, value in OTHERWISE.items():
            yield f"untouched/{name}/{setting}", flow, {setting: value}

    def small(links, via, inv=None):
        objects = {
            "ord": {"table": "ord", "key": "id", "counts": [{"expr": "live = 1"}]},
            "pay": {"table": "pay", "key": "id", "via": via},
            **({"inv": {"table": "inv", "key": "id", "via": inv}} if inv else {}),
        }
        paid = {"object": "pay", "expr": "amount", "at": [{"object": "pay", "column": "on_day"}]}
        stages = [{"id": "opened", "object": "ord", "kind": "milestones", "at": "opened_at"}]
        return Flow.model_validate({
            "format": "truejoin-flow/0", "name": "small", "dialect": "postgres", "follows": "ord",
            "objects": objects, "links": links, "stages": stages, "measures": {"paid": paid},
        })  # fmt: skip

    def tie(start, end, **how):
        return {"from": start, "to": end, **how}

    bills = tie("inv", "ord", through={"table": "li", **lines})
    keys = {"table": "lp", "from": {"pay": "id"}, "to": {"no": "no", "k": "k"}}
    reached = {
        "by-reference": small({"r": tie("pay", "ord", match={"ref": "ref"})}, [["r"]]),
        "by-number": small(
            {"n": tie("pay", "inv", match={"inv_no": "no"}), "b": bills}, [["n", "b"]], [["b"]]
        ),
        "by-two-columns": small({"l": tie("pay", "ord", through=keys)}, [["l"]]),
    }
    for name, flow in reached.items():
        yield f"untouched/{name}/no rules", flow, {}
        yield f"untouched/{name}/by_line", flow, {"shared": "by_line"}
        yield f"touched/{name}/equal", flow, {"shared": "equal"}
    # Named by its key: one record, and nothing to divide.
    by_key = small({"o": tie("pay", "ord", match=match)}, [["o"]])
    yield "untouched/by-its-key/equal", by_key, {"shared": "equal"}


def write(file):
    from tests.flows.adapters.test_flow_rules import ruled, statements_of
    from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed

    said = {}
    for name, flow, rules in cases():
        for dialect in DIALECTS:
            one = ruled(flow, dialect, **rules) if rules else changed(flow, dialect=dialect)
            texts = {str(key): sql for key, sql in statements_of(one).items()}
            said[f"{name}/{dialect}"] = {"digest": one.digest, "statements": texts}
    Path(file).write_text(json.dumps(said, indent=1), encoding="utf-8")
    count = sum(len(one["statements"]) for one in said.values())
    import truejoin

    print(f"{count} statements of {len(said)} compiled flows, by {Path(truejoin.__file__).parent}")


def compare(before, after):
    was, now = (json.loads(Path(f).read_text(encoding="utf-8")) for f in (before, after))
    assert was.keys() == now.keys()
    print("digests that differ:", sum(was[k]["digest"] != now[k]["digest"] for k in was))
    for kind in ("untouched", "touched"):
        names = [k for k in was if k.startswith(f"{kind}/")]
        pairs = [
            (f"{k} {q}", sql, now[k]["statements"].get(q))
            for k in names for q, sql in was[k]["statements"].items()
        ]  # fmt: skip
        assert all(was[k]["statements"].keys() == now[k]["statements"].keys() for k in names)
        differ = [name for name, one, other in pairs if one != other]
        equal = sum(1 for k in names if "/shared/" in k or "/equal/" in k)
        print(f"{kind}: {len(names)} compiled flows ({equal} of them say equal), "
              f"{len(pairs)} statements, {len(differ)} differ")  # fmt: skip
        for name in differ if kind == "touched" else differ[:40]:
            print("   ", name)


if __name__ == "__main__":
    {"write": write, "compare": compare}[sys.argv[1]](*sys.argv[2:])
