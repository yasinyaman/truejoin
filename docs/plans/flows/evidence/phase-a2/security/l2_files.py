"""Point 6: what every request pays before anything else: all kept files read (one store, no server).
    PYTHONPATH=. .venv/bin/python l2_files.py > l2.txt"""
import json, shutil, tempfile, time
from pathlib import Path
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
SRC = Path("/tmp/sec-a2/8881/flows"); small = next(SRC.glob("*4fce*.yaml")); fifty = next(SRC.glob("*record*.yaml"))
def timed(files, beside=None):
    d = Path(tempfile.mkdtemp(prefix="sec-a2-l2-"))
    for n, f in enumerate(files):
        shutil.copy(f, d / f"postgres-x-{n:012d}.yaml")
        if beside: (d / f"postgres-x-{n:012d}.layout.json").write_text(beside)
    s = FileFlowStore(d); s.all(); t = [0.0] * 5
    for i in range(5): a = time.perf_counter(); got = len(s.all()); t[i] = time.perf_counter() - a
    shutil.rmtree(d); return f"{got} flows, {1000 * sorted(t)[2]:.0f} ms"
full = json.dumps({"format": "truejoin-flow-layout/0", "positions": {f"step_{n:05d}": [n, n] for n in range(2300)}})
for n in (1, 10, 50): print(f"{n} supply flows: {timed([small]*n)}; with a file of {len(full)} bytes beside each: {timed([small]*n, full)}; {n} fifty-stage flows: {timed([fifty]*n)}")
