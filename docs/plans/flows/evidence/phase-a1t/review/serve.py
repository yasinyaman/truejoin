import tempfile, yaml, asyncio
from pathlib import Path
from fastapi.testclient import TestClient
from tests.e2e.test_flows import ADMIN, READER, Installation
from tests.e2e.test_flow_presets import command, definition
from tests.flows.test_presets import Closed
from truejoin.adapters.outbound.flows.preset_files import PresetFiles
t=Path(tempfile.mkdtemp()); firm=t/"presets"; firm.mkdir(); (firm/"acme.yaml").write_text("preset: acme\nextends: production\nrules: {grace_days: 3}\n")
h=Installation(t,presets=firm); print(command(h,"certify","-d","tedarik","-f",definition(t,preset="acme"),"--by","a").exit_code)
(k,)=h.served.folder.iterdir(); orig=k.read_text(); W="?from=2026-06-01T00:00:00&to=2026-07-01T00:00:00"
real=PresetFiles.found
def no(self): raise AssertionError("presets read")
PresetFiles.found=no
with TestClient(h.app(),raise_server_exceptions=False) as c:
    def ask(what):
        out=[]
        for p in ("","/supply-chain","/supply-chain/metrics"+W):
            r=c.get("/api/v1/flows"+p,headers=READER); j=r.json(); out.append((r.status_code, len(j.get("flows",[])) if p=="" else (j.get("counted_by") or j.get("detail") or j.get("digest"))))
        s=command(h,"show","supply-chain"); print(what,out,"| show:",s.exit_code,type(s.exception).__name__, s.output.splitlines()[:2],"| list:",command(h,"list").output.strip()[:110])
    ask("as kept")
    def edit(what,f):
        d=yaml.safe_load(orig); f(d); k.write_text(yaml.safe_dump(d,sort_keys=False)); ask(what)
    edit("rule changed",lambda d:d["flow"]["rules"].update(grace_days=9))
    edit("a default rule removed",lambda d:d["flow"]["rules"].pop("days"))
    edit("a non-default removed",lambda d:d["flow"]["rules"].pop("entry"))
    edit("preset changed",lambda d:d["flow"].update(preset="other"))
    edit("preset removed",lambda d:d["flow"].pop("preset"))
    edit("rules removed",lambda d:d["flow"].pop("rules"))
    edit("rules_from removed",lambda d:d.pop("rules_from"))
    edit("rules_from changed",lambda d:d["rules_from"].update(entry="preset retail"))
    edit("rules huge",lambda d:d["flow"].update(rules={"grace_days":10**9}))
    # a definition digest worked out by whoever edits, with the preset not looked up
    def forge(d):
        from truejoin.adapters.outbound.flows.flow_files import read_flow
        d["flow"]["rules"].pop("days"); d["flow"]["certification"]["definition"]=read_flow(yaml.safe_dump(d["flow"],sort_keys=False)).definition
    edit("forged",forge)
