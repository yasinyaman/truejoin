"""Y3: the file is swapped while it is listed, by the reader before the build and by this one's two openers.

First: ``git show e5bdc6e:truejoin/adapters/outbound/flows/preset_files.py > <folder>/old_preset_files.py``,
then ``PYTHONPATH=. uv run --frozen python <this> <folder>``.
"""

import subprocess, os, sys, tempfile, collections
from pathlib import Path

sys.path.insert(0, sys.argv[1])  # the folder that holds the old one
import old_preset_files
from truejoin.adapters.outbound.flows import preset_files
from tests.flows.test_hardened_files import SWAPPING

CASES = (
    ("before (e5bdc6e)", old_preset_files.PresetFiles, {}),
    ("after, careful", preset_files.PresetFiles, {"opener": preset_files._open_below}),
    (
        "after, plain (as on Windows)",
        preset_files.PresetFiles,
        {"opener": preset_files._open_plainly},
    ),
)
for label, files, given in CASES:
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        firm, pack = t / "firm", t / "p"
        firm.mkdir()
        pack.mkdir()
        (pack / "retail.yaml").write_text("preset: retail")
        out = t / "swap.yaml"
        out.write_text("preset: swap\ntitle: outside")
        (firm / "swap.yaml").write_text("preset: swap\ntitle: inside")
        th = subprocess.Popen(
            [sys.executable, "-c", SWAPPING, str(out), str(firm / "swap.yaml")],
            stdout=subprocess.PIPE,
        )
        th.stdout.readline()
        seen = collections.Counter()
        for _ in range(8000):
            f = files(firm, package=pack, **given).found()
            seen[f.usable["swap"].title if "swap" in f.usable else f.refused[0].why] += 1
        th.kill()
        th.wait()
        print(f"{label}: 8000 listings: {dict(seen)}")
