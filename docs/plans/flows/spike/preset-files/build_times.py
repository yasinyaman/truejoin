"""Y2: how long each refusal takes, the worst of what fits in 64 kB with it."""

import sys, tempfile, time, os
from pathlib import Path
from truejoin.adapters.outbound.flows.preset_files import PresetFiles
from tests.flows.test_hardened_files import bomb, LONG

CAP = 64 * 1024


def fill(piece, head="", tail=""):
    return head + piece * ((CAP - len(head) - len(tail)) // len(piece)) + tail


cases = {
    "number of 5000 hex digits": f"preset: bad\nrules: {{grace_days: {LONG}}}",
    "number filling 64 kB, hex": "preset: 0x" + "f" * (CAP - 12),
    "number filling 64 kB, decimal": "preset: " + "9" * (CAP - 10),
    "number filling 64 kB, base 60": fill(":1", "preset: 1"),
    "nested lists": fill("[", "preset: "),
    "nested blocks": fill("- "),
    "list of 32k items": fill("a,", "preset: [", "]"),
    "list of 21k empty mappings": fill("{},", "preset: [", "]"),
    "keys": "\n".join(f"{i}: {i}" for i in range(5600)),
    "explicit keys": fill("? a\n"),
    "tags": fill("!!str a,", "preset: [", "]"),
    "anchors": "preset: [" + ",".join(f"&a{i} x" for i in range(6500)) + "]",
    "quotes": fill("''", "preset: '", "'"),
    "date-like": "preset: " + "2" * (CAP - 20) + "-1",
    "digits and underscores": "preset: 1" + "_" * (CAP - 20) + "x",
    **{f"merge keys, {n} levels": bomb(n) for n in (4, 6, 7, 8, 12)},
}
with tempfile.TemporaryDirectory() as tmp:
    firm = Path(tmp) / "firm"
    firm.mkdir()
    bad = firm / "bad.yaml"
    empty = Path(tmp) / "p"
    empty.mkdir()
    (empty / "retail.yaml").write_text("preset: retail")
    slowest = 0

    def run(what):
        global slowest
        t = time.perf_counter()
        found = PresetFiles(firm, package=empty).found()
        took = time.perf_counter() - t
        slowest = max(slowest, took)
        assert "retail" in found.usable and len(found.refused) == 1, what
        print(f"{took:6.3f} s  {what} ({os.path.getsize(bad)} bytes): {found.refused[0].why[:110]}")

    for what, text in cases.items():
        bad.write_text(text)
        assert len(text) <= CAP, what
        run(what)
    with open(bad, "wb") as f:
        f.write(b"preset: bad\n#")
        f.truncate(300 * 1024 * 1024)
    run("300 MB")
    print("slowest", round(slowest, 3))
