import itertools, tempfile
from pathlib import Path
from tests.flows.adapters.test_flow_rules import SENT, ruled
from tests.flows.support import load_world
from truejoin.domain.flows.rules import SETTINGS
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.flows.preset_files import PresetFiles
seen={}; n=0
for combo in itertools.product(*[v if not isinstance(v,range) else (0,1,2,5,10,12,365) for v in SETTINGS.values()]):
    r=dict(zip(SETTINGS,combo)); seen.setdefault(ruled(SENT,**r).digest,[]).append(combo); n+=1
print("combinations",n,"digests",len(seen))
w=[f for f in load_world("tedarik").flows.values() if f.stages[0].kind=="snapshots"][0]
q=lambda f:{k:v.sql for k,v in SqlglotFlowCompiler().compile(f).queries.items()}
g=ruled(w,entry="last",backdated="kept",days="calendar",due_day="end",grace_days=9,shared="equal"); print("today's states: same SQL",q(w)==q(g),"| same digest",w.digest==g.digest)
d=tempfile.mkdtemp(); Path(d,"production.yaml").write_text("preset: production\nrules: {grace_days: 300}\n")
p=PresetFiles(d,Path("/nonexistent")).found(); print("package folder unreadable:",{n:(v.origin,dict(v.rules)) for n,v in p.usable.items()},[(r.where,r.why) for r in p.refused])
