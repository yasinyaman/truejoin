"""Every odd preset file, each in a folder of its own beside one good preset."""
import os, sys, tempfile, time, traceback
from pathlib import Path
from truejoin.adapters.outbound.flows.preset_files import PresetFiles
GOOD="preset: good\nrules: {entry: last}\n"
bomb="a: &a [x,x,x,x,x,x,x,x,x]\n"+"".join(f"{c}: &{c} [{','.join(['*'+p]*9)}]\n" for p,c in zip("abcdefgh","bcdefghi"))
C={
 "bom":("x.yaml","\ufeffpreset: x\nrules: {entry: last}\n"),
 "crlf":("x.yaml","preset: x\r\nrules:\r\n  entry: last\r\n"),
 "tab":("x.yaml","preset: x\nrules:\n\tentry: last\n"),
 "bomb":("x.yaml",bomb+"preset: x\nrules: *i\n"),
 "bomb_rules":("x.yaml","preset: x\nrules:\n  entry: &a [1,1]\n  days: [*a,*a]\n"),
 "dup":("x.yaml","preset: x\nrules: {grace_days: 2, grace_days: 9}\n"),
 "rules_null":("x.yaml","preset: x\nrules: null\n"),
 "self":("x.yaml","preset: x\nextends: x\n"),
 "name64":("a"*64+".yaml",f"preset: {'a'*64}\n"),
 "name65":("a"*65+".yaml",f"preset: {'a'*65}\n"),
 "newline":("x\n.yaml","preset: \"x\\n\"\n"),
 "lookalike":("аcme.yaml","preset: аcme\n"),
 "case":("X.yaml","preset: x\n"),
 "hugehex":("x.yaml","preset: x\nrules: {grace_days: 0x"+"f"*4000+"}\n"),
 "hugehex_preset":("x.yaml","preset: 0x"+"f"*4000+"\n"),
 "hugehex_extends":("x.yaml","preset: x\nextends: 0x"+"f"*4000+"\n"),
 "hugehex_key":("x.yaml","preset: x\n0x"+"f"*4000+": 1\n"),
 "hugehex_title":("x.yaml","preset: x\ntitle: 0x"+"f"*4000+"\n"),
 "deep":("x.yaml","["*5000),
 "octal":("x.yaml","preset: x\nrules: {grace_days: 010}\n"),
 "sexagesimal":("x.yaml","preset: x\nrules: {grace_days: 1:30}\n"),
 "surrogate":("x.yaml",'preset: x\ntitle: "\\uD800"\n'),
 "tag":("x.yaml","!!python/object/apply:os.system ['id']\n"),
 "empty":("x.yaml",""),
 "two_docs":("x.yaml","preset: x\n---\npreset: x\n"),
}
for k,(f,t) in C.items():
    with tempfile.TemporaryDirectory() as d:
        (Path(d)/f).write_bytes(t.encode()); (Path(d)/"good.yaml").write_text(GOOD)
        s=time.time()
        try:
            p=PresetFiles(d).found()
            r=[str(b.why)[:130] for b in p.refused]; print(f"{k:16}",'good ok' if 'good' in p.usable else 'GOOD GONE',{n:dict(v.rules) for n,v in p.usable.items() if v.origin=='firm' and n!='good'},r,f"{time.time()-s:.1f}s")
        except BaseException as e: print(f"{k:16} ESCAPES {type(e).__name__}: {str(e)[:100]}")
# non-utf8 name, fifo, folder forms, chain
with tempfile.TemporaryDirectory() as d:
    os.mkfifo(d+"/f.yaml"); open(os.fsencode(d)+b"/\xff.yaml","w").write("x"); os.mkdir(d+"/dir.yaml"); os.symlink("loop.yaml",d+"/loop.yaml"); os.symlink("nowhere",d+"/dang.yaml")
    print([(ascii(b.file),b.why) for b in PresetFiles(d).found().refused])
    f=d+"/file"; open(f,"w").write("x"); print("folder is a file",PresetFiles(f).found().refused)
    os.symlink(d,d+"/lnk"); print("folder is a link",len(PresetFiles(d+"/lnk").found().refused))
with tempfile.TemporaryDirectory() as d:
    for i in range(200): Path(d,f"p{i}.yaml").write_text(f"preset: p{i}\n"+(f"extends: p{i-1}\n" if i else "")+"rules: {grace_days: %d}\n"%i)
    p=PresetFiles(d).found(); print("chain",len(p.usable),p.rules_of("p199"),p.sources_of("p199"))
print("package missing", PresetFiles(None,Path("/nonexistent")).found())
for mb in (1,4):
    with tempfile.TemporaryDirectory() as d:
        Path(d,"x.yaml").write_text("preset: x\ntitle: t\nrules: {entry: last}\nz: ["+"a, "*(mb*350000)+"a]\n"); s=time.time(); p=PresetFiles(d).found(); print("big",mb,"MB",f"{time.time()-s:.0f}s",[b.why for b in p.refused])
