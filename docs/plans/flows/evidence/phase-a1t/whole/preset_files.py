"""The preset-file findings with inputs of my own: merge keys, a link's sentence, a twice-written key."""
import os, sys, time, subprocess, textwrap
from pathlib import Path
from truejoin.adapters.outbound.flows.preset_files import PresetFiles

firm = Path("/tmp/phase-a1t/p/firm")
for f in firm.iterdir(): f.unlink()

def listed():
    started = time.perf_counter()
    found = PresetFiles(firm).found()
    return found, time.perf_counter() - started

def show(found):
    return sorted(found.usable), [(r.file, r.why[:90]) for r in found.refused]

print("fields:", [n for n in dir(PresetFiles(firm).found()) if not n.startswith("_")])
# 1. a link to a file outside that exists, and one to a file that does not
(firm / "there.yaml").symlink_to("/etc/hostname")
(firm / "gone.yaml").symlink_to("/etc/no-such-file-here")
found, took = listed(); print("1. links:", show(found)[1])
for f in firm.iterdir(): f.unlink()
# 2. a key written twice
(firm / "twice.yaml").write_text("preset: twice\nrules:\n  grace_days: 3\n  grace_days: 200\n")
found, took = listed()
print("2. twice:", show(found))
for f in firm.iterdir(): f.unlink()
# 3. nested merge keys: each level merges the one before it twice (my own shape, small sizes first)
def bomb(levels: int) -> str:
    lines = ["a0: &a0 {k0: 0, k1: 1, k2: 2, k3: 3, k4: 4, k5: 5, k6: 6, k7: 7, k8: 8, k9: 9}"]
    for i in range(1, levels):
        lines.append(f"a{i}: &a{i} {{<<: [*a{i-1}, *a{i-1}, *a{i-1}, *a{i-1}, *a{i-1}, *a{i-1}, *a{i-1}, *a{i-1}], x{i}: {i}}}")
    lines += ["preset: slow", "rules: {grace_days: 1}"]
    return "\n".join(lines) + "\n"
for levels in (4, 6, 7, 8):
    text = bomb(levels)
    (firm / "slow.yaml").write_text(text)
    code = "import time;from pathlib import Path;from truejoin.adapters.outbound.flows.preset_files import PresetFiles;s=time.perf_counter();PresetFiles(Path('/tmp/phase-a1t/p/firm')).found();print(round(time.perf_counter()-s,2))"
    try:
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=25)
        print(f"3. merge keys, {levels} levels, {len(text)} bytes: {out.stdout.strip() or out.stderr.strip()[-120:]} s")
    except subprocess.TimeoutExpired:
        print(f"3. merge keys, {levels} levels, {len(text)} bytes: still running after 25 s (stopped)")
        break
