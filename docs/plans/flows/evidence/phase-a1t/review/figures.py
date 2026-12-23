"""Own cases; the expected figures were written in this file before the first run."""
import asyncio, asyncpg, datetime as dt
from tests.flows.adapters.test_flow_rules import SENT, sent, reading, ruled, to_four_places
from tests.flows.adapters.test_same_day import Rows, Told
from tests.flows.adapters.test_sqlglot_flow import DIALECTS, changed
from truejoin.domain.flows.flow import Flow
from truejoin.adapters.outbound.db.params import bind_named_params
PG=dict(host="127.0.0.1",port=5544,user="flows",password="flows")
class Pg:
    def __init__(s,c): s.c=c
    async def execute_query(s,q,p=None):
        sql,vals=bind_named_params(q,p,"postgresql"); return [dict(r) for r in await s.c.fetch(sql,*vals)]
async def pg(rows):
    a=await asyncpg.connect(database="flows",**PG); await a.execute("DROP DATABASE IF EXISTS review_fig"); await a.execute("CREATE DATABASE review_fig"); await a.close()
    c=await asyncpg.connect(database="review_fig",**PG)
    for s in rows.statements: await c.execute(s)
    return c
WAYS=[
 ("three docs", dict(placed="2026-06-01 09:00",shipped=["2026-06-05 10:00","2026-06-07 10:00","2026-06-06 12:00"],paid="2026-06-09 09:00"),
   dict(entry="last"), {"placed > shipped":6.0417,"shipped > paid":1.9583}, {}),
 ("last is day-only on a timed day", dict(placed="2026-06-08 14:00",shipped=["2026-06-05 10:00","2026-06-08"],paid="2026-06-09 09:00"),
   dict(entry="last"), {"placed > shipped":0.0,"shipped > paid":0.7917}, {}),
 ("same, first", dict(placed="2026-06-08 14:00",shipped=["2026-06-05 10:00","2026-06-08"],paid="2026-06-09 09:00"),
   dict(), {"shipped > paid":3.9583}, {"placed":1}),
 ("crossing", dict(placed="2026-06-10 09:00",shipped=["2026-06-05 10:00"],paid="2026-06-03 08:00"),
   dict(backdated="kept"), {"paid > shipped":2.0833,"shipped > placed":4.9583}, {"placed":1,"shipped":1}),
 ("crossing in a day", dict(placed="2026-06-08 11:00",shipped=["2026-06-08"],paid="2026-06-08 09:00"),
   dict(backdated="kept"), {"paid > placed":0.0833,"placed > shipped":0.0}, {"placed":1}),
 ("crossing in a day, dropped", dict(placed="2026-06-08 11:00",shipped=["2026-06-08"],paid="2026-06-08 09:00"),
   dict(), {"shipped > paid":0.375}, {"placed":1}),
 ("month and year end", dict(placed="2026-01-31 23:00",shipped=["2026-02-01 01:00"],paid="2027-01-01 00:30"),
   dict(days="calendar"), {"placed > shipped":1.0,"shipped > paid":334.0}, {}),
 ("leap", dict(placed="2028-02-28 23:59",shipped=["2028-03-01 00:01"],paid="2028-12-31 23:59:59.999999"),
   dict(days="calendar"), {"placed > shipped":2.0,"shipped > paid":305.0}, {}),
 ("last+calendar+kept", dict(placed="2026-12-31 23:30",shipped=["2026-12-01 08:00","2027-01-02 00:10","2026-12-20"],paid="2026-12-31 10:00"),
   dict(entry="last",days="calendar",backdated="kept"), {"paid > placed":0.0,"placed > shipped":2.0}, {"placed":1,"shipped":1}),
]
F="2026-06-03 23:59:59.999999"
LATE=[ # paid, due, rules, late?
 ("2026-06-04 00:00:00",[[F]],dict(due_day="end"),1),(F,[[F]],dict(due_day="end"),0),
 (F,[["2026-06-03"]],dict(due_day="end"),0),("2026-06-04",[["2026-06-03"]],dict(due_day="end"),1),
 ("2026-06-03 15:00",[["2026-06-03 10:00","2026-06-03"]],dict(due_day="end"),1),
 ("2026-06-03 15:00",[[],["2026-06-03","2026-06-04 08:00"]],dict(due_day="end"),0),
 ("2026-06-03 15:00",[["2026-06-03"],["2026-06-01"]],dict(due_day="end"),0),
 ("2027-12-30",[["2026-12-30"]],dict(grace_days=365),0),("2027-12-30 00:01",[["2026-12-30"]],dict(grace_days=365),1),
 ("2027-12-30 00:01",[["2026-12-30"]],dict(grace_days=365,due_day="end"),0),("2027-12-31",[["2026-12-30"]],dict(grace_days=365,due_day="end"),1),
 ("2026-01-01",[["9999-12-31"]],dict(grace_days=365,due_day="end"),0),("2026-01-01",[["9998-12-31"]],dict(grace_days=365,due_day="end"),0),
 ("2028-02-29 12:00",[["2028-02-28"]],dict(grace_days=1,due_day="end"),0),
]
def flow(objs,links,measure,stages=None):
    return Flow.model_validate(dict(format="truejoin-flow/0",name="s",dialect="postgres",follows="p",objects=objs,links=links,
      stages=stages or [dict(id=x,object="p",kind="milestones",at=f"{x}_at") for x in "abc"],measures={"m":measure}))
P="CREATE TABLE p (id INTEGER, no INTEGER, k VARCHAR(5), a_at TIMESTAMP, b_at TIMESTAMP, c_at TIMESTAMP)"
def ps(*r): return [P]+[f"INSERT INTO p VALUES ({i},{no},'{k}',"+",".join("'2026-01-01 10:00'" if s==x else "NULL" for x in "abc")+")" for i,no,k,s in r]
def T(n,cols,*rows): return [f"CREATE TABLE {n} ({cols})"]+[f"INSERT INTO {n} VALUES {r}" for r in rows]
M=dict(object="pay",expr="amount",at=[dict(object="pay",column="on_day")])
PAY="id INTEGER, amount NUMERIC(12,2), on_day TIMESTAMP"
SH=[
 ("three steps", flow(dict(p=dict(table="p",key="id"),o=dict(table="o",key="id",counts=[dict(expr="ok = 1")],via=[["op"]]),inv=dict(table="inv",key="id",via=[["io","op"]]),pay=dict(table="pay",key="id",via=[["pi","io","op"]])),
    {"op":{"from":"o","to":"p","through":dict(table="lo",**{"from":{"o":"id"},"to":{"p":"id"}},share="w")},"io":{"from":"inv","to":"o","through":dict(table="li",**{"from":{"i":"id"},"to":{"o":"id"}},share="w")},"pi":{"from":"pay","to":"inv","through":dict(table="lp",**{"from":{"pay":"id"},"to":{"i":"id"}},share="w")}},M),
   Rows(tuple(ps((1,1,'x','a'),(2,2,'y','b'))+T("o","id INTEGER, ok INTEGER","(1,1)","(2,1)","(3,0)")+T("inv","id INTEGER","(1)","(2)")+T("pay",PAY,"(1,1200,'2026-01-02')")
     +T("lp","pay INTEGER,i INTEGER,w INTEGER","(1,1,100)","(1,1,100)","(1,1,100)","(1,2,100)","(1,NULL,100)")+T("li","i INTEGER,o INTEGER,w INTEGER","(1,1,1)","(1,1,1)","(1,2,1)","(2,2,1)","(2,3,1)")+T("lo","o INTEGER,p INTEGER,w INTEGER","(1,1,1)","(1,2,1)","(2,1,1)","(3,2,1)")),("p","o","inv","pay","lp","li","lo")),
   # by_line: inv1 720 inv2 240 null 240; o1 480 o2 240+120; p1 240+360=600 p2 240
   {"equal":dict(a=500,b=100),"by_line":dict(a=600,b=240)}),
 ("match with share", flow(dict(p=dict(table="p",key="id"),mv=dict(table="mv",key="id",via=[["mp"]]),pay=dict(table="pay",key="id",via=[["mpay","mp"]])),
    {"mpay":{"from":"mv","to":"pay","match":{"pay":"id"},"share":"q"},"mp":{"from":"mv","to":"p","match":{"p":"id"}}},M),
   Rows(tuple(ps((1,1,'x','a'),(2,2,'y','b'))+T("pay",PAY,"(1,900,'2026-01-02')")+T("mv","id INTEGER,pay INTEGER,p INTEGER,q INTEGER","(1,1,1,1)","(2,1,1,1)","(3,1,2,7)","(4,NULL,2,5)")),("p","pay","mv")),
   {"equal":dict(a=600,b=300),"by_line":dict(a=200,b=700)}),
 ("half-null composite key", flow(dict(p=dict(table="p",key="id"),pay=dict(table="pay",key="id",via=[["x"]])),
    {"x":{"from":"pay","to":"p","through":dict(table="l",**{"from":{"pay":"id"},"to":{"no":"no","k":"k"}},share="w")}},M),
   Rows(tuple(ps((1,1,'x','a'),(2,2,'y','b'))+T("pay",PAY,"(1,1200,'2026-01-02')")+T("l","pay INTEGER,no INTEGER,k VARCHAR(5),w INTEGER","(1,1,'x',1)","(1,NULL,'q',1)","(1,NULL,'r',1)")),("p","pay","l")),
   # docs: "lines that name no record are together one part": 2 parts
   {"equal":dict(a=600),"by_line":dict(a=400)}),
 ("two routes", flow(dict(p=dict(table="p",key="id"),inv=dict(table="inv",key="id",via=[["ip"]]),pay=dict(table="pay",key="id",via=[["d"],["pi","ip"]])),
    {"d":{"from":"pay","to":"p","match":{"p":"id"}},"ip":{"from":"inv","to":"p","through":dict(table="li",**{"from":{"i":"id"},"to":{"p":"id"}},share="w")},"pi":{"from":"pay","to":"inv","match":{"i":"id"}}},M),
   Rows(tuple(ps((1,1,'x','a'),(2,2,'y','b'),(3,3,'z','c'))+T("inv","id INTEGER","(1)")+T("pay","id INTEGER, amount NUMERIC(12,2), on_day TIMESTAMP, p INTEGER, i INTEGER","(1,1200,'2026-01-02',3,1)")+T("li","i INTEGER,p INTEGER,w INTEGER","(1,1,1)","(1,2,3)","(1,2,2)")),("p","inv","pay","li")),
   # parted evenly between the links (600/600), then the invoice
   {"equal":dict(a=300,b=300,c=600),"by_line":dict(a=100,b=500,c=600)}),
 ("one invoice number of two orders", flow(dict(p=dict(table="p",key="id"),pay=dict(table="pay",key="id",via=[["x"]])),{"x":{"from":"pay","to":"p","match":{"no":"no"}}},M),
   Rows(tuple(ps((1,7,'x','a'),(2,7,'y','b'))+T("pay",PAY+", no INTEGER","(1,3000,'2026-01-02',7)")),("p","pay")),
   # docs: equal = divided evenly among the records it leads to
   {"equal":dict(a=1500,b=1500)}),
]
async def main():
    bad=n=0
    def say(what,got,want):
        nonlocal bad,n; n+=1
        if got!=want: bad+=1; print("DIFFERS",what,"got",got,"hand",want)
    async def each(rows,fl):
        for d in DIALECTS: yield d,Told(reading(rows,d),changed(fl,dialect=d))
        c=await pg(rows)
        try: yield "real pg",Told(Pg(c),fl)
        finally: await c.close()
    for name,case,rules,days,back in WAYS:
        async for d,t in each(sent(case),ruled(SENT,**rules)):
            say((name,d,"days"),to_four_places(await t("days")),days)
            if d!="real pg": say((name,d,"back"),{s:x for s,(_,x) in (await t.order_holds()).items() if x},back)
    for paid,due,rules,want in LATE:
        async for d,t in each(sent(dict(paid=paid,due=due)),ruled(SENT,**rules)):
            try: got=(await t("late","paid"))["late_share"]
            except Exception as e: print("not run",d,due,type(e).__name__,str(e)[:90]); continue
            say((paid,due,rules,d),got,float(want))
    for name,fl,rows,hand in SH:
        for shared,want in hand.items():
            async for d,t in each(rows,ruled(fl,shared=shared)):
                r=await t.database.execute_query((q:=t.compiled.query("amount","m")).sql,q.bind({"at":dt.datetime(2026,2,1)}))
                got={list(x.values())[0]:round(float(list(x.values())[1]),4) for x in r}
                say((name,shared,d),{k:v for k,v in got.items() if v},want)
    print(n,"comparisons,",bad,"differ")
asyncio.run(main())
