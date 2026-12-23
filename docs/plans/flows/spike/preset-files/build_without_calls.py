"""The preset reader in a process whose ``os`` lacks what Windows lacks. Not Windows.

Run with ``PYTHONPATH=. uv run --frozen python``.
"""

import os
import tempfile
from pathlib import Path

from truejoin.adapters.outbound.flows import preset_files as with_them  # loads what it needs

for flag in ("O_NOFOLLOW", "O_DIRECTORY", "O_NONBLOCK"):
    delattr(os, flag)
os.supports_dir_fd = set()

import importlib  # noqa: E402

chosen = with_them._OPENER.__name__
without = importlib.reload(with_them)
print(f"with the calls: {chosen}; without: {without._OPENER.__name__}")
with tempfile.TemporaryDirectory() as t:
    firm = Path(t)
    (firm / "acme.yaml").write_text("preset: acme\nextends: production\n")
    (firm / "out.yaml").symlink_to("/etc/hostname")
    found = without.PresetFiles(firm).found()
    print("usable:", sorted(found.usable))
    print("refused:", [(one.where, one.why) for one in found.refused])
