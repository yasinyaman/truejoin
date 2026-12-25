"""The product's app as it is, or with the flows' statements written as a generation starts.

python warm.py <today|warm|late|stages|aside|built> <port>     (in a folder of serve.py's, with its environment)
"""

from __future__ import annotations

import asyncio
import sys
import time

import uvicorn

from truejoin.adapters.inbound.http import app as served
from truejoin.application.settings import RuntimeEnv
from truejoin.bootstrap import build_container, load_settings
from truejoin.ports.flow_sql import FlowSqlError

way, port = sys.argv[1], int(sys.argv[2])
as_it_is = served.create_flows_router
running = set()


in_hand = 0


async def clear() -> None:
    """Nobody is asking the flows for anything: what is asked for goes before what may be."""
    while way == "aside" and in_hand:
        await asyncio.sleep(0.05)


class Counting:
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        global in_hand
        asks = scope["type"] == "http" and "/flows" in scope["path"]
        in_hand += asks
        try:
            await self.app(scope, receive, send)
        finally:
            in_hand -= asks


async def write_all(flows) -> None:
    while way != "warm" and not server.started:  # answering first, writing then
        await asyncio.sleep(0.05)
    await clear()
    start, wrote = time.perf_counter(), 0
    kept, views = await asyncio.to_thread(flows.kept), ("stage", "place")
    turns = [(stored, by) for stored in kept for by in views]
    if way in ("stages", "aside"):  # what a list asks for, of every flow, before any flow's places
        turns.sort(key=lambda turn: views.index(turn[1]))
    for stored, by in turns:
        await clear()
        try:
            await flows.statements.of(stored.flow, by)
            wrote += 1
        except FlowSqlError:
            pass
    print(f"WARM {wrote} in {time.perf_counter() - start:.2f}", flush=True)


def with_writing(container, *args, **kwargs):
    if way not in ("today", "built"):
        task = asyncio.get_running_loop().create_task(write_all(container.flows))
        running.add(task)
    return as_it_is(container, *args, **kwargs)


try:  # the product as built: said to be done; or left out, for every other way
    from truejoin.application.flows.ahead import Ahead
except ImportError:
    assert way != "built"
else:
    write = Ahead.write

    async def told(self) -> None:
        if way == "built":
            start = time.perf_counter()
            await write(self)
            print(f"WARM {len(self._statements)} in {time.perf_counter() - start:.2f}", flush=True)

    Ahead.write = told

served.create_flows_router = with_writing
app = served.create_app(
    container_factory=lambda: build_container(load_settings("config.yaml")),
    env=RuntimeEnv.from_environ(),
)
server = uvicorn.Server(uvicorn.Config(Counting(app), host="127.0.0.1", port=port, log_level="warning"))
server.run()
