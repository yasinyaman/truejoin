"""What one GET /flows/{name}/metrics does on the event loop, without awaiting: timed."""
import asyncio, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, "/home/claude/truejoin")
from tests.flows.support import Served, moments_of

async def main():
    tmp = Path(tempfile.mkdtemp(dir="/tmp/review-a1"))
    served = Served(tmp, "musteri", least=1)
    flow = served.world.flow
    await served.flows.certify(flow, "musteri", by="x")
    flows = served.flows
    def timed(what, n=5):
        best = 1e9
        for _ in range(n):
            t = time.perf_counter(); what(); best = min(best, time.perf_counter() - t)
        return best * 1000
    stored = flows.kept_as(flow.name)
    print("kept_as (reads and validates every kept file): %.1f ms" % timed(lambda: flows.kept_as(flow.name)))
    print("compile, once: %.1f ms" % timed(lambda: flows.compiler.compile(stored.flow)))
    # the whole read, with a heartbeat beside it: the longest the loop went without turning
    worst = 0.0
    async def beat():
        nonlocal worst
        while True:
            t = time.perf_counter(); await asyncio.sleep(0); worst = max(worst, time.perf_counter() - t)
    # make the source free: every statement answers at once from a canned answer
    answers = {}
    real = served.factory.databases["musteri"]
    orig = real.execute_query
    async def canned(q, p=None):
        key = (q, repr(p))
        if key not in answers:
            answers[key] = await orig(q, p)
        await asyncio.sleep(0)
        return answers[key]
    real.execute_query = canned
    w = moments_of(served.world.expected["windows"]["june"])
    await flows.read(flow.name, "musteri", w["from"], w["to"])   # warm the canned answers
    task = asyncio.create_task(beat())
    await asyncio.sleep(0)
    worst = 0.0
    t = time.perf_counter()
    await flows.read(flow.name, "musteri", w["from"], w["to"])
    total = time.perf_counter() - t
    task.cancel()
    print("one read with the source answering at once: %.0f ms in all, longest stretch the loop did not turn: %.0f ms" % (total * 1000, worst * 1000))
asyncio.run(main())
