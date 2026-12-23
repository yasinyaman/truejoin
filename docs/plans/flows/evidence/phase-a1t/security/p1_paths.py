"""The firm's folder with everything in it that should not be; what the refusals say; oracles; denial of service."""
import sys, os, socket, time, tempfile, unicodedata, multiprocessing as mp, resource
from pathlib import Path
from truejoin.adapters.outbound.flows.preset_files import PresetFiles
R=Path(tempfile.mkdtemp(dir="/tmp/security-a1t")); D=R/"firm"; D.mkdir()
(R/"outside.yaml").write_text("preset: outside\ntitle: TOPSECRET-TITLE\nrules: {grace_days: 9}\n")
(R/"secret").write_text("root:TOPSECRET:0:0\n"); (R/"locked").mkdir(mode=0o700)
def ln(n,t): os.symlink(t,D/n)
ln("passwd.yaml","/etc/passwd"); ln("shadow.yaml","/etc/shadow"); ln("rel.yaml","../secret"); ln("outside.yaml","../outside.yaml")
ln("nothere.yaml","/etc/nothere-xyz"); ln("dirout.yaml","/etc"); ln("dev.yaml","/dev/zero"); ln("rnd.yaml","/dev/random"); ln("self.yaml","self.yaml"); ln("fd.yaml","/proc/self/environ"); ln("stdin.yaml","/dev/stdin")
os.mkdir(D/"dir.yaml"); (D/"sub").mkdir(); (D/"sub"/"in.yaml").write_text("preset: in\n"); ln("in.yaml","sub/in.yaml"); ln("hop.yaml","sub/hop"); os.symlink("/etc/passwd",D/"sub"/"hop")
os.mkfifo(D/"pipe.yaml"); s=socket.socket(socket.AF_UNIX); s.bind(str(D/"sock.yaml"))
os.link(R/"outside.yaml",D/"hard.yaml")
(D/"..yaml").write_text("preset: ..\n"); (D/"...yaml").write_text("x"); (D/"Acme.yaml").write_text("preset: Acme\n"); (D/"acme.yaml").write_text("preset: acme\nrules: {grace_days: 3}\n")
(D/"acme\u0301.yaml").write_text("preset: acme\n"); (D/"\x1b[31mred.yaml").write_text("a"); (D/"new\nline.yaml").write_text("a"); (D/"a\u202eb.yaml").write_text("a")
open(os.path.join(os.fsencode(D),b"\xff\xfe.yaml"),"wb").write(b"a")
(D/"lat.yaml").write_bytes(b"preset: \xff\xfe TOPSECRET"); (D/"notyaml.yaml").write_text("TOPSECRET: [\n"); (D/"quote.yaml").write_text("preset: quote\nTOPSECRET-KEY: 1\n"); (D/"q2.yaml").write_text("preset: q2\nrules: {grace_days: TOPSECRET-VALUE}\n")
t=time.time(); f=PresetFiles(D).found(); print("found in",round(time.time()-t,3),"usable",sorted(f.usable))
for b in f.refused: print("  ",ascii(b.where),"|",ascii(b.why)[:190])
blob="".join(b.why for b in f.refused); print("content of /etc/passwd or outside in it:", "root:" in blob or "TOPSECRET-TITLE" in blob)
print("== a definition's name")
import yaml
from truejoin.adapters.outbound.flows.flow_files import read_flow
W=Path("/home/claude/truejoin-sec/tests/flows/fixtures/tedarik/flows/supply-chain.yaml").read_text()
for n in ("../outside","/etc/passwd","passwd.yaml","sub/in","acme\n","ACME","acme ","a\u0063me","ａcme","..","","a"*65,"acme\x00"):
    try: print(ascii(n)[:40],"accepted:",read_flow(W+yaml.safe_dump({"preset":n})).preset)
    except Exception as e: print(ascii(n)[:40],str(e)[:110].replace("\n"," "))
print("== denial of service, each in a process of its own (20 s, 2 GB)")
def run(make,q):
    resource.setrlimit(resource.RLIMIT_AS,(2<<30,2<<30))
    d=Path(tempfile.mkdtemp(dir=R)); make(d); (d/"fine.yaml").write_text("preset: fine\n"); t=time.time()
    try: f=PresetFiles(d).found(); q.put((round(time.time()-t,2),len(f.usable),[b.why[:90] for b in f.refused][:2]))
    except BaseException as e: q.put(("RAISED",type(e).__name__,str(e)[:90],round(time.time()-t,2)))
def bomb(d,n=9,w=9):
    L=["a0: &a0 {x: 1}"]+[f"a{i}: &a{i} [{', '.join([f'*a{i-1}']*w)}]" for i in range(1,n)]; (d/"b.yaml").write_text("\n".join(L)+"\n")
def merge(d,n=8,w=10):
    L=["a0: &a0 {x: 1}"]+[f"a{i}: &a{i} {{<<: [{', '.join([f'*a{i-1}']*w)}]}}" for i in range(1,n)]; (d/"b.yaml").write_text("\n".join(L)+"\n"); print("   merge file bytes",(d/"b.yaml").stat().st_size)
def deep(d): (d/"b.yaml").write_text("["*200000)
def big(d): (d/"b.yaml").write_bytes(b"preset: b\ntitle: "+b"x"*300_000_000)
def sparse(d): open(d/"b.yaml","wb").truncate(50<<30)
def chain(d):
    for i in range(3000): (d/f"p{i}.yaml").write_text(f"preset: p{i}\n"+(f"extends: p{i-1}\n" if i else ""))
def hexint(d): (d/"b.yaml").write_text("preset: b\nrules: {grace_days: 0x"+"f"*5000+"}\n")
def hexname(d): (d/"b.yaml").write_text("preset: 0x"+"f"*5000+"\n")
for m in (bomb,merge,deep,big,sparse,chain,hexint,hexname):
    q=mp.Queue(); p=mp.Process(target=run,args=(m,q)); p.start(); p.join(20)
    if p.is_alive(): p.kill(); p.join(); print(m.__name__,"STILL RUNNING after 20 s, killed")
    else: print(m.__name__, q.get(timeout=2) if not q.empty() else f"no answer, exit {p.exitcode}")
import shutil; s.close(); shutil.rmtree(R)
