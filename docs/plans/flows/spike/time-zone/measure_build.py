"""T3 on the clock as built: the grown case of 50,000 records, one whole read, by turns.

    PYTHONPATH=. .venv/bin/python docs/plans/flows/spike/time-zone/measure_build.py
"""

import asyncio
import statistics
import time

from trial import gateway, raw, script, serve

from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.domain.flows.flow import Flow


async def main() -> None:
    grown = script("sameday/measure.py", "sameday")
    await serve.database("tz_own", list(grown.GROWN_ROWS))
    source = gateway("tz_own")
    await source.connect()
    clock = {"day": "Europe/Istanbul", "columns": "UTC"}
    flows = {
        "none": grown.GROWN,
        "said": Flow.model_validate({**grown.GROWN.model_dump(by_alias=True), "clock": clock}),
    }
    took: dict[str, list[float]] = {name: [] for name in flows}
    try:
        for _ in range(6):
            for name, flow in flows.items():
                whole = SqlglotFlowCompiler().compile(flow).whole
                assert whole is not None
                bound = whole.query.bind({k: grown.GIVEN[k] for k in whole.query.takes})
                start = time.perf_counter()
                await source.execute_query(whole.query.sql, bound)
                took[name].append(time.perf_counter() - start)
    finally:
        await source.disconnect()
        await raw("flows", "DROP DATABASE IF EXISTS tz_own WITH (FORCE)")
    own, said = (statistics.median(took[name][1:]) for name in flows)
    held = "held" if said <= 1.25 * own else "NOT HELD"
    print(f"T3  {held}: {said:.2f} s with a clock, {own:.2f} s without, {said / own:.2f} times (1.25)")


asyncio.run(main())
