import copy, yaml
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
BASE = yaml.safe_load(open("/home/claude/truejoin/tests/flows/fixtures/tedarik/flows/supply-chain.yaml"))
for label, expr in {
  "extract": 'EXTRACT("epoch FROM date_order) >= 0 OR (SELECT COUNT(*) FROM pg_sleep(3)) > -1 OR EXTRACT(epoch FROM date_order" FROM date_order) >= 0',
  "cast":    'CAST(id AS "bigint) >= 0 OR (SELECT COUNT(*) FROM res_partner) >= 0 OR CAST(id AS bigint")',
}.items():
    raw = copy.deepcopy(BASE); raw["objects"]["order"]["counts"]=[{"expr":expr,"evidence":"human"}]
    q = SqlglotFlowCompiler().compile(read_flow(yaml.safe_dump(raw))).query("counted")
    s = q.sql
    print(f"=== {label} ===")
    print(s[s.find("WHERE"): s.find("UNION")])
