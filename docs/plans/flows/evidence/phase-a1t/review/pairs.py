import math, yaml, subprocess, os, re
from truejoin.application.settings import FlowChecksConfig, FlowsConfig, Settings
from truejoin.domain.flows import checks
for w,s in [(1,1),(.5,.5),(5e-324,1),(1e-9,1e-9),(math.nan,.5),(.2,math.nan),(.2,math.inf),(-math.inf,.5),("0.1","0.3"),(True,True),(False,1),(0,1),(-0.0,1),(.2,1.0000000000000002),(.6,.5),(None,.5),("x",.5),(.2,"1e0")]:
    try: print((w,s),FlowChecksConfig(warn_share=w,stop_share=s).shares)
    except Exception as e: print((w,s),"refused:",str(e).splitlines()[-2 if 'For further' in str(e) else -1].strip()[:120])
sh=checks.Shares
from decimal import Decimal as D
print(checks.order_holds("x",10,5,shares=sh(D(".5"),D(".5"))).outcome, checks.order_holds("x",10,4,shares=sh(D(".5"),D(".5"))).outcome, checks.order_holds("x",3,1,shares=sh(D("0.3333333333333333"),D(1))).outcome,checks.order_holds("x",3,3,shares=sh(D(1),D(1))).outcome,checks.order_holds("x",10**9,1,shares=sh(D("5e-324"),D(1))).outcome)
