"""The console keeps masking on and a pair (0.6, 0.9); then the file alone gets stop_share: 0.5."""
import os, yaml, logging
from cryptography.fernet import Fernet
os.environ["TRUEJOIN_SECRET_KEY"]=Fernet.generate_key().decode()
from truejoin.bootstrap import build_container, load_settings
from truejoin.application.settings_service import SettingsError
R="/tmp/review-a1t/"; c=yaml.safe_load(open(R+"config.yaml")); s=c["settings"]
store=R+"set.json"; os.path.exists(store) and os.remove(store)
s["settings_store"]={"path":store}; s.pop("masking"); s["flows"].pop("min_group")
def go():
    yaml.safe_dump(c,open(R+"c3.yaml","w")); k=build_container(load_settings(R+"c3.yaml")); x=k.settings.settings
    print("masking.enabled",x.masking.enabled,"| shares",x.flows.checks.shares,"| min_group",x.flows.min_group); return k
k=go(); sv=k.settings_service
ch={"settings.masking.enabled":True,"settings.flows.checks.warn_share":0.6,"settings.flows.checks.stop_share":0.9,"settings.flows.min_group":20}
_,st=sv.prepare(ch,list(ch),"admin","development"); sv.commit(st); print("console saves",ch); k=go(); sv=k.settings_service
for change,reset in [({"settings.flows.checks.stop_share":0.5},[]),({"settings.flows.checks.stop_share":float("nan")},[]),({"settings.flows.checks.stop_share":"0.95"},[]),({},["settings.flows.checks.stop_share"]),({"settings.flows.checks.stop_share":True},[])]:
    try: r,_=sv.prepare(change,["settings.flows.checks.stop_share"],"a","development"); print(change,reset,"->",r.settings.flows.checks)
    except SettingsError as e: print(change,reset,"refused:",str(e)[:150])
s["flows"]["checks"]={"stop_share":0.5}; print("-- the file now says stop_share: 0.5"); k=go()
try: k.settings_service.prepare({"settings.pagination.max_limit":50},[],"a","development"); print("other setting ok")
except SettingsError as e: print("changing another setting refused:",str(e)[:160])
