"""A source that stops answering while its catalog is read (before any figure is asked):
does the read give up after query_seconds, and what do the next readers hear?"""
import asyncio, sys, tempfile
from dataclasses import replace
from pathlib import Path
sys.path.insert(0, "/home/claude/truejoin")
from tests.flows.support import Served, Connection, moments_of

async def main():
    served = Served(Path(tempfile.mkdtemp(dir="/tmp/review-a1")), "tedarik")
    await served.flows.certify(served.world.flow, "tedarik", by="x")
    never = asyncio.Event()
    async def hung(self):            # the catalog query never comes back
        await never.wait()
    Connection.get_tables = hung
    flows = replace(served.flows, query_seconds=0.05, wait_seconds=0.2)
    w = moments_of(served.world.expected["windows"]["june"])
    read = lambda: flows.read("supply-chain", "tedarik", w["from"], w["to"])
    first, second = asyncio.create_task(read()), asyncio.create_task(read())
    await asyncio.sleep(1.0)        # twenty times query_seconds
    print("after 20x query_seconds: first done?", first.done(), "| second done?", second.done())
    try:
        await read()
    except Exception as e:
        print("a third reader hears:", type(e).__name__, "-", e)
    for task in (first, second): task.cancel()
    await asyncio.gather(first, second, return_exceptions=True)
asyncio.run(main())
