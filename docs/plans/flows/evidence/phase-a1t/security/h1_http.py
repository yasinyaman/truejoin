"""The real app (lifespan, keys, masking, trail): who gets counted_by, settings, tampering, differencing, leaks."""
import sys, os, json, logging, io, asyncio, tempfile, itertools, math, re, shutil
sys.path.insert(0,"/home/claude/truejoin-sec")
from pathlib import Path
from cryptography.fernet import Fernet
os.environ["TRUEJOIN_SECRET_KEY"]=Fernet.generate_key().decode()
buf=io.StringIO(); h=logging.StreamHandler(buf); h.setLevel(0); logging.getLogger().addHandler(h)
import yaml
from tests.flows.test_masking import Installation, L_MONEY, L_NAMES, SUPPLY, PLAIN, get, KEYS
from tests.flows.adapters.test_sqlglot_flow import changed
from truejoin.adapters.inbound.http.app import runtime_of
T=Path(tempfile.mkdtemp(dir="/tmp/security-a1t")); firm=T/"SRVPATH-presets"; firm.mkdir()
(firm/"acme-gizli.yaml").write_text("preset: acme-gizli\ntitle: TITLE-SECRET\nextends: production\nrules: {shared: equal, days: calendar, due_day: end}\n")
def new(labels,name,**k):
    here=Installation(T/name,labels,presets=firm,settings_store={"path":str(T/f"{name}-settings.json")},**k)
    for f in (T/name/"flows").glob("*.yaml"): f.unlink()
    for fl in (changed(SUPPLY,preset="acme-gizli",rules={"grace_days":4}),changed(PLAIN,name="supply-plain",preset="acme-gizli")):
        asyncio.run(here.served.flows.certify(fl,"tedarik",by="ayse",accepted=frozenset({"order_holds"})))
    return here
here=new(L_MONEY,"a")
def norm(j):
    return {k:(sorted(v,key=json.dumps) if k=='transitions' else v) for k,v in j.items()}
print("== counted_by, who gets it")
app_cm=here.running()
with app_cm as c:
    for who in ("okur","finans","denetci","admin","ruled","ruled-exempt","clerk-finance","nokey"):
        for fl in ("supply-chain","supply-plain","none-such"):
            r=get(c,who,f"/{fl}"); print(f"{who:13} {fl:13} {r.status_code} counted_by={'counted_by' in r.text} acme={'acme' in r.text}", r.json().get("detail","")[:90] if r.status_code!=200 else "")
    r=c.get("/api/v1/flows/supply-chain"); print("no header",r.status_code,r.text[:80])
    okd=get(c,"denetci","/supply-chain").json(); print("counted_by:",json.dumps(okd["counted_by"])[:420]); print("path/title in answer:", "SRVPATH" in json.dumps(okd) or "TITLE-SECRET" in json.dumps(okd))
    print("== differencing by a masked caller (amount_total masked), rules set")
    got=set(); n=0; F=("supply-chain","supply-plain"); base={}
    for who in ("okur","clerk-finance"):
        for d in range(1,31):
            for fl in F:
                r=get(c,who,f"/{fl}/metrics",**{"from":"2026-01-01","to":f"2026-06-{d:02d}"}); n+=1
                got.add((fl,r.status_code,"measures" in r.text and bool(r.json().get("measures"))))
    print(n,"reads:",sorted(got))
    s=here.served.factory.databases["tedarik"]; before=get(c,"okur","/supply-plain/metrics").json() 
    s._run("UPDATE purchase_order SET amount_total = amount_total * 7 + id"); after=get(c,"okur","/supply-plain/metrics").json() 
    print("figures a masked caller gets change with the masked column:",norm(before)!=norm(after), 'transitions only reordered:',before!=after)
    print("== settings")
    H=lambda w:{"X-API-Key":f"k-{w}"}
    WS,SS="settings.flows.checks.warn_share","settings.flows.checks.stop_share"
    for w in ("okur","finans","ruled"):
        print(w,"GET",c.get("/api/v1/settings",headers=H(w)).status_code,"PUT",c.put("/api/v1/settings",headers=H(w),json={"changes":{WS:1,SS:1},"confirm":[WS,SS]}).status_code)
    print("nobody GET",c.get("/api/v1/settings").status_code)
    paths=[r.path for r in c.app.routes if getattr(r,"path","").startswith("/ui")]
    for p in sorted(set(paths)):
        if "{" in p: continue
        for w in ("okur",None):
            r=c.get(p,headers=H(w) if w else {}); x=r.text
            if any(k in x for k in ("warn_share","presets_path","SRVPATH","acme-gizli")): print("  ",p,w,r.status_code,[k for k in ("warn_share","presets_path","SRVPATH","acme-gizli") if k in x])
    figs=get(c,"denetci","/supply-chain/metrics").json(); dig=okd["digest"]
    def put(ch,conf=(WS,SS),raw=None,reset=()):
        body=raw or json.dumps({"changes":ch,"confirm":list(conf),"reset":list(reset)})
        try: r=c.put("/api/v1/settings",headers={**H("admin"),"content-type":"application/json"},content=body)
        except Exception as e: return ("EXC",type(e).__name__,str(e)[:80])
        v=runtime_of(c.app).container.settings.settings.flows.checks
        return r.status_code,(r.json().get("detail") if r.status_code!=200 else ""),(v.warn_share,v.stop_share)
    B=lambda a,b:'{"changes":{"%s":%s,"%s":%s},"confirm":["%s","%s"]}'%(WS,a,SS,b,WS,SS)
    for a,b in (("NaN","NaN"),("NaN","0.5"),("0.1","Infinity"),("-Infinity","0.5"),("1e999","1"),('"0.3"','"0.6"'),('"nan"','"1"'),("true","true"),("null","null"),("[0.1]","0.5"),("0","0"),("-0.0","0.5"),("5e-324","5e-324"),("1.0000000000000001","1"),("1","1")):
        print(f"{a:>20} {b:<9}",str(put(None,raw=B(a,b)))[:230])
    print("unconfirmed",put({SS:0.9},conf=())); print("unconfirmed reset",put({},conf=(),reset=(SS,)))
    print("presets_path",put({"settings.flows.presets_path":"/etc"},conf=("settings.flows.presets_path",)))
    print("whole block",put({"settings.flows.checks":{"warn_share":1,"stop_share":1}},conf=("settings.flows.checks",)))
    print("figures and digest the same at 1/1:",norm(get(c,"denetci","/supply-chain/metrics").json())==norm(figs), get(c,"denetci","/supply-chain").json()["digest"]==dig)
    print("reset confirmed",put({},reset=(WS,SS)))
    print("== the kept file edited by hand")
    (file,)=[f for f in here.served.folder.glob("*.yaml") if "name: supply-chain" in f.read_text()]
    orig=file.read_text(); 
    def tamper(label,fn):
        d=yaml.safe_load(orig); fn(d); file.write_text(yaml.safe_dump(d,sort_keys=False)); mark=buf.tell()
        r=get(c,"denetci","/supply-chain"); m=get(c,"denetci","/supply-chain/metrics"); j=r.json()
        same=m.status_code==200 and norm(m.json())==norm(figs)
        print(f"{label:26} look={r.status_code} metrics={m.status_code} figures same={same} counted_by={json.dumps(j.get('counted_by'))[:230] if r.status_code==200 else j['detail'][:80]}"); file.write_text(orig)
    fl=lambda d:d["flow"]
    tamper("rules_from all default",lambda d:d.__setitem__("rules_from",{k:"default" for k in d["rules_from"]}))
    tamper("rules_from forged preset",lambda d:d["rules_from"].__setitem__("shared","preset iso-certified"))
    tamper("rules_from injected",lambda d:d["rules_from"].__setitem__("shared","preset <script>"))
    tamper("preset renamed",lambda d:fl(d).__setitem__("preset","iso-certified"))
    tamper("preset gone",lambda d:fl(d).pop("preset"))
    tamper("grace 4->9",lambda d:fl(d)["rules"].__setitem__("grace_days",9))
    tamper("shared removed",lambda d:fl(d)["rules"].pop("shared"))
    tamper("rules removed",lambda d:fl(d).pop("rules"))
    tamper("rules+preset removed",lambda d:(fl(d).pop("rules"),fl(d).pop("preset")))
    tamper("grace '4' text",lambda d:fl(d)["rules"].__setitem__("grace_days","4"))
    tamper("grace injection",lambda d:fl(d)["rules"].__setitem__("grace_days","4' DAYS' LOGMARK"))
    tamper("grace true",lambda d:fl(d)["rules"].__setitem__("grace_days",True))
    print("== a preset changes after certifying")
    (firm/"acme-gizli.yaml").write_text("preset: acme-gizli\nrules: {grace_days: 300, shared: by_line}\n")
    print("figures same:",norm(get(c,"denetci","/supply-chain/metrics").json())==norm(figs), "counted_by same:",get(c,"denetci","/supply-chain").json()["counted_by"]==okd["counted_by"])
trail=here.served.trail.read_text(); log=buf.getvalue()
print("== leaks: audit events",len(trail.splitlines()),"log chars",len(log))
for k in ("SELECT","SRVPATH","TITLE-SECRET","acme-gizli","amount_total","LOGMARK","0.3","warn_share","3800",str(T)): print(f"  {k[:30]:32} trail={k in trail} log={k in log}")
print([json.loads(l).get("change") for l in trail.splitlines() if "settings" in l][:3]); 
print("log lines about the kept file:"); print("\n".join(l[:300] for l in log.splitlines() if "Stored flow" in l or "LOGMARK" in l)[:900])
shutil.rmtree(T)
