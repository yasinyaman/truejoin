import asyncio, time
from truejoin.application.flows.service import Flows, FlowBusyError
# Build a minimal Flows just to exercise _turn (semaphore=2, wait=5s).
f = Flows(settings=None, gateways=None, compiler=None, checks=None, profiler_for=None,
          store=None, read_flow=None, write_flow=None, wait_seconds=1.0)
async def hold(n, secs):
    async with f._turn():
        return f"slot{n} acquired at {time.time()-T0:.2f}s, holding {secs}s"
async def main():
    global T0; T0=time.time()
    async def worker(n, secs):
        try:
            async with f._turn():
                await asyncio.sleep(secs); return f"req{n}: RAN (held {secs}s)"
        except FlowBusyError as e:
            return f"req{n}: 429 BUSY at {time.time()-T0:.2f}s ({e})"
    print(await asyncio.gather(worker(1,3), worker(2,3), worker(3,3)))
asyncio.run(main())
