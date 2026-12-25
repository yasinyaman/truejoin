"""Point 6: what a caller with `read` alone costs the server, and what others wait meanwhile (8881; the
fifty-stage flow, 40 records: so this is the server's own work and not the database's).
    .venv/bin/python l1_load.py > l1.txt"""
import asyncio, collections, os, time
import httpx
B = "http://127.0.0.1:8881/api/v1/flows"; R = {"X-API-Key": "sample-sec-a2-reader"}
TO = "2026-12-25T00:00:00"
async def one(c, path, **p):
    t = time.time()
    try: r = await c.get(B + path, params=p, headers=R); return r.status_code, time.time() - t, len(r.content)
    except Exception as e: return type(e).__name__, time.time() - t, 0
async def health(c): t = time.time(); r = await c.get("http://127.0.0.1:8881/health"); return r.status_code, round(1000 * (time.time() - t))
def told(label, got, wall):
    by = collections.Counter(g[0] for g in got); ts = sorted(g[1] for g in got)
    print(f"{label:66} {dict(by)}  median {ts[len(ts)//2]:.2f} s, longest {ts[-1]:.2f} s, in all {wall:.1f} s, largest answer {max(g[2] for g in got)//1024} kB", flush=True)
async def many(c, label, asks, watch=True):
    t = time.time(); tasks = [asyncio.create_task(one(c, *a[:1], **a[1])) for a in asks]; seen = []
    while watch and not all(x.done() for x in tasks):
        await asyncio.sleep(0.5); seen.append((await health(c))[1])
    told(label, await asyncio.gather(*tasks), time.time() - t)
    if seen: print(f"{'':66} /health meanwhile: median {sorted(seen)[len(seen)//2]} ms, longest {max(seen)} ms")
async def main():
    print("load average", os.getloadavg(), "cores", os.cpu_count(), "(shared with other work)")
    async with httpx.AsyncClient(timeout=300, limits=httpx.Limits(max_connections=500)) as c:
        F = lambda **k: ("/fifty-steps/history", {"database": "fifty", "to": TO, "every": 1, "count": 53, **k})
        print("health alone", await health(c))
        for i in (1, 2): told(f"one history of 53 moments, time {i} (its statement is written once)", [await one(c, F()[0], **F()[1])], 0)
        told("one of 52 moments (another statement to write)", [await one(c, F()[0], **F(count=52)[1])], 0)
        told("one /metrics", [await one(c, "/fifty-steps/metrics", database="fifty", **{"from": "2026-11-24T00:00:00", "to": TO})], 0)
        await many(c, "8 at once of the widest history", [F()] * 8)
        await many(c, "40 at once of the widest history", [F()] * 40)
        await many(c, "40 at once, each of another length (1 to 40 moments)", [F(count=n) for n in range(1, 41)])
        await many(c, "100 looks at once", [("/fifty-steps", {"database": "fifty"})] * 100)
        await many(c, "100 lists at once", [("", {"database": "fifty"})] * 100)
        await many(c, "100 histories refused at once for what is wrong with them (to=year 1)", [F(to="0001-01-02T00:00:00")] * 100)
asyncio.run(main())
