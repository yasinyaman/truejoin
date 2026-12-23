"""What the list of flows costs a masked caller: it has to know what each kept flow reads.

Run: .venv/bin/python docs/plans/flows/spike/masking/list_cost.py

The product's own service and store over the supply world on DuckDB, with 1, 20 and 100 kept
flows of different definitions. ``first`` is the first list of a server (each flow's SQL is
written, in a thread), ``again`` the median of the ones after it. ``held`` is the longest the
event loop was kept from a task that wants to run every millisecond: here the source is
DuckDB in this process, asked on the loop, where a real driver would let it go.
"""

from __future__ import annotations

import asyncio
import statistics
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))

from tests.flows.adapters.test_sqlglot_flow import changed  # noqa: E402
from tests.flows.support import Served, load_world  # noqa: E402
from truejoin.adapters.inbound.http.olap import masking_policy  # noqa: E402
from truejoin.application.flows.reuse import fingerprint_here  # noqa: E402
from truejoin.application.settings import MaskingConfig  # noqa: E402
from truejoin.domain.governance.access import AccessScope  # noqa: E402
from truejoin.domain.governance.masking import CatalogMasking  # noqa: E402

DB = "tedarik"
RULES = MaskingConfig(enabled=True, rules={"money": "null"})
LABELS = {"purchase_order": {"amount_total": "money"}}
OKUR = AccessScope(masked=True, masking={DB: CatalogMasking(masking_policy(RULES), LABELS)})


async def timed(work) -> tuple[float, float]:
    """How long ``work`` took, and the longest the loop was held while it did, in ms."""
    held, done = 0.0, False

    async def tick() -> None:
        nonlocal held
        while not done:
            before = time.perf_counter()
            await asyncio.sleep(0.001)
            held = max(held, time.perf_counter() - before - 0.001)

    ticking = asyncio.create_task(tick())
    await asyncio.sleep(0.01)
    held, start = 0.0, time.perf_counter()
    await work()
    took = time.perf_counter() - start
    done = True
    await ticking
    return took * 1000, held * 1000


async def keep(served: Served, how_many: int) -> None:
    """Half of them read the masked amount. Kept as certifying keeps them, without its checks."""
    supply, now = load_world(DB).flows["supply-chain"], datetime.now(UTC)
    config = served.flows.database(DB)
    for n in range(how_many):
        masked = {} if n % 2 else supply.model_dump(by_alias=True)["measures"]
        counts = [{"expr": f"state <> 'none {n}'"}]
        flow = changed(supply, name=f"flow {n}", measures=masked, objects__order__counts=counts)
        async with served.flows._opened(config) as gateway:
            profiler = served.flows.profiler_for(gateway, config)
            here = await fingerprint_here(served.flows.statements, profiler, flow)
        assert here is not None
        served.flows.store.save(flow.certify(by="x", at=now), here, now)


async def main() -> None:
    print(
        f"{'kept':>5} {'caller':<8} {'listed':>6} {'first':>9} {'held':>7} {'again':>9} {'held':>7}"
    )
    for how_many in (1, 20, 100):
        with tempfile.TemporaryDirectory() as folder:
            await keep(Served(Path(folder), DB), how_many)
            for caller, may_read in (
                ("exempt", None),
                ("masked", lambda reads: not OKUR.masked_of(DB, reads)),
            ):
                flows = Served(Path(folder), DB).flows  # a server just started
                listed = 0

                async def list_them(flows=flows, may_read=may_read) -> None:
                    nonlocal listed
                    listed = len(await flows.fitting(DB, may_read))

                first, held = await timed(list_them)
                again = [await timed(list_them) for _ in range(7)]
                took = statistics.median(ms for ms, _ in again)
                worst = max(lag for _, lag in again)
                print(
                    f"{how_many:>5} {caller:<8} {listed:>6} {first:>6.0f} ms {held:>4.0f} ms "
                    f"{took:>6.0f} ms {worst:>4.0f} ms"
                )
            # What the rule adds, alone: every flow judged, its SQL already written.
            kept = flows.kept()
            for tables in (1, 1000):
                labels = {**LABELS, **{f"t{n}": {"a": "money"} for n in range(tables - 1)}}
                scope = AccessScope(
                    masked=True, masking={DB: CatalogMasking(masking_policy(RULES), labels)}
                )
                start = time.perf_counter()
                for stored in kept:
                    scope.masked_of(DB, await flows.reads(stored.flow))
                took = (time.perf_counter() - start) * 1000
                print(f"{'':>5} judging alone, {tables} labelled table(s): {took:.1f} ms")


if __name__ == "__main__":
    asyncio.run(main())
