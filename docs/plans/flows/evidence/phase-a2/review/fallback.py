"""The fall-back on the real PostgreSQL (rev_own_8871): the one statement is replaced by a pg_sleep, the rest is asked as it is.
    PYTHONPATH=. .venv/bin/python <this>   (after serve_own.py --port 8871 made /tmp/rev-a2/8871)"""
import asyncio, dataclasses, os, time, sys
from datetime import datetime, timedelta
os.environ["TRUEJOIN_SECRET_KEY"] = "sample-secret-for-the-review-only-0000"; os.environ["APP_ENV"] = "development"
os.chdir("/tmp/rev-a2/8871")
from truejoin.bootstrap import build_container, load_settings
from truejoin.application.flows import service
W = (datetime(2026, 6, 1), datetime(2026, 7, 1))
class Slow:
    def __init__(s, g, box): s.g, s.box = g, box
    def __getattr__(s, n): return getattr(s.g, n)
    async def execute_query(s, sql, p=None):
        if "of_which" in sql:
            s.box["whole"] += 1
            if s.box["mode"] == "sleep": return await s.g.execute_query("SELECT pg_sleep(20)")
            if s.box["mode"] == "limit": return await s.g.execute_query("SELECT pg_sleep(1.2), 1/(random()*0)::int")
            if s.box["mode"] == "at once": return await s.g.execute_query("SELECT nothing FROM nowhere")
        else: s.box["other"] += 1
        return await s.g.execute_query(sql, p)
class Factory:
    def __init__(s, f, box): s.f, s.box = f, box
    def __getattr__(s, n): return getattr(s.f, n)
    def create(s, c): return Slow(s.f.create(c), s.box)
async def main():
    base = build_container(load_settings("config.yaml")).flows
    now = [datetime(2026, 10, 25, 2, 59)]; t0 = time.monotonic()
    box = dict(whole=0, other=0, mode=None)
    f = dataclasses.replace(base, gateways=Factory(base.gateways, box), query_seconds=2.0, clock=lambda: now[0] + timedelta(seconds=time.monotonic() - t0))
    right = {}
    async def read(label, by="stage", mode=None, n=1):
        box.update(whole=0, other=0, mode=mode); t = time.monotonic()
        got = await asyncio.gather(*(f.read("own", "own", *W, by=by) for _ in range(n)), return_exceptions=True)
        for g in got:
            if isinstance(g, Exception): print("   ", type(g).__name__, g)
            else: assert right.setdefault(by, g.figures) == g.figures, "figures differ"
        print(f"{label:58} {time.monotonic() - t:5.1f}s one statement tried {box['whole']}, others {box['other']}, remembered {len(f.fell_back)}")
    await read("whole, by stage"); await read("whole, by place", "place")
    await read("the one statement sleeps", mode="sleep"); await read("next read, the database well again")
    await read("the other view is tried", "place")
    now[0] -= timedelta(hours=1); await read("the clock an hour back (end of summer time): tried"); 
    await read("two at once, sleeping", mode="sleep", n=2); await read("then", mode="sleep")
    now[0] += timedelta(minutes=10); await read("ten minutes on"); await read("then")
    await read("fails at once", mode="at once"); await read("fails at once again", mode="at once")
    now[0] += timedelta(hours=1); await read("ended by the server after 1.2 s", mode="limit"); await read("then")
    print("figures the same in every way")
asyncio.run(main())
