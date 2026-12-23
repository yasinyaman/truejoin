"""The store: a kept file whose saved_at was rewritten without an offset; positions that are no number."""
import sys, tempfile, pathlib, re
from datetime import UTC, datetime
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.domain.dashboards.fingerprint import Fingerprint
FLOW = """
format: truejoin-flow/0
name: NAME
dialect: postgres
follows: order
objects:
  order: {table: TABLE, key: id}
stages:
  - {id: placed, object: order, kind: milestones, at: ordered_at}
  - {id: shipped, object: order, kind: milestones, at: shipped_at}
"""
folder = pathlib.Path(tempfile.mkdtemp(dir="/tmp/review-a1"))
store = FileFlowStore(folder)
now = datetime.now(UTC)
for name, table in (("a", "orders"), ("b", "orders2")):
    flow = read_flow(FLOW.replace("NAME", name).replace("TABLE", table)).certify(by="x", at=now)
    store.save(flow, Fingerprint("n", "w"), now)
print("kept:", [s.flow.name for s in store.all()])
one = sorted(folder.glob("*.yaml"))[0]
text = one.read_text()
print("saved_at line:", [l for l in text.splitlines() if l.startswith("saved_at")])
# 1. a person rewrites the time by hand, as YAML writes one, without an offset
one.write_text(re.sub(r"saved_at: .*", "saved_at: 2026-12-22 10:00:00", text))
try:
    print("kept:", [s.flow.name for s in store.all()])
except Exception as e:
    print("store.all() raised", type(e).__name__, e)
one.write_text(text)
# 2. a position that is no number: layout is no part of the definition, so the file stays certified
one.write_text(text.replace("flow:\n", "flow:\n  layout:\n    positions:\n      placed: [.nan, 0]\n", 1))
kept = store.all()
print("still certified:", [(s.flow.name, s.flow.status, s.flow.layout.positions) for s in kept])
