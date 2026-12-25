"""The project's own customer world, one invoice moved onto the day of its order and its
payment onto the same day (SO-07, INV-03, and PAY-03 made to count): what the service gives."""
import asyncio, sys, tempfile
from datetime import datetime
from pathlib import Path
sys.path.insert(0, "/home/claude/truejoin")
from tests.flows.support import Served

def val(g): return None if g.value is None else float(g.value)

async def read(change):
    served = Served(Path(tempfile.mkdtemp(dir="/tmp/review-a1")), "musteri", least=1)
    for statement in change:
        served.change(statement)
    flow = served.world.flow
    try:
        await served.flows.certify(flow, "musteri", by="x")
        certified = "certified"
    except Exception as e:
        certified = f"NOT certified: {e}"
        await served.flows.certify(flow, "musteri", by="x", accepted=frozenset({"order_holds"}))
    f = (await served.flows.read(flow.name, "musteri", datetime(2026, 6, 1), datetime(2026, 7, 1))).figures
    return certified, {
        "inflow": {k: val(v) for k, v in f.inflow.items() if v.value},
        "moves": {" > ".join(k): val(v) for k, v in f.transitions.items()},
        "median_days": {" > ".join(k): val(v) for k, v in f.days.items()},
    }

async def main():
    # as the fixture has it, but with PAY-03 submitted, so that LEAD-07 gets as far as paid
    base = ["UPDATE `tabPayment Entry` SET docstatus = 1 WHERE name = 'PAY-03'"]
    before = await read(base)
    # the same documents, invoiced and paid on the day of the order (2026-06-08)
    same_day = base + [
        "UPDATE `tabSales Invoice` SET posting_date = '2026-06-08' WHERE name = 'INV-03'",
        "UPDATE `tabPayment Entry` SET posting_date = '2026-06-08' WHERE name = 'PAY-03'",
    ]
    after = await read(same_day)
    for name, (certified, figures) in (("dates apart", before), ("same day", after)):
        print(f"== {name}: {certified}")
        for key, value in figures.items():
            print("  ", key, value)
asyncio.run(main())
