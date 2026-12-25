import asyncio, copy, time, datetime, yaml
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.bootstrap import load_settings
from truejoin.adapters.outbound.db.factory import DatabaseFactory
BASE = yaml.safe_load(open("/home/claude/truejoin/tests/flows/fixtures/tedarik/flows/supply-chain.yaml"))
CASES = {
  "control":       "state <> 'cancel'",
  # pg_sleep(3) hidden in the EXTRACT unit; tail left open for the compiler's ' FROM x.date_order)'
  "sleep-and": 'EXTRACT("epoch FROM date_order) >= 0 AND (SELECT COUNT(*) FROM pg_sleep(3)) > -1 AND EXTRACT(epoch" FROM date_order) >= 0',
  # read res_partner (a table this flow does NOT read) and gate the count on its contents
  "read-other":    'EXTRACT("epoch FROM date_order) >= 0 AND (SELECT COUNT(*) FROM res_partner) > 99999 OR EXTRACT(epoch" FROM date_order) >= 0',
}
async def main():
    s = load_settings("/tmp/security-a1/config.yaml")
    gw = DatabaseFactory().create(s.database("tedarik")); await gw.connect()
    try:
        for label, expr in CASES.items():
            raw = copy.deepcopy(BASE); raw["objects"]["order"]["counts"]=[{"expr":expr,"evidence":"human"}]
            try:
                q = SqlglotFlowCompiler().compile(read_flow(yaml.safe_dump(raw))).query("counted")
            except Exception as e:
                print(f"[{label}] compile refused: {str(e)[:90]}"); continue
            try:
                t0=time.time(); rows=await gw.execute_query(q.sql, q.bind({"at":datetime.datetime(2027,1,1)})); dt=time.time()-t0
                print(f"[{label}] RAN {dt:5.2f}s rows={list(rows)[:1]}")
            except Exception as e:
                print(f"[{label}] exec error {type(e).__name__}: {str(e)[:120]}")
    finally:
        await gw.disconnect()
asyncio.run(main())
