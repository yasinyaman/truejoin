"""The store's files: saved positions damaged in many ways, every order of redraw/as_certified/save/remove, two processes.
    PYTHONPATH=. .venv/bin/python <this>"""
import itertools, json, logging, multiprocessing as mp, os, shutil, sys, tempfile, random, collections
from datetime import datetime, UTC
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from own_world import definition
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.domain.dashboards.fingerprint import Fingerprint
from truejoin.domain.flows.flow import Flow
from truejoin.ports.flow_store import FlowStoreError
logging.basicConfig(level="ERROR")
NOW, FP = datetime.now(UTC), Fingerprint("a", "b")
def made(goal="delivered", name="own"):
    f = Flow.model_validate(definition(name=name, goal=goal, layout={"positions": {"requested": [0, 0], "approved": [240, 0]}, "place_positions": {"vendor": [0, 0]}}))
    return f.certify(by="x", at=NOW, accepted=())
def fresh(): return Path(tempfile.mkdtemp(prefix="rev-store-"))
folder = fresh(); s = FileFlowStore(folder); one = s.save(made(), FP, NOW); beside = folder / f"{one.name}.layout.json"
print("-- damaged files: what is read")
ok = {"format": "truejoin-flow-layout/0", "positions": {"approved": [1, 2]}}
for label, raw in {"empty": b"", "truncated": json.dumps(ok).encode()[:-4], "wrong format": b'{"format":"x","positions":{"approved":[1,2]}}', "no format": b'{"positions":{"approved":[1,2]}}', "a list": b"[1]", "a list for a mapping": b'{"format":"truejoin-flow-layout/0","positions":[1],"place_positions":{"vendor":[7,7]}}',
   "unknown stage": b'{"format":"truejoin-flow-layout/0","positions":{"zz":[1,2],"approved":[5,5]}}', "NaN": b'{"format":"truejoin-flow-layout/0","positions":{"requested":[NaN,1],"approved":[5,5]}}', "Infinity": b'{"format":"truejoin-flow-layout/0","positions":{"approved":[Infinity,1]}}',
   "huge int": b'{"format":"truejoin-flow-layout/0","positions":{"approved":[1' + b"0"*400 + b',1]}}', "5000 digits": b'{"format":"truejoin-flow-layout/0","positions":{"approved":[1' + b"0"*5000 + b',1]}}', "deep": b"[" * 50000, "not utf-8": b"\xff\xfe\x00", "over 64 kB": json.dumps(ok).encode() + b" " * 70000, "bools": b'{"format":"truejoin-flow-layout/0","positions":{"approved":[true,false]}}', "null part": b'{"format":"truejoin-flow-layout/0","positions":null}',
   "surrogate name": b'{"format":"truejoin-flow-layout/0","positions":{"\\ud800":[1,2],"approved":[6,6]}}', "saved_at odd": b'{"format":"truejoin-flow-layout/0","saved_at":[],"positions":{"approved":[8,8]}}', "format a list": b'{"format":[],"positions":{"approved":[8,8]}}'}.items():
    beside.write_bytes(raw); got = FileFlowStore(folder)
    try: a, g = got.all(), got.get(one.name); print(f"{label:22}", len(a), a[0].flow.layout.positions["approved"], a[0].flow.layout.place_positions["vendor"], a[0].flow.status, a[0].flow.definition == one.flow.definition, a[0] == g)
    except Exception as e: print(label, "RAISED", type(e).__name__, e)
    try: r = FileFlowStore(folder).redraw(one.name, {"sent_back": (9, 9)}, {}, NOW); print(" " * 22, "then redraw ->", {k: v for k, v in r.flow.layout.positions.items() if k in ("approved", "sent_back")})
    except Exception as e: print(label, "redraw RAISED", type(e).__name__, e)
for label, make in {"a folder": lambda: beside.mkdir(), "a dangling link": lambda: beside.symlink_to("/nowhere/x"), "a link to /etc/passwd": lambda: beside.symlink_to("/etc/passwd"), "a FIFO": None}.items():
    if make is None: continue
    beside.is_dir() and not beside.is_symlink() and beside.rmdir(); beside.unlink(missing_ok=True); make(); st = FileFlowStore(folder)
    out = [st.all()[0].flow.layout.positions["approved"]]
    for f in (lambda: st.redraw(one.name, {"sent_back": (9, 9)}, {}, NOW).flow.layout.positions["sent_back"], lambda: st.as_certified(one.name), lambda: st.save(made(), FP, NOW).name, lambda: st.remove(one.name), lambda: st.save(made(), FP, NOW).name):
        try: out.append(f())
        except FlowStoreError as e: out.append("FlowStoreError: " + str(e)[:80])
    print(label, out)
print("-- every order of three calls against a model")
wrong = 0; ran = 0
for order in itertools.product("RrASXO", repeat=3):
    d = fresh(); st = FileFlowStore(d); a = made(); n = st.save(a, FP, NOW).name; saved = {}; there = True
    for op in order:
        try:
            if op == "R": st.redraw(n, {"approved": (500, 500)}, {}, NOW); assert there; saved["approved"] = (500, 500)
            if op == "r": st.redraw(n, {}, {"vendor": (700, 0)}, NOW); assert there; saved["vendor"] = (700, 0)
            if op == "A": assert st.as_certified(n) == bool(saved); saved = {}
            if op == "S": st.save(a, FP, NOW); saved = {}; there = True
            if op == "X": assert st.remove(n) == there; saved, there = {}, False
            if op == "O": st.save(made(goal=None, name="other"), FP, NOW)
        except FlowStoreError: assert not there and op in "Rr", (order, op)
        found = [f for f in st.all() if f.name == n]
        want = there and (saved.get("approved", (240, 0)), saved.get("vendor", (0, 0)))
        got = bool(found) and (found[0].flow.layout.positions["approved"], found[0].flow.layout.place_positions["vendor"])
        if got != want: wrong += 1; print("WRONG", order, op, got, want)
    ran += 1; shutil.rmtree(d)
print(ran, "orders,", wrong, "wrong")
def worker(d, seed, q):
    st = FileFlowStore(d); r = random.Random(seed); c = collections.Counter(); a = made(); b = made(goal="stored")
    na = f"{a.dialect}-ord-{a.digest}"
    for i in range(400):
        op = r.choice("RRASXL")
        try:
            if op == "R": st.redraw(na, {"approved": (r.randrange(1000), 500)}, {}, NOW)
            if op == "A": st.as_certified(na)
            if op == "S": st.save(a, FP, NOW)
            if op == "X": st.remove(na)
            if op == "L": st.all()
            c[op] += 1
        except FlowStoreError as e: c[op + " " + str(e)[:40]] += 1
        except Exception as e: c["RAISED " + type(e).__name__ + str(e)[:80]] += 1
    q.put(dict(c))
if __name__ == "__main__":
    d = fresh(); q = mp.Queue(); FileFlowStore(d).save(made(), FP, NOW)
    ps = [mp.Process(target=worker, args=(d, i, q)) for i in range(2)]; [p.start() for p in ps]; [print("process", q.get()) for p in ps]; [p.join() for p in ps]
    print("left:", sorted(p.name for p in d.iterdir()))
