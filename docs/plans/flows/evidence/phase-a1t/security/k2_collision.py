"""Two definitions with one 12-digit digest (48 bits): the statements cache and the masking answer are keyed by it."""
import sys, json, hashlib, time, asyncio, tempfile
sys.path.insert(0,"/home/claude/truejoin-sec")
from pathlib import Path
import numpy as np
from tests.flows.support import Served, load_world
from tests.flows.adapters.test_sqlglot_flow import changed
from truejoin.domain.flows import flow as F
W=load_world("tedarik"); S=W.flow
MARK="7777777777"
# A: harmless, reads no masked column. B: other counting rules and the amounts. Both vary in one literal only.
WO=W.flows["work-orders"]; A=changed(WO,name="harmless",measures={},**{f"objects__{WO.follows}__counts":[{"expr":f"id <> {MARK}"}]})
B=changed(S,name="other",rules={"grace_days":60,"entry":"last"},objects__order__counts=[{"expr":"state <> 'cancel'"},{"expr":f"id <> {MARK}"}])
def canon(f):
    got={}; o=F.json.dumps
    def d(x,**k): got["t"]=o(x,**k); return got["t"]
    F.json.dumps=d
    try: f.definition
    finally: F.json.dumps=o
    return got["t"].encode()
N=1<<25
def table(f):
    t=canon(f); i=t.index(MARK.encode()); assert t.count(MARK.encode())==1
    h=hashlib.sha256(t[:i]); tail=t[i+10:]; out=np.empty(N,dtype=np.uint64); fb=int.from_bytes
    for n in range(N):
        c=h.copy(); c.update(b"%d"%(1000000000+n)+tail); out[n]=fb(c.digest()[:6],"big")
    return out
t0=time.time(); a,b=table(A),table(B); hit=np.intersect1d(a,b); print("hashes",2*N,"seconds",round(time.time()-t0),"collisions",len(hit))
if len(hit):
    na,nb=int(np.where(a==hit[0])[0][0]),int(np.where(b==hit[0])[0][0]); fill=lambda f,n: type(f).model_validate(json.loads(f.model_dump_json(by_alias=True).replace(MARK,str(1000000000+n))))
    A2,B2=fill(A,na),fill(B,nb); print("digests",A2.digest,B2.digest,"definitions differ:",A2.definition!=B2.definition)
    async def main():
        s=Served(Path(tempfile.mkdtemp(dir="/tmp/security-a1t")),"tedarik",least=1).flows
        from datetime import datetime
        w=(datetime(2026,1,1),datetime(2026,7,1))
        await s.certify(A2,"tedarik",by="a"); own={k:g.value for k,g in (await s.read("harmless","tedarik",*w)).figures.stock.items()}
        s2=Served(Path("/tmp/security-a1t/k2"),"tedarik",least=1).flows
        await s2.certify(B2,"tedarik",by="b"); await s2.certify(A2,"tedarik",by="a")
        print("kept:",sorted(k.flow.name for k in s2.kept()))
        r=await s2.read("harmless","tedarik",*w); print("harmless alone:",{k:str(v) for k,v in own.items()}); print("harmless beside its twin:",{k:str(g.value) for k,g in r.figures.stock.items()},"counted",r.figures.counted.value)
    asyncio.run(main())
