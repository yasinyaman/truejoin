"""A copy of a kept file left in the folder under a name the store would not give one."""
import asyncio, shutil, sys, tempfile
from pathlib import Path
sys.path.insert(0, "/home/claude/truejoin")
from tests.flows.support import Served
from tests.flows.adapters.test_sqlglot_flow import changed

async def main():
    served = Served(Path(tempfile.mkdtemp(dir="/tmp/review-a1")), "tedarik")
    flow = served.world.flow
    first = await served.flows.certify(flow, "tedarik", by="x")
    kept = served.folder / f"{first.stored.name}.yaml"
    shutil.copy(kept, served.folder / "supply-chain (copy).yaml")       # somebody keeps a copy beside it
    print("kept() now:", [(s.name, s.flow.name) for s in served.flows.store.all()])
    try:
        await served.flows.certify(changed(flow, measures={}), "tedarik", by="x")
        print("certified again")
    except Exception as e:
        print("certify raised:", type(e).__name__, e)
    print("in the folder after:", sorted(p.name for p in served.folder.glob("*.yaml")))
    print("served as 'supply-chain':", served.flows.kept_as("supply-chain").flow.digest, "| the new definition:", changed(flow, measures={}).digest)
asyncio.run(main())
