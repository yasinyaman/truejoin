"""The thresholds of THRESHOLDS.md, on the flows serve.py certified.

    PYTHONPATH=. .venv/bin/python docs/plans/flows/spike/kept-files/trial.py <folder of serve.py>/<port>

Made-up sample keys of serve.py. Its databases must be up; its own server need not be.
"""

from __future__ import annotations

import asyncio
import gc
import logging
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from kept import WAYS, app_on

from truejoin.adapters.outbound.flows.flow_store import FileFlowStore

logging.disable(logging.CRITICAL)
SERVED = Path(sys.argv[1])
FLOWS = SERVED / "flows"
FIFTY = max(FLOWS.glob("*.yaml"), key=lambda p: p.read_text().count("- id:"))
SUPPLY = next(p for p in FLOWS.glob("*.yaml") if "name: supply-chain" in p.read_text())
CHILD = """
import sys
from datetime import UTC, datetime
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
store = FileFlowStore(sys.argv[1])
kept = store.get(sys.argv[2])
if sys.argv[3] == "remove": store.remove(sys.argv[2])
else: store.save(kept.flow, kept.fingerprint, datetime.now(UTC), kept.rules_from, kept.passed_by)
"""
held = {}


def said(way: str, name: str, ok: bool, what: str) -> None:
    held[way, name] = ok
    print(f"{'held    ' if ok else 'NOT HELD'} {name} {way}: {what}", flush=True)


def outcome(ask):
    try:
        return ask()
    except Exception as error:  # noqa: BLE001 - what it says is what is compared
        return f"{type(error).__name__}: {error}"


def right(way: str) -> None:
    folder = Path(tempfile.mkdtemp(prefix="kept-"))
    for file in (FIFTY, SUPPLY):
        shutil.copy(file, folder)
    store, name, path = WAYS[way](folder), SUPPLY.stem, folder / SUPPLY.name
    stage = store.get(name).flow.stages[0].id
    looks = wrong = 0
    now = datetime.now(UTC)

    def same_size():
        text = path.read_text()
        at = path.stat()
        changed = text.replace("ayse", "esya")
        assert len(changed) == len(text) and changed != text
        path.write_text(changed)  # in place: the same inode
        os.utime(path, ns=(at.st_atime_ns, at.st_mtime_ns))

    def child(what):
        subprocess.run([sys.executable, "-c", CHILD, str(folder), name, what], check=True)

    whole = SUPPLY.read_text()
    steps = {
        "nothing": lambda: None,
        "positions saved": lambda: store.redraw(name, {stage: (240.0, 720.0)}, {}, now),
        "as certified": lambda: store.as_certified(name),
        "certified again": lambda: store.save(
            (k := store.get(name)).flow, k.fingerprint, datetime.now(UTC)
        ),
        "changed by hand": lambda: path.write_text(path.read_text() + "\n# by hand\n"),
        "changed by hand, same size, mtime put back": same_size,
        "a stage's title by hand": lambda: path.write_text(
            whole.replace("  title:", "  title: x", 1)
        ),
        "broken": lambda: path.write_text("flow: ["),
        "put right": lambda: path.write_text(whole),
        "certified by another process": lambda: child("save"),
        "removed by another process": lambda: child("remove"),
        "there again": lambda: shutil.copy(SUPPLY, folder),
        "removed": lambda: store.remove(name),
        "a folder in its place": lambda: path.mkdir(),
    }
    for step, act in steps.items():
        for turn in range(20 if "hand" in step else 1):
            if turn:
                path.write_text(whole)
                store.all()
            act()
            fresh = FileFlowStore(folder)
            for ask in ("all", "altered", "get"):
                args = (name,) if ask == "get" else ()
                looks += 1
                got, true = (outcome(lambda s=s: getattr(s, ask)(*args)) for s in (store, fresh))
                if got != true:
                    wrong += 1
                    print(f"           differs after '{step}', {ask}")
    shutil.rmtree(folder)
    said(
        way,
        "K1",
        wrong == 0,
        f"{wrong} of {looks} answers differ from a store opened anew, after {len(steps)} kinds of change",
    )


def timed(way: str, count: int) -> tuple[float, float]:
    folder = Path(tempfile.mkdtemp(prefix="kept-"))
    for number in range(count):
        shutil.copy(FIFTY, folder / f"postgres-x-{number:012d}.yaml")
    store = WAYS[way](folder)
    gc.collect()
    tracemalloc.start()
    before = tracemalloc.get_traced_memory()[0]
    store.all()
    gc.collect()
    memory = (tracemalloc.get_traced_memory()[0] - before) / 1e6
    tracemalloc.stop()
    took = []
    for _ in range(20 if way != "today" else 5):
        start = time.perf_counter()
        assert len(store.all()) == count
        took.append(time.perf_counter() - start)
    shutil.rmtree(folder)
    return 1000 * statistics.median(took), memory


async def served(way: str, port: int) -> None:
    env = {
        **os.environ,
        "APP_ENV": "development",
        "PYTHONPATH": str(Path.cwd()),
        "TRUEJOIN_SECRET_KEY": "sample-secret-for-the-screen-only-0000",
    }
    kept = Path(__file__).with_name("kept.py").resolve()
    log = (SERVED / f"kept-{way}.log").open("w")
    server = subprocess.Popen(
        [sys.executable, str(kept), way, str(port)], cwd=SERVED, env=env, stdout=log, stderr=log
    )
    base = f"http://127.0.0.1:{port}"
    try:
        async with httpx.AsyncClient(
            headers={"X-API-Key": "sample-screen-reader"},
            timeout=120,
            trust_env=False,
            limits=httpx.Limits(max_connections=300, keepalive_expiry=2),
        ) as c:
            for _ in range(120):
                await asyncio.sleep(0.5)
                try:
                    if (await c.get(f"{base}/health")).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
            look = f"{base}/api/v1/flows/fifty-steps?database=fifty"
            assert (await c.get(look)).status_code == 200
            await asyncio.sleep(3)
            for turn in range(3):
                start = time.perf_counter()
                asked = [asyncio.create_task(c.get(look)) for _ in range(100)]
                waits = []
                while not all(one.done() for one in asked):
                    at = time.perf_counter()
                    await c.get(f"{base}/health")
                    waits.append(time.perf_counter() - at)
                    await asyncio.sleep(0.1)
                took = time.perf_counter() - start
                codes = [(await one).status_code for one in asked]
                runs.setdefault(way, []).append((took, max(waits), codes.count(200)))
                await asyncio.sleep(1)
    finally:
        server.terminate()
        server.wait(20)
    told = [x for x in Path(log.name).read_text().splitlines() if x.startswith("STORE")]
    assert told == [f"STORE {way} {WAYS[way].__name__}"], (
        told
    )  # the store asked for is what answered
    print(
        f"           100 looks at once, {way}: "
        + "; ".join(
            f"{t:.1f} s in all, /health at most {w:.2f} s, {n} answered 200"
            for t, w, n in runs[way]
        ),
        flush=True,
    )


async def shared(way: str) -> None:
    """Every reading route in this process, on one store; then what it kept against the files."""
    os.chdir(SERVED)
    os.environ.update(
        APP_ENV="development", TRUEJOIN_SECRET_KEY="sample-secret-for-the-screen-only-0000"
    )
    stores = []

    class Watched(WAYS[way]):
        def __init__(self, folder) -> None:
            super().__init__(folder)
            stores.append(self)

    app = app_on(Watched)
    to = datetime.combine(date.today() + timedelta(days=1), datetime.min.time())
    window = {"from": (to - timedelta(days=30)).isoformat(), "to": to.isoformat()}
    codes = []
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://x",
            headers={"X-API-Key": "sample-screen-admin"},
            timeout=120,
        ) as c:
            for database, name in (
                ("supply", "supply-chain"),
                ("customer", "lead-to-payment"),
                ("fifty", "fifty-steps"),
            ):
                at = {"database": database}
                for path, more in (
                    ("", {}),
                    (f"/{name}", {}),
                    (f"/{name}/metrics", window),
                    (f"/{name}/metrics", {**window, "by": "place"}),
                    (f"/{name}/history", {"to": window["to"]}),
                    (f"/{name}/history", {"to": window["to"], "by": "place"}),
                ):
                    codes.append(
                        (await c.get(f"/api/v1/flows{path}", params={**at, **more})).status_code
                    )
                codes.append(
                    (await c.put(f"/api/v1/flows/{name}/layout", params=at, json={})).status_code
                )
                codes.append(
                    (await c.delete(f"/api/v1/flows/{name}/layout", params=at)).status_code
                )
    kept = {n: s for store in stores for n, (_, s) in store.kept.items()}
    fresh = FileFlowStore(SERVED / "flows")
    differ = [n for n, s in kept.items() if s != fresh._read(SERVED / "flows" / n)]
    said(
        way,
        "K6",
        bool(kept) and not differ,
        f"{len(differ)} of {len(kept)} kept flows differ from their files after {len(codes)} requests, answered {sorted(set(codes))}",
    )


runs: dict[str, list] = {}


def main() -> None:
    print(
        f"{os.cpu_count()} cores, load {os.getloadavg()[0]:.2f}; {FIFTY.stat().st_size} bytes a file of fifty stages"
    )
    today = {n: timed("today", n)[0] for n in (1, 50)}
    print(f"           today, all(): 1 flow {today[1]:.1f} ms, 50 flows {today[50]:.0f} ms")
    for way in "AB":
        right(way)
        many, memory = timed(way, 50)
        one, _ = timed(way, 1)
        said(way, "K2", many <= 50, f"50 flows of fifty stages: {many:.2f} ms")
        said(way, "K3", one <= 2, f"1 flow: {one:.3f} ms")
        said(way, "K7", memory <= 20, f"{memory:.1f} MB kept for 50 flows")
    here = Path.cwd()
    for number, way in enumerate(("today", "A", "B")):
        asyncio.run(served(way, 8895 + number))
    total = statistics.median(t for t, _, _ in runs["today"])
    for way in "AB":
        wait, took = max(w for _, w, _ in runs[way]), statistics.median(t for t, _, _ in runs[way])
        said(
            way,
            "K4",
            wait <= 1,
            f"/health waited at most {wait:.2f} s (today {max(w for _, w, _ in runs['today']):.2f} s)",
        )
        said(way, "K5", took <= total / 2, f"100 looks in {took:.1f} s (today {total:.1f} s)")
        asyncio.run(shared(way))
        os.chdir(here)
    print(
        "all held by: "
        + (
            ", ".join(w for w in "AB" if all(ok for (x, _), ok in held.items() if x == w))
            or "neither"
        )
    )


if __name__ == "__main__":
    main()
