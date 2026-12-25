"""Point 5: names and links around <name>.layout.json: the store itself, then the route (8881).
    PYTHONPATH=. .venv/bin/python p1_paths.py > p1.txt"""
import json, os, secrets, shutil, sys, tempfile, threading, time
from datetime import UTC, datetime
from pathlib import Path
import httpx
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
SRC = Path("/tmp/sec-a2/8881/flows"); now = datetime.now(UTC)
def fresh():
    d = Path(tempfile.mkdtemp(prefix="sec-a2-p1-")); (d / "kept").mkdir()
    for f in SRC.glob("*.yaml"): shutil.copy(f, d / "kept" / f.name)
    (d / "outside.json").write_text('{"format":"truejoin-flow-layout/0","positions":{"requested":[1,2],"PRIVATE-WORDS":[3,4]},"other":"PRIVATE"}')
    (d / "outside.txt").write_text("untouched"); return d, FileFlowStore(d / "kept")
def said(f):
    try: return f"OK {f()!r}"[:150]
    except Exception as e: return f"{type(e).__name__}: {str(e)[:150]!r}"
d, store = fresh(); NAME = next(s.name for s in store.all() if s.flow.name == "supply-chain"); OTHER = next(s.name for s in store.all() if s.flow.name == "supply-plain")
AT = {"requested": (0.0, 600.0)}
put = lambda st, n=NAME, p=AT: (st.redraw(n, p, {}, now), "saved")[1]
print("== names handed to the store (redraw, as_certified, get, remove)")
for n in ["../outside", "..", ".", "/etc/passwd", "a/b", "a\\b", NAME + "\0", NAME + "\n", NAME + ".layout", NAME + ".yaml", NAME.upper(), "ｐ" + NAME[1:], "a" * 122, "a" * 121, "", ".writing-x", "é", "e\u0301"]:
    print(f"{n[:40]!r:44}", *(said(f)[:62] for f in (lambda: put(store, n), lambda: store.as_certified(n), lambda: store.get(n), lambda: store.remove(n))), sep=" | ")
print("left in the folder above:", sorted(p.name for p in d.iterdir()), (d / "outside.txt").read_text())
print("== what DELETE removes: only this flow's own file"); put(store); put(store, OTHER); before = {p.name for p in (d / "kept").iterdir()}; print(store.as_certified(NAME), before - {p.name for p in (d / "kept").iterdir()}); print("again:", store.as_certified(NAME))
print("== a link where the saved positions are")
def linked(target, what):
    d, st = fresh(); beside = d / "kept" / f"{NAME}.layout.json"; os.symlink(target if os.path.isabs(target) else d / target, beside); r = {}
    def go(): r["get"] = said(lambda: st.get(NAME).flow.layout.positions.get("requested")); r["redraw"] = said(lambda: put(st)); r["now a link"] = beside.is_symlink(); r["as_certified"] = said(lambda: st.as_certified(NAME))
    t = threading.Thread(target=go, daemon=True); t0 = time.time(); t.start(); t.join(8)
    print(f"{what:34} {'HANGS after 8 s; ' if t.is_alive() else f'{time.time()-t0:.2f} s '} {r} outside: {(d/'outside.txt').read_text()!r} {'PRIVATE' in (d/'outside.json').read_text()}")
linked("outside.json", "to a drawing outside"); linked("outside.txt", "to a text outside"); linked("/etc/passwd", "to /etc/passwd"); linked("nothing", "to nothing"); linked("/dev/zero", "to /dev/zero"); linked("kept", "to a folder"); linked("/proc/self/mem", "to /proc/self/mem")
beside = lambda d: d / "kept" / f"{NAME}.layout.json"
d, st = fresh(); os.symlink(beside(d), beside(d)); print("a link to itself:", said(lambda: st.get(NAME).name), said(lambda: put(st)))
d, st = fresh(); beside(d).mkdir(); print("a folder there:", said(lambda: st.get(NAME).name), said(lambda: put(st)), said(lambda: st.as_certified(NAME)), "| left behind:", [p.name for p in (d/"kept").iterdir() if p.name.startswith(".")])
d, st = fresh(); os.mkfifo(beside(d)); r = []; t = threading.Thread(target=lambda: r.append(said(lambda: st.all())), daemon=True); t.start(); t.join(8); print("a FIFO there: reading every flow", "HANGS (still waiting after 8 s)" if t.is_alive() else r)
print("== a link planted where the temporary file will be (its name guessed for it)")
d, st = fresh(); real = secrets.token_hex; secrets.token_hex = lambda n: "guessed"; os.symlink(d / "outside.txt", d / "kept" / ".writing-guessed.json"); print(said(lambda: put(st)), "| outside:", (d / "outside.txt").read_text()); secrets.token_hex = real
print("== content of the file beside"); 
for label, raw in {"huge int": '{"format":"truejoin-flow-layout/0","positions":{"requested":[%s,0]}}' % ("9" * 4000), "int of 5000 digits": '{"format":"truejoin-flow-layout/0","positions":{"requested":[%s,0]}}' % ("9" * 5000), "deep": "[" * 60000, "NaN": '{"format":"truejoin-flow-layout/0","positions":{"requested":[NaN,0],"approved":[5,5]}}', "true": '{"format":"truejoin-flow-layout/0","positions":{"requested":[true,false]}}', "over 64 kB": " " * 70000 + "{}", "digest and names": '{"format":"truejoin-flow-layout/0","digest":"x","name":"y","certification":{"by":"mallory"},"icons":{"requested":"x"},"positions":[1]}', "place as stage": '{"format":"truejoin-flow-layout/0","positions":{"vendor":[1,1]},"place_positions":{"requested":[1,1]}}'}.items():
    d, st = fresh(); beside(d).write_text(raw); g = said(lambda: (lambda s: (s.flow.status, s.flow.digest, s.flow.layout.positions.get("requested"), s.flow.certification.by, "requested" in s.flow.layout.icons))(st.get(NAME))); print(f"{label:20} {g}")
print("== modes: umask 022 gives", oct(beside((lambda x: (put(x[1]), x[0])[1])(fresh())).stat().st_mode & 0o777))
print("== the route: names in the address")
c = httpx.Client(timeout=30, base_url="http://127.0.0.1:8881", headers={"X-API-Key": "sample-sec-a2-admin"}); keep = {p.name for p in SRC.iterdir()}
for n in ["..%2F..%2Foutside", "..", "%2e%2e", "supply-chain%2F..%2Fsupply-plain", "supply-chain%00", "supply-chain%0A", "supply%5Cchain", "SUPPLY-CHAIN", "supply-chain%20", "supply%E2%80%90chain", "ｓupply-chain", "a" * 5000, NAME, NAME + ".yaml"]:
    for m in ("PUT", "DELETE"):
        r = c.request(m, f"/api/v1/flows/{n}/layout?database=supply", content='{"positions":{"requested":[0,600]}}' if m == "PUT" else None); print(f"{n[:44]:46}{m:7}{r.status_code} {r.text[:100]}")
print("files that came or went:", {p.name for p in SRC.iterdir()} ^ keep)
print("trail of these, by what they say of the flow:", {(e.get("flow") or "")[:40] for e in map(json.loads, open("/tmp/sec-a2/8881/audit.jsonl").read().splitlines()[-28:])})
sys.stdout.flush(); os._exit(0)
