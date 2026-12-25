"""Hostile rule values through every reader; the SQL for what is accepted, four dialects."""
import itertools, sys, tempfile, re, yaml
from pathlib import Path
sys.path.insert(0,"/home/claude/truejoin-sec")
from tests.flows.support import load_world, FIXTURES
from tests.flows.adapters.test_sqlglot_flow import changed
from truejoin.adapters.outbound.flows.flow_files import read_flow
from truejoin.adapters.outbound.flows.preset_files import PresetFiles
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler
W=(FIXTURES/"tedarik/flows/supply-chain.yaml").read_text()
V={ # yaml text of a rule
 "tag-python":"!!python/object/apply:os.system ['id > /tmp/security-a1t/pwned']",
 "tag-str":"!!str 5","tag-int":"!!int '7'","tag-int-inj":"!!int \"7' DAYS'\"","float":"2.0","exp":"1e2","expdot":"1.0e+2","hex":"0x10","oct":"010","oct0o":"0o10","under":"1_0","sexa":"1:30","sexa-over":"9:59","true":"true","yes":"yes","big":"9"*50,"huge-dec":"9"*5000,"huge-hex":"0x"+"f"*5000,"negzero":"-0","neg":"-1","366":"366","365":"365","quote":"\"2' DAYS'; DROP TABLE x--\"","str2":"'2'","nan":".nan","inf":".inf","null":"null","list":"[1]","map":"{a: 1}","date":"2020-01-01","bin":"!!binary MTA=","set":"!!set {1}","unicode-digit":"\"２\""}
def outcome(f):
    try: return ("OK",f())
    except Exception as e: return (type(e).__name__, str(e)[:110].replace("\n"," "))
for n,t in V.items():
    a=outcome(lambda: read_flow(W+f"rules: {{grace_days: {t}}}\n").counted_by.grace_days)
    d=Path(tempfile.mkdtemp()); (d/"p.yaml").write_text(f"preset: p\nrules: {{grace_days: {t}}}\n"); 
    def pf():
        f=PresetFiles(d).found(); return repr(f.rules_of("p")) if "p" in f.usable else "refused: "+f.why_not("p")[:90]
    print(f"{n:14} flow={a}\n{'':14} preset={outcome(pf)}")
print("== merges, anchors, duplicate keys")
for n,t in {"merge":"x-: 1","m2":"rules: &r {grace_days: 3}\n","m3":"rules: {<<: {grace_days: 3}, entry: last}\n","m4":"rules: {<<: {grace_days: \"3' x\"}}\n","dup":"rules: {grace_days: 3}\nrules: {grace_days: 9}\n","key-int":"rules: {1: 2}\n","key-huge":"rules: {0x"+"f"*5000+": 2}\n","seq":"rules: [entry]\n","extra":"rules: {entry: first, sql: x}\n","entry-inj":"rules: {entry: \"last) FROM x--\"}\n","entry-case":"rules: {entry: LAST}\n"}.items():
    print(n, outcome(lambda: read_flow(W+t).rules))
print("== SQL text of everything accepted: tokens from the settings")
flow=load_world("tedarik").flow
from truejoin.domain.flows.rules import SETTINGS
for d in ("postgres","mysql","tsql","oracle"):
    for g in (1,365):
        q=SqlglotFlowCompiler().compile(changed(flow,dialect=d,rules={"grace_days":g,"due_day":"end"}))
        k=[k for k in q.queries if k[0]=="late"][0]
        s=q.queries[k].sql; i=s.find("deadlines"); print(d,g,s[i:i+330])
# skipping validation with model_construct/model_copy (what a bug would have to do)
print("== validation skipped by hand (model_copy)")
for bad in ("2' DAYS' OR 1=1--", 3.5, -4, True):
    for d in ("postgres","mysql","tsql","oracle"):
        f=changed(flow,dialect=d).model_copy(update={"rules":{"grace_days":bad}})
        r=outcome(lambda: [q.sql for k,q in SqlglotFlowCompiler().compile(f).queries.items() if k[0]=="late"][0])
        s=r[1]; i=s.find("deadlines"); print(repr(bad),d,r[0], s[i:i+190] if r[0]=="OK" else s)
