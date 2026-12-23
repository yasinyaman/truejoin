"""Y2, Y4: what the commands print with the bad files there. Run with ``PYTHONPATH=.``."""

import tempfile, os
from pathlib import Path
from tests.flows.test_hardened_files import bomb, LONG, WRITTEN, wired
from tests.flows.test_commands import Desk
from truejoin.adapters.outbound.flows.preset_files import PresetFiles

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    firm = t / "presets"
    firm.mkdir()
    (firm / "acme.yaml").write_text(
        "preset: acme\ntitle: Acme\nextends: production\nrules: {grace_days: 3}\n"
    )
    (firm / "long.yaml").write_text(f"preset: long\nrules: {{grace_days: {LONG}}}")
    (firm / "long-extends.yaml").write_text(f"preset: long-extends\nextends: {LONG}")
    (firm / "slow.yaml").write_text(bomb(12))
    with open(firm / "big.yaml", "wb") as f:
        f.write(b"preset: big\n#")
        f.truncate(300 * 1024 * 1024)
    (firm / "twice.yaml").write_text("preset: twice\nrules:\n  grace_days: 3\n  grace_days: 200\n")
    (t / "outside.yaml").write_text("preset: there")
    (firm / "there.yaml").symlink_to(t / "outside.yaml")
    (firm / "gone.yaml").symlink_to(t / "gone.yaml")
    (firm / "loop.yaml").symlink_to("loop.yaml")
    desk = Desk(t)
    wired(desk.served, PresetFiles(firm))
    r = desk.run("presets")
    print("$ truejoin flow presets")
    print(r.output, end="")
    print("exit", r.exit_code)
    desk.file.write_text(WRITTEN + "preset: retail\n")
    r = desk.on("check")
    print("$ truejoin flow check  (a definition naming retail)")
    print(r.output.replace(str(t), "").splitlines()[0])
    print(r.output.splitlines()[-1])
    print("exit", r.exit_code)
    (t / "none").write_text("")
    wired(desk.served, PresetFiles(firm, package=t / "none"))
    r = desk.run("presets")
    print("$ truejoin flow presets  (the package's folder unread)")
    print("\n".join(r.output.splitlines()[-4:]))
    print("exit", r.exit_code)
