"""A link swapped in between the look and the read; the merge bomb; certify against read; a preset that takes the stop away."""
import sys, os, threading, time, tempfile, asyncio, shutil, multiprocessing as mp
sys.path.insert(0,"/home/claude/truejoin-sec")
from pathlib import Path
from datetime import datetime
from truejoin.adapters.outbound.flows.preset_files import PresetFiles
R=Path(tempfile.mkdtemp(dir="/tmp/security-a1t")); D=R/"firm"; D.mkdir(); (R/"out.yaml").write_text("preset: MARK-outside\n")
(R/"good").write_text("preset: x\n"); stop=False
def flip():
    n=0
    while not stop:
        n+=1; t=D/f".t{n%2}"
        if n%2: os.symlink(R/"out.yaml",t)
        else: shutil.copy(R/"good",t)
        os.replace(t,D/"x.yaml")
th=threading.Thread(target=flip); (D/"x.yaml").write_text("preset: x\n"); th.start(); hit=n=0; t0=time.time()
while time.time()-t0<40:
    n+=1; hit+=any("MARK-outside" in b.why for b in PresetFiles(D).found().refused)
stop=True; th.join(); print(f"link race: {hit} of {n} listings read the file outside")
def bomb(k):
    L=["a0: &a0 {x: 1}"]+[f"a{i}: &a{i} {{<<: [{', '.join([f'*a{i-1}']*10)}]}}" for i in range(1,k)]; d=Path(tempfile.mkdtemp(dir=R)); (d/"b.yaml").write_text("\n".join(L)); print("bytes",(d/"b.yaml").stat().st_size); PresetFiles(d).found()
p=mp.Process(target=bomb,args=(10,)); p.start(); p.join(45)
try: rss=[l for l in open(f"/proc/{p.pid}/status") if "VmRSS" in l][0].split()[1]
except Exception: rss="?"
print("merge bomb of 10 levels still running after 45 s:",p.is_alive(),"RSS kB",rss); p.kill(); p.join()
from tests.flows.support import Served, load_world
from tests.flows.adapters.test_sqlglot_flow import changed
S=load_world("tedarik").flow
async def race():
    s=Served(R/"s","tedarik",least=1).flows; a=changed(S); b=changed(S,rules={"entry":"last","backdated":"kept","grace_days":60}); w=(datetime(2026,1,1),datetime(2026,7,1)); want={}
    sig=lambda f:repr((f.stock,f.inflow,sorted(f.transitions.items()),sorted(f.days.items()),f.late))
    for f in (a,b):
        await s.certify(f,"tedarik",by="x"); r=await s.read(S.name,"tedarik",*w); want[r.stored.flow.digest]=sig(r.figures)
    print("the two differ:",len(set(want.values()))==2); bad=n=miss=0
    async def writer():
        for i in range(25): await s.certify((a,b)[i%2],"tedarik",by="x")
    t=asyncio.create_task(writer())
    while not t.done():
        try: r=await s.read(S.name,"tedarik",*w); n+=1; bad+=want[r.stored.flow.digest]!=sig(r.figures)
        except Exception as e: miss+=1; print(type(e).__name__,str(e)[:80])
    await t; print("reads during certifying",n,"figures not of their digest",bad,"errors",miss)
    # a preset that says backdated: kept, on stages in the wrong order
    firm=R/"p"; firm.mkdir(); st=S.model_dump(by_alias=True)["stages"]; wrong=[st[1],st[0],*st[2:]]
    s2=Served(R/"s2","tedarik",least=1,presets=firm).flows; f=changed(S,stages=wrong,preset="firma")
    for text in ("preset: firma\nrules: {grace_days: 1}\n","preset: firma\nrules: {grace_days: 1, backdated: kept}\n"):
        (firm/"firma.yaml").write_text(text)
        try: d=await s2.certify(f,"tedarik",by="x"); print("certified, accepted =",d.stored.flow.certification.accepted,[ (r.outcome,r.message[:70]) for r in d.checked.report.results if r.name=="order_holds" and r.outcome!="pass"])
        except Exception as e: print("refused:",e)
asyncio.run(race()); shutil.rmtree(R)
