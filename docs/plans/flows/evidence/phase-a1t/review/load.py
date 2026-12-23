import asyncio, asyncpg
from tests.flows.support import load_world
from truejoin.adapters.outbound.flows.flow_files import write_flow
async def m():
    PG=dict(host="127.0.0.1",port=5544,user="flows",password="flows")
    a=await asyncpg.connect(database="flows",**PG)
    await a.execute("DROP DATABASE IF EXISTS review_cli"); await a.execute("CREATE DATABASE review_cli"); await a.close()
    w=load_world("tedarik"); c=await asyncpg.connect(database="review_cli",**PG)
    for s in w.statements: await c.execute(s)
    open("/tmp/review-a1t/def.yaml","w").write(write_flow(w.flow))
asyncio.run(m())
