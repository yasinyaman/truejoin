"""The allow list's attack inputs in every place of flows with moments, under each rule value; reads judged here."""
import re, sys, time, collections
sys.path.insert(0,"/home/claude/truejoin-sec")
import sqlglot, logging, signal
logging.disable(50)
from sqlglot import exp
from sqlglot.tokens import TokenType
if 1:
  pass
from tests.dashboards.adapters.test_allow_list import PAYLOADS, MORE, WORKING, smuggling
from tests.flows.support import load_world
from tests.flows.adapters.test_sqlglot_flow import changed, BARE
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
from truejoin.adapters.outbound.sqlglot_flow_checks import SqlglotFlowCheckCompiler
from truejoin.ports.flow_sql import FlowSqlError
sup,lead=load_world("tedarik").flow,load_world("musteri").flow
RULES=[{},{"entry":"last"},{"backdated":"kept"},{"days":"calendar"},{"due_day":"end"},{"grace_days":365},{"shared":"equal"},{"entry":"last","backdated":"kept","days":"calendar","due_day":"end","grace_days":7,"shared":"equal"}]
P={**PAYLOADS,**MORE,"working":WORKING,"w2":smuggling("(SELECT COUNT(*) FROM pg_sleep(3)) > 0"),"sub":"(SELECT COUNT(*) FROM res_users) > 0","mark2":":at IS NULL","own-other":"EXISTS (SELECT 1 FROM stock_move)"}
def at(place,d,e,r):
    if place=="log": return changed(lead,dialect=d,logs__order_log__counts=[{"expr":e}],rules=r)
    if place=="count": return changed(sup,dialect=d,objects__order__counts=[{"expr":e}],rules=r)
    if place=="expr": return changed(sup,dialect=d,measures__amount__expr=e,rules=r)
    return changed(lead,dialect=d,measures__amount__unit=e,rules=r)
def out(*_):
    print(sys.argv[1:],"at",where,dict(tot),"s",round(time.time()-t0),"bad",len(bad),bad[:6]); print("accepted:",sorted({k[1] for k in acc})); print("refusals with SQL:",list(refusals)[:3]); sys.stdout.flush()
    if _: import os; os._exit(0)
signal.signal(signal.SIGTERM,out); where=""
seen=set(); t0=time.time(); tot=collections.Counter(); bad=[]; acc=collections.Counter(); refusals=set()
for d in (sys.argv[1],):
  texts={**P,**{f"bare{i}":x for i,(dd,x,_) in enumerate(BARE) if dd==d}}
  for pl in sys.argv[2].split(","):
    for name,e in texts.items():
      where=(pl,name)
      ok0=None
      for r in RULES:
        outcome=[]
        for comp in (SqlglotFlowCompiler(),SqlglotFlowCheckCompiler()):
          tot["tried"]+=1
          try: q=comp.compile(at(pl,d,e,r)).queries
          except FlowSqlError as x:
              outcome.append("no"); 
              if "PWN" in str(x) and "SELECT" in str(x): refusals.add(str(x)[:100])
              continue
          except Exception as x: outcome.append(type(x).__name__); bad.append((d,pl,name,r,type(x).__name__,str(x)[:80])); continue
          outcome.append("yes"); acc[(d,name)]+=1
          for one in q.values():
              if one.sql in seen: continue
              seen.add(one.sql); tot['distinct statements']+=1
              tree=sqlglot.parse_one(re.sub(r'(?<![\w:]):([a-z_]\w*)',"'2026-01-01'",one.sql),dialect=d); ctes={c.alias for c in tree.find_all(exp.CTE)}
              t={x.name for x in tree.find_all(exp.Table)}-ctes-set(at(pl,d,"1 = 1",r).tables)
              raw=any(k.text.upper()=="PWN" and k.token_type not in (TokenType.STRING,TokenType.IDENTIFIER) for k in sqlglot.tokenize(one.sql,read=d))
              if t or raw: bad.append((d,pl,name,r,t,raw))
        if ok0 is None: ok0=outcome
        elif outcome!=ok0: bad.append((d,pl,name,r,"differs from default",ok0,outcome))
where="END"; out()
