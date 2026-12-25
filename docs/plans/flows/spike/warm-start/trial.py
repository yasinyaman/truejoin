"""The thresholds of THRESHOLDS.md, on the flows serve.py certified (its own server stopped).

    PYTHONPATH=. .venv/bin/python docs/plans/flows/spike/warm-start/trial.py <folder of serve.py>/<port> [way]
"""

from __future__ import annotations

import asyncio
import os
import shutil
import statistics
import subprocess
import sys
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx

from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore

SERVED, WAY = Path(sys.argv[1]).resolve(), sys.argv[2] if len(sys.argv) > 2 else "warm"
FLOWS, ASIDE, PORT = SERVED / "flows", SERVED / "flows-aside", 8897
BASE = f"http://127.0.0.1:{PORT}"
NAMES = (("supply", "supply-chain"), ("supply", "work-orders"), ("customer", "lead-to-payment"), ("fifty", "fifty-steps"))


def said(name: str, ok: bool, what: str) -> None:
    print(f"{'held    ' if ok else 'NOT HELD'} {name}: {what}", flush=True)


class Served:
    def __init__(self, way: str) -> None:
        self.way = way

    async def __aenter__(self):
        env = {**os.environ, "APP_ENV": "development", "PYTHONPATH": str(Path.cwd()), "TRUEJOIN_SECRET_KEY": "sample-secret-for-the-screen-only-0000"}
        self.log = SERVED / f"warm-{self.way}.log"
        out = self.log.open("w")
        start = time.perf_counter()
        self.process = subprocess.Popen([sys.executable, str(Path(__file__).with_name("warm.py").resolve()), self.way, str(PORT)], cwd=SERVED, env=env, stdout=out, stderr=out)
        self.client = httpx.AsyncClient(headers={"X-API-Key": "sample-screen-reader"}, timeout=120, trust_env=False, limits=httpx.Limits(keepalive_expiry=2))
        while True:
            assert self.process.poll() is None, self.log.read_text()[-2000:]
            try:
                if (await self.client.get(f"{BASE}/health")).status_code == 200:
                    break
            except httpx.HTTPError:
                await asyncio.sleep(0.02)
        self.ready = time.perf_counter() - start
        return self

    async def __aexit__(self, *_):
        await self.client.aclose()
        start = time.perf_counter()
        if self.process.poll() is None:
            self.process.terminate()
        await asyncio.to_thread(self.process.wait, 120)
        self.closing = time.perf_counter() - start

    async def warmed(self) -> str:
        for _ in range(6000):
            told = [x for x in self.log.read_text().splitlines() if x.startswith("WARM")]
            if told:
                return told[0]
            await asyncio.sleep(0.02)
        raise RuntimeError("never warm")

    async def lists(self) -> float:
        start = time.perf_counter()
        got = await asyncio.gather(*(self.client.get(f"{BASE}/api/v1/flows", params={"database": d}) for d in ("supply", "customer", "fifty")))
        assert [g.status_code for g in got] == [200] * 3
        return time.perf_counter() - start


async def answers(client) -> dict:
    to = datetime.combine(date.today() + timedelta(days=1), datetime.min.time())
    window, got = {"from": (to - timedelta(days=30)).isoformat(), "to": to.isoformat()}, {}
    for database, name in NAMES:
        for by in ("stage", "place"):
            r = await client.get(f"{BASE}/api/v1/flows/{name}/metrics", params={"database": database, "by": by, **window})
            got[name, by] = (r.status_code, r.json())
    return got


def many() -> None:
    """Fifty flows of fifty stages, each a definition of its own."""
    shutil.copytree(FLOWS, ASIDE)
    store = FileFlowStore(FLOWS)
    kept = next(s for s in store.all() if s.flow.name == "fifty-steps")
    for n in range(49):
        text = write_flow(kept.flow).replace("id: step_", f"id: s{n:02d}_").replace("name: fifty-steps", f"name: fifty-{n:02d}")
        rows = read_flow(text, "x").certify(by="ayse", at=datetime.now(UTC))
        store.save(rows, kept.fingerprint, datetime.now(UTC))
    assert len({s.flow.definition for s in store.all()}) >= 50, "not definitions of their own"


async def main() -> None:
    assert not ASIDE.exists()
    today, warm = {"ready": [], "first": []}, {"ready": [], "first": [], "after": []}
    figures = {}
    for _ in range(3):
        async with Served("today") as s:
            today["ready"].append(s.ready)
            today["first"].append(await s.lists())
            figures["today"] = await answers(s.client)
        async with Served(WAY) as s:
            warm["ready"].append(s.ready)
            warm["first"].append(await s.lists())
        async with Served(WAY) as s:
            told = await s.warmed()
            warm["after"].append(await s.lists())
            figures["warm"] = await answers(s.client)
    mid, show = statistics.median, lambda xs: " ".join(f"{x:.2f}" for x in xs)
    print(f"           way {WAY}; {told} s")
    said("S1", max(warm["after"]) <= 0.3, f"first lists once warm {show(warm['after'])} s (today {show(today['first'])})")
    said("S2", mid(warm["first"]) <= 1.25 * mid(today["first"]), f"first lists at once {show(warm['first'])} s (today {show(today['first'])})")
    said("S3", mid(warm["ready"]) <= 1.1 * mid(today["ready"]), f"ready after {show(warm['ready'])} s (today {show(today['ready'])})")
    differ = [k for k in figures["today"] if figures["today"][k] != figures["warm"][k]]
    said("S6", not differ, f"{len(differ)} of {len(figures['today'])} answers differ; codes {sorted({c for c, _ in figures['warm'].values()})}")
    broken = FLOWS / "broken.yaml"
    broken.write_text("flow: [")
    try:
        async with Served(WAY) as s:
            told = await s.warmed()
            took = await s.lists()
            said("S7", took <= 0.3, f"beside a broken file: {told} s, lists {took:.2f} s")
    finally:
        broken.unlink()
    try:
        many()
        got = {}
        for way in ("today", WAY):
            async with Served(way) as s:
                look = asyncio.create_task(timed(s.client))
                waits = []
                until = asyncio.create_task(s.warmed()) if way != "today" else look
                while not (until.done() and look.done()):
                    at = time.perf_counter()
                    await s.client.get(f"{BASE}/health")
                    waits.append(time.perf_counter() - at)
                    await asyncio.sleep(0.05)
                got[way] = (max(waits), await look, sorted(waits)[int(len(waits) * 0.95)])
                if way != "today":
                    print(f"           fifty flows: {until.result()} s")
        said("S4", got[WAY][0] <= 0.25, f"/health waited at most {got[WAY][0]:.2f} s, p95 {got[WAY][2]:.2f} (today, one look: {got['today'][0]:.2f})")
        said("S5", got[WAY][1] <= 1.5 * got["today"][1], f"a flow's first look {got[WAY][1]:.2f} s (today {got['today'][1]:.2f})")
        closing = {}
        for way in ("today", WAY):
            async with Served(way) as s:
                await asyncio.sleep(1)
                assert "WARM" not in s.log.read_text()
            closing[way] = s.closing
        said("S8", closing[WAY] <= closing["today"] + 1, f"stopped while writing: closed in {closing[WAY]:.2f} s (today {closing['today']:.2f})")
    finally:
        shutil.rmtree(FLOWS)
        ASIDE.rename(FLOWS)


async def timed(client) -> float:
    start = time.perf_counter()
    r = await client.get(f"{BASE}/api/v1/flows/fifty-48", params={"database": "fifty"})
    assert r.status_code == 200, r.text
    return time.perf_counter() - start


if __name__ == "__main__":
    asyncio.run(main())
