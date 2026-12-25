import asyncio, datetime as dt, runpy, sys
src=open('/tmp/review-a1t/figures.py').read().replace("asyncio.run(main())","")
exec(src)
from truejoin.application.flows.checker import FlowChecker
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
async def go():
    name,fl,rows,_=SH[-1]
    for shared in ("by_line","equal"):
        f=ruled(fl,shared=shared); db=reading(rows,"postgres")
        r=await FlowChecker(SqlglotFlowCheckCompiler()).check(f,db,at=dt.datetime(2026,2,1),offset_minutes=0)
        print(shared,[(x.name,x.outcome,x.message) for x in r.results if x.name in("link_fans","nobodys")], "stops",[s.name for s in r.stops])
asyncio.run(go())
