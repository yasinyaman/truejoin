import json,sys
from tests.flows.support import load_world
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
out={}
for w in ("tedarik","musteri"):
    for n,f in load_world(w).flows.items():
        for d in DIALECTS:
            g=changed(f,dialect=d); out[f"{w}/{n}/{d}/digest"]=g.definition
            for c in (SqlglotFlowCompiler,SqlglotFlowCheckCompiler):
                for k,q in c().compile(g).queries.items(): out[f"{w}/{n}/{d}/{c.__name__}/{k}"]=q.sql
json.dump(out,open(sys.argv[1],"w"),indent=0,sort_keys=True); print(len(out))
