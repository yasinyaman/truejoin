"""Columns the SQL names (parsed here, by scope) against CompiledFlow.touched, for every combination of rules."""
import re, sys, itertools, collections, time
sys.path.insert(0,"/home/claude/truejoin-sec")
from sqlglot import exp, parse_one
from sqlglot.optimizer.scope import traverse_scope
from tests.flows.support import load_world
from tests.flows.adapters.test_sqlglot_flow import changed
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.domain.flows.rules import SETTINGS
A,B=load_world("tedarik"),load_world("musteri")
sc=A.flows["supply-chain"]
def own():
    d=sc.model_dump(by_alias=True)
    d["name"]="own"
    d["objects"]["move"]["counts"].append({"expr":"product_id IS NOT NULL"})
    d["links"]["delivery_of_order"]["share"]="weight_x"      # a share on a link of its own
    d["measures"]["worth"]={"object":"production","expr":"product_qty * unit_cost","unit":"cost_ccy","at":[{"object":"move","column":"date_deadline"},{"object":"order","column":"date_order"}]}
    d["late"]=[{"stage":"delivered","after":[{"object":"order","column":"date_promise"},{"object":"production","column":"date_start"}]},{"stage":"received","after":[{"object":"order","column":"date_planned"}]}]
    return type(sc).model_validate(d)
flows=[sc,A.flows["work-orders"],B.flow,own()]
sets=[dict(zip(SETTINGS,c)) for c in itertools.product(("first","last"),("dropped","kept"),("elapsed","calendar"),("start","end"),(0,3),("by_line","equal"))]
def named(sql,dialect,tables):
    found=collections.defaultdict(set); loose=[]
    tree=parse_one(re.sub(r'(?<![\w:]):([a-z_]\w*)',"'2026-01-01'",sql),dialect=dialect)
    for s in traverse_scope(tree):
        real={a:src.name for a,src in s.sources.items() if isinstance(src,exp.Table)}
        for c in s.columns:
            if c.table:
                if c.table in real: found[real[c.table]].add(c.name)
            elif real:
                for t in real.values(): found[t].add(c.name)   # bare beside a real table: count it for each
        for t in real.values(): assert t in tables,(t,)
        if real:
            for st in s.expression.find_all(exp.Star):
                if not isinstance(st.parent,exp.Count): loose.append(st.parent.sql())
    return found,loose
t0=time.time(); n=0; bad=[]; base={}; over=collections.Counter()
for f in flows:
  for d in ("postgres","mysql","tsql","oracle"):
    use=sets if d==f.dialect else [sets[0],sets[-1],sets[21],sets[42]]
    for r in use:
        g=changed(f,dialect=d,rules=r)
        c=SqlglotFlowCompiler().compile(g); k=SqlglotFlowCheckCompiler().compile(g)
        assert c.touched==base.setdefault((f.name,d),c.touched)
        for q in [*c.queries.values(),*k.queries.values()]:
            n+=1; got,loose=named(q.sql,d,set(g.tables))
            if loose: bad.append((f.name,d,r,"star",loose))
            for t,cols in got.items():
                miss=cols-set(c.touched.get(t,()))
                if miss: bad.append((f.name,d,r,t,miss,q.columns))
print("statements",n,"seconds",round(time.time()-t0),"columns named and not in touched:",len(bad)); print(bad[:5])
g=changed(own(),rules=sets[-1]); print({t:sorted(c) for t,c in SqlglotFlowCompiler().compile(g).touched.items()})
