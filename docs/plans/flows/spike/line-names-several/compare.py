"""Y4: what the check changed for flows that were there before it, against another checkout.

    S=docs/plans/flows/spike; PYTHONPATH=. python $S/equal-match/statements.py write new.json
    PYTHONPATH=. python $S/line-names-several/compare.py said new-said.json
    (the same two in a copy of the commit before it, to old.json and old-said.json)
    python $S/line-names-several/compare.py compare old.json new.json old-said.json new-said.json
"""

import asyncio
import json
import sys
from pathlib import Path


async def said(file: str) -> None:
    """Every result of every check, of the worlds' flows as they are, in four dialects."""
    from tests.flows.adapters.test_flow_rules import reading
    from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
    from tests.flows.support import load_world, report_on

    found = {}
    for name in ("tedarik", "musteri"):
        world = load_world(name)
        for flow_name, flow in world.flows.items():
            for dialect in DIALECTS:
                database = reading(world, world.dialect)
                if dialect != world.dialect:
                    from tests.flows.support import speaking

                    speaking(database, dialect)
                report = await report_on(world, changed(flow, dialect=dialect), database)
                found[f"{name}/{flow_name}/{dialect}"] = [
                    [r.name, r.subject, r.outcome, r.message, r.detail] for r in report.results
                ]
    Path(file).write_text(json.dumps(found, indent=1, default=str), encoding="utf-8")


def compare(old: str, new: str, old_said: str, new_said: str) -> None:
    was, now, was_said, now_said = (
        json.loads(Path(f).read_text(encoding="utf-8")) for f in (old, new, old_said, new_said)
    )
    assert was.keys() == now.keys()
    print("compiled flows:", len(was))
    print("digests that differ:", sum(was[k]["digest"] != now[k]["digest"] for k in was))
    held = [(k, q) for k in was for q in was[k]["statements"]]
    differ = [
        at for at in held
        if was[at[0]]["statements"][at[1]] != now[at[0]]["statements"].get(at[1])
    ]  # fmt: skip
    print(f"statements there before: {len(held)}, {len(differ)} differ or are gone")
    added = [(k, q) for k in now for q in now[k]["statements"] if q not in was[k]["statements"]]
    print(f"statements added: {len(added)}, all of {sorted({q for _, q in added})}")
    print("   by flow:", sorted({k.split("/")[1] for k, _ in added}))
    results = sum(map(len, was_said.values()))
    same = "the same" if was_said == now_said else "NOT THE SAME"
    print(f"results of the worlds' checks: {results} of {len(was_said)} reports, {same}")


if __name__ == "__main__":
    if sys.argv[1] == "said":
        asyncio.run(said(sys.argv[2]))
    else:
        compare(*sys.argv[2:])
