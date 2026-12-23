"""A flow kept by one OS user, read by another (the command as root, the server as uid 1000)."""
import os, subprocess, sys, tempfile, pathlib
from datetime import UTC, datetime
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.domain.dashboards.fingerprint import Fingerprint
FLOW = """
format: truejoin-flow/0
name: orders
dialect: postgres
follows: order
objects:
  order: {table: orders, key: id}
stages:
  - {id: placed, object: order, kind: milestones, at: ordered_at}
"""
folder = pathlib.Path(tempfile.mkdtemp(dir="/tmp/review-a1")); os.chmod(folder, 0o755); os.chmod("/tmp/review-a1", 0o755)
now = datetime.now(UTC)
kept = FileFlowStore(folder).save(read_flow(FLOW).certify(by="x", at=now), Fingerprint("n", "w"), now)
print("kept by uid", os.getuid(), "mode", oct((folder / f"{kept.name}.yaml").stat().st_mode & 0o777))
code = f"import os; from truejoin.adapters.outbound.flows.flow_store import FileFlowStore; print('uid', os.getuid(), 'sees', [s.flow.name for s in FileFlowStore({str(folder)!r}).all()])"
r = subprocess.run([sys.executable, "-c", code], user=1000, group=1000, capture_output=True, text=True, cwd="/home/claude/truejoin", env={"PATH": os.environ["PATH"], "HOME": "/tmp"})
print(r.stdout.strip(), "|", r.stderr.strip()[-200:])
