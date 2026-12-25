"""Trial for A1.5: does leaving a small group's figure out hide it?

A stage with fewer than `least` objects shows no figure (ADR 18, decision 6). This takes
the customer world's figures from the product's compiler, leaves out every figure below
`least`, and then tries to work a hidden one out again from the figures that are shown.
From the repository's root:

    .venv/bin/python docs/plans/flows/spike/service/masking.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from tests.flows.support import BindingDuckDb, ask, load_world  # noqa: E402
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler  # noqa: E402

LEAST = 3


def main() -> int:
    w = load_world("musteri")
    db = BindingDuckDb(w.dialect)
    for statement in w.statements:
        db._run(statement)
    compiled = SqlglotFlowCompiler().compile(w.flows["lead-to-payment"])
    at = w.expected["moments"]["as_of"]
    ever = {"from": "1900-01-01", "to": at}

    def read(figure: str, **moments: str) -> dict[str, int]:
        return {k: int(v) for k, v in asyncio.run(ask(db, compiled.query(figure), **moments)).items()}

    stock, inflow, outflow = read("stock", at=at), read("inflow", **ever), read("outflow", **ever)
    counted = read("counted", at=at)[""]

    def shown(figures: dict[str, int]) -> dict[str, int | str]:
        return {k: (v if v >= LEAST else "hidden") for k, v in figures.items()}

    print(f"least = {LEAST}; read at {at}")
    print(f"  stock, as served:    {shown(stock)}")
    print(f"  inflow since ever:   {shown(inflow)}")
    print(f"  outflow since ever:  {shown(outflow)}")
    print(f"  counted:             {counted}")
    found = 0
    for stage, real in stock.items():
        if real >= LEAST:
            continue
        came, left = inflow.get(stage, 0), outflow.get(stage, 0)
        if came >= LEAST and left >= LEAST:
            found += 1
            print(f"  {stage}: hidden, yet inflow {came} - outflow {left} = {came - left} (it is {real})")
    hidden = [s for s, v in stock.items() if v < LEAST]
    print(f"  stages hidden: {len(hidden)}; worked out again from what is shown: {found}")
    one = {s: v for s, v in stock.items() if s != "paid"}
    print(f"  and with one stage hidden alone it is counted less the rest: e.g. {counted} - {sum(one.values())} = {counted - sum(one.values())} (paid is {stock['paid']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
