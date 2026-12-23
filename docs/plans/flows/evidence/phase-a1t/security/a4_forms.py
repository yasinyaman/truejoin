import sys,re,logging; logging.disable(50); sys.path.insert(0,"/home/claude/truejoin-sec")
from tests.dashboards.adapters.test_allow_list import PAYLOADS,MORE,held
for d in ("tsql","oracle"):
    for n,t in {**PAYLOADS,**MORE}.items():
        try: s=held(d,t).sql(dialect=d)
        except Exception: continue
        if "PWN" in s and "zz ) ; PWN ( zz" not in s: print(d,n,"|",s)
